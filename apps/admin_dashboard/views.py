import csv
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.orders import razorpay
from apps.orders.models import Coupon, Order, OrderItem
from apps.orders.services import expire_unpaid_orders
from apps.products.models import Category, Product, ProductImage, ProductReview, SubCategory
from apps.storefront.models import HeroBanner, NewsletterSubscriber, StoreSettings
from apps.storefront.utils import safe_next_url, safe_redirect
from .forms import (CategoryForm, CouponForm, HeroBannerForm, OrderUpdateForm, ProductForm,
                    StoreSettingsForm, SubCategoryForm, VariantFormSet)


def vendor_admin_required(view_func):
    """Only staff accounts (the shop owner and helpers) may use the dashboard."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.info(request, "Please log in with your store owner account.")
            return redirect(f"{reverse('admin_dashboard:login')}?next={request.path}")
        if not request.user.is_staff:
            messages.error(request, "This account is a customer account and cannot open the store dashboard.")
            return redirect('admin_dashboard:login')
        return view_func(request, *args, **kwargs)
    return _wrapped


def admin_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('admin_dashboard:overview')
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            user = form.get_user()
            if user.is_staff:
                login(request, user)
                messages.success(request, f"Welcome, {user.get_full_name() or user.username}.")
                return redirect(safe_next_url(request, request.GET.get('next'),
                                              fallback=reverse('admin_dashboard:overview')))
            messages.error(request, "This is a customer account. Please use the store's customer sign-in.")
        else:
            messages.error(request, "Invalid username or password.")
    return render(request, 'admin_dashboard/login.html', {
        'form': form,
        'is_customer_logged_in': request.user.is_authenticated and not request.user.is_staff,
    })


@require_POST
def admin_logout(request):
    logout(request)
    messages.info(request, "Logged out of the store dashboard.")
    return redirect('admin_dashboard:login')


# --------------------------------------------------------------------------
# Overview
# --------------------------------------------------------------------------
@vendor_admin_required
def overview(request):
    expire_unpaid_orders()
    live_orders = Order.objects.exclude(status=Order.STATUS_CANCELLED).exclude(payment_status=Order.PAYMENT_FAILED)
    total_sales = live_orders.aggregate(t=Sum('total_amount'))['t'] or 0
    collected = live_orders.filter(payment_status=Order.PAYMENT_PAID).aggregate(t=Sum('total_amount'))['t'] or 0
    live_count = live_orders.count()
    counts = dict(Order.objects.values_list('status').annotate(n=Count('id')))
    reviews = ProductReview.objects.filter(is_approved=True)
    review_total = reviews.count()
    positive = reviews.filter(rating__gte=4).count()

    context = {
        'total_sales': total_sales,
        'collected_amount': collected,
        'total_orders_count': Order.objects.count(),
        'avg_order_value': (total_sales / live_count) if live_count else 0,
        'total_units_sold': OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
                            .aggregate(t=Sum('quantity'))['t'] or 0,
        'total_stock_remaining': Product.objects.filter(is_active=True).aggregate(t=Sum('stock_quantity'))['t'] or 0,
        'active_products_count': Product.objects.filter(is_active=True).count(),
        'out_of_stock_products': Product.objects.filter(stock_quantity=0),
        'out_of_stock_count': Product.objects.filter(stock_quantity=0).count(),
        'low_stock_products': Product.objects.filter(stock_quantity__gt=0, stock_quantity__lte=5).order_by('stock_quantity'),
        'low_stock_count': Product.objects.filter(stock_quantity__gt=0, stock_quantity__lte=5).count(),
        'pending_count': counts.get(Order.STATUS_PENDING, 0),
        'processing_count': counts.get(Order.STATUS_PROCESSING, 0),
        'shipped_count': counts.get(Order.STATUS_SHIPPED, 0),
        'delivered_count': counts.get(Order.STATUS_DELIVERED, 0),
        'cancelled_count': counts.get(Order.STATUS_CANCELLED, 0),
        'in_process_deliveries': sum(counts.get(s, 0) for s in (Order.STATUS_PENDING, Order.STATUS_PROCESSING, Order.STATUS_SHIPPED)),
        'top_selling_products': Product.objects.annotate(
            units_sold=Sum('order_items__quantity', filter=~Q(order_items__order__status=Order.STATUS_CANCELLED))
        ).filter(units_sold__gt=0).order_by('-units_sold')[:6],
        'total_reviews_count': review_total,
        'pending_reviews_count': ProductReview.objects.filter(is_approved=False).count(),
        'avg_customer_rating': round(reviews.aggregate(a=Avg('rating'))['a'] or 0, 1),
        'positive_pct': round(positive * 100 / review_total) if review_total else None,
        'critical_reviews_count': reviews.filter(rating__lte=2).count(),
        'recent_reviews': ProductReview.objects.select_related('product')[:6],
        'recent_orders': Order.objects.all()[:8],
        'subscriber_count': NewsletterSubscriber.objects.count(),
        'store_incomplete': _store_setup_gaps(StoreSettings.load()),
    }
    return render(request, 'admin_dashboard/overview.html', context)


def _store_setup_gaps(store):
    gaps = []
    if store.store_name in ('', 'My Store'):
        gaps.append('store name')
    if not store.contact_email and not store.contact_phone:
        gaps.append('contact email or phone')
    if not store.address:
        gaps.append('business address')
    if '(Store owner: please edit' in ''.join([store.shipping_policy, store.returns_policy,
                                               store.privacy_policy, store.terms]):
        gaps.append('policy pages (still the sample text)')
    return gaps


# --------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------
@vendor_admin_required
def products_list(request):
    query = request.GET.get('q', '').strip()
    category_id = request.GET.get('category', '')
    status = request.GET.get('status', '')
    products = Product.objects.select_related('category').prefetch_related('variants').annotate(
        units_sold=Sum('order_items__quantity', filter=~Q(order_items__order__status=Order.STATUS_CANCELLED)))
    if query:
        products = products.filter(Q(title__icontains=query) | Q(sku__icontains=query) | Q(brand__icontains=query))
    if category_id.isdigit():
        products = products.filter(category_id=category_id)
    status_filters = {
        'active': Q(is_active=True), 'inactive': Q(is_active=False),
        'low_stock': Q(stock_quantity__gt=0, stock_quantity__lte=5), 'out_of_stock': Q(stock_quantity=0),
        'featured': Q(is_featured=True),
    }
    if status in status_filters:
        products = products.filter(status_filters[status])
    return render(request, 'admin_dashboard/products_list.html', {
        'products': products,
        'categories': Category.objects.all(),
        'query': query, 'selected_category': category_id, 'selected_status': status,
    })


def _save_product(request, product=None):
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    formset = VariantFormSet(request.POST or None, instance=product or Product(), prefix='sizes')
    if request.method == 'POST' and form.is_valid() and formset.is_valid():
        sizes = [f.cleaned_data.get('size', '').strip() for f in formset.forms
                 if f.cleaned_data and not f.cleaned_data.get('DELETE') and f.cleaned_data.get('size')]
        if len(sizes) != len({s.lower() for s in sizes}):
            messages.error(request, "Each size can only be listed once.")
        else:
            with transaction.atomic():
                product = form.save()
                formset.instance = product
                formset.save()
                for upload in form.cleaned_data.get('gallery_images') or []:
                    ProductImage.objects.create(product=product, image=upload)
                product.sync_stock_from_variants()
            messages.success(request, f"Product '{product.title}' saved.")
            return None, None, product
    return form, formset, None


@vendor_admin_required
def product_add(request):
    form, formset, saved = _save_product(request)
    if saved:
        return redirect('admin_dashboard:product_edit', pk=saved.pk)
    return render(request, 'admin_dashboard/product_form.html',
                  {'form': form, 'formset': formset, 'title': 'Add new product'})


@vendor_admin_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form, formset, saved = _save_product(request, product)
    if saved:
        return redirect('admin_dashboard:product_edit', pk=saved.pk)
    return render(request, 'admin_dashboard/product_form.html',
                  {'form': form, 'formset': formset, 'product': product, 'title': f'Edit: {product.title}'})


@vendor_admin_required
@require_POST
def product_image_delete(request, pk, image_id):
    image = get_object_or_404(ProductImage, pk=image_id, product_id=pk)
    image.delete()
    messages.info(request, "Photo removed.")
    return redirect('admin_dashboard:product_edit', pk=pk)


@vendor_admin_required
@require_POST
def product_toggle_visibility(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = not product.is_active
    product.save(update_fields=['is_active', 'updated_at'])
    messages.info(request, f"'{product.title}' is now {'visible' if product.is_active else 'hidden'} on the store.")
    return safe_redirect(request, fallback=reverse('admin_dashboard:products_list'))


@vendor_admin_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        title = product.title
        product.delete()
        messages.success(request, f"Product '{title}' deleted. Past orders keep its name.")
        return redirect('admin_dashboard:products_list')
    return render(request, 'admin_dashboard/confirm_delete.html', {
        'object_label': product.title, 'kind': 'product',
        'warning': 'Past orders will keep the product name, but it will disappear from the store.',
        'cancel_url': reverse('admin_dashboard:products_list')})


# --------------------------------------------------------------------------
# Categories
# --------------------------------------------------------------------------
@vendor_admin_required
def categories_list(request):
    cat_form = CategoryForm(prefix='cat')
    sub_form = SubCategoryForm(prefix='sub')
    if request.method == 'POST':
        if 'add_category' in request.POST:
            cat_form = CategoryForm(request.POST, request.FILES, prefix='cat')
            if cat_form.is_valid():
                cat = cat_form.save()
                messages.success(request, f"Category '{cat.name}' added.")
                return redirect('admin_dashboard:categories_list')
        elif 'add_subcategory' in request.POST:
            sub_form = SubCategoryForm(request.POST, prefix='sub')
            if sub_form.is_valid():
                sub = sub_form.save()
                messages.success(request, f"'{sub.name}' added under {sub.category.name}.")
                return redirect('admin_dashboard:categories_list')
    categories = Category.objects.prefetch_related('subcategories').annotate(n=Count('products'))
    return render(request, 'admin_dashboard/categories_list.html',
                  {'categories': categories, 'cat_form': cat_form, 'sub_form': sub_form})


@vendor_admin_required
def category_edit(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, request.FILES or None, instance=category)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Category updated.")
        return redirect('admin_dashboard:categories_list')
    return render(request, 'admin_dashboard/simple_form.html', {
        'form': form, 'title': f'Edit category: {category.name}', 'multipart': True,
        'back_url': reverse('admin_dashboard:categories_list')})


@vendor_admin_required
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        category.delete()
        messages.success(request, "Category deleted. Its products are now uncategorised.")
        return redirect('admin_dashboard:categories_list')
    return render(request, 'admin_dashboard/confirm_delete.html', {
        'object_label': category.name, 'kind': 'category',
        'warning': 'Products in this category will not be deleted; they become uncategorised.',
        'cancel_url': reverse('admin_dashboard:categories_list')})


@vendor_admin_required
@require_POST
def subcategory_delete(request, pk):
    sub = get_object_or_404(SubCategory, pk=pk)
    sub.delete()
    messages.info(request, f"'{sub.name}' removed.")
    return redirect('admin_dashboard:categories_list')


# --------------------------------------------------------------------------
# Coupons
# --------------------------------------------------------------------------
@vendor_admin_required
def coupons_list(request):
    return render(request, 'admin_dashboard/coupons_list.html',
                  {'coupons': Coupon.objects.all(), 'now': timezone.now()})


@vendor_admin_required
def coupon_form(request, pk=None):
    coupon = get_object_or_404(Coupon, pk=pk) if pk else None
    form = CouponForm(request.POST or None, instance=coupon)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()
        messages.success(request, f"Coupon {saved.code} saved.")
        return redirect('admin_dashboard:coupons_list')
    return render(request, 'admin_dashboard/simple_form.html', {
        'form': form, 'title': f'Edit coupon {coupon.code}' if coupon else 'New coupon',
        'back_url': reverse('admin_dashboard:coupons_list')})


@vendor_admin_required
@require_POST
def coupon_delete(request, pk):
    coupon = get_object_or_404(Coupon, pk=pk)
    coupon.delete()
    messages.info(request, f"Coupon {coupon.code} deleted.")
    return redirect('admin_dashboard:coupons_list')


# --------------------------------------------------------------------------
# Reviews
# --------------------------------------------------------------------------
@vendor_admin_required
def reviews_list(request):
    status = request.GET.get('status', 'pending')
    reviews = ProductReview.objects.select_related('product', 'user')
    if status == 'pending':
        reviews = reviews.filter(is_approved=False)
    elif status == 'approved':
        reviews = reviews.filter(is_approved=True)
    return render(request, 'admin_dashboard/reviews_list.html', {
        'reviews': reviews, 'status': status,
        'pending_count': ProductReview.objects.filter(is_approved=False).count()})


@vendor_admin_required
@require_POST
def review_action(request, pk):
    review = get_object_or_404(ProductReview, pk=pk)
    action = request.POST.get('action')
    if action == 'approve':
        review.is_approved = True
        review.save(update_fields=['is_approved'])
        messages.success(request, "Review approved and now visible on the store.")
    elif action == 'hide':
        review.is_approved = False
        review.save(update_fields=['is_approved'])
        messages.info(request, "Review hidden from the store.")
    elif action == 'delete':
        review.delete()
        messages.info(request, "Review deleted.")
    return safe_redirect(request, fallback=reverse('admin_dashboard:reviews_list'))


# --------------------------------------------------------------------------
# Orders
# --------------------------------------------------------------------------
@vendor_admin_required
def orders_list(request):
    expire_unpaid_orders()
    status_filter = request.GET.get('status', '')
    payment_filter = request.GET.get('payment', '')
    query = request.GET.get('q', '').strip()
    orders = Order.objects.all()
    if status_filter in dict(Order.STATUS_CHOICES):
        orders = orders.filter(status=status_filter)
    if payment_filter in dict(Order.PAYMENT_STATUS_CHOICES):
        orders = orders.filter(payment_status=payment_filter)
    if query:
        orders = orders.filter(Q(order_number__icontains=query) | Q(customer_name__icontains=query)
                               | Q(customer_email__icontains=query) | Q(customer_phone__icontains=query))
    return render(request, 'admin_dashboard/orders_list.html', {
        'orders': orders, 'status_choices': Order.STATUS_CHOICES,
        'payment_choices': Order.PAYMENT_STATUS_CHOICES,
        'selected_status': status_filter, 'selected_payment': payment_filter, 'query': query})


@vendor_admin_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.prefetch_related('items__product'), pk=pk)
    form = OrderUpdateForm(request.POST or None, initial={'status': order.status, 'payment_status': order.payment_status})
    if request.method == 'POST' and form.is_valid():
        new_status = form.cleaned_data['status']
        new_payment = form.cleaned_data['payment_status'] or order.payment_status
        if order.status == Order.STATUS_CANCELLED and new_status != Order.STATUS_CANCELLED:
            messages.error(request, "A cancelled order cannot be re-opened (its stock was already returned). "
                                    "Ask the customer to place a new order.")
            return redirect('admin_dashboard:order_detail', pk=order.pk)
        with transaction.atomic():
            if new_status == Order.STATUS_CANCELLED and order.status != Order.STATUS_CANCELLED:
                order.release_stock()
                messages.info(request, "Order cancelled and its items were added back to stock.")
                if order.is_paid:
                    messages.warning(request, "This order was paid – remember to refund the customer, "
                                              "then set the payment status to Refunded.")
            if new_payment == Order.PAYMENT_PAID and not order.paid_at:
                order.paid_at = timezone.now()
            order.status, order.payment_status = new_status, new_payment
            order.save(update_fields=['status', 'payment_status', 'paid_at', 'updated_at'])
        messages.success(request, f"Order {order.order_number} updated.")
        return redirect('admin_dashboard:order_detail', pk=order.pk)
    return render(request, 'admin_dashboard/order_detail.html', {
        'order': order, 'status_choices': Order.STATUS_CHOICES,
        'payment_choices': Order.PAYMENT_STATUS_CHOICES})


# --------------------------------------------------------------------------
# Store settings, banners, subscribers
# --------------------------------------------------------------------------
@vendor_admin_required
def store_settings(request):
    store = StoreSettings.load()
    if request.method == 'POST' and request.POST.get('action') == 'test_razorpay':
        ok, message = razorpay.check_connection()
        (messages.success if ok else messages.error)(request, message)
        return redirect('admin_dashboard:store_settings')
    form = StoreSettingsForm(request.POST or None, request.FILES or None, instance=store)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Store settings saved. Your storefront is updated.")
        return redirect('admin_dashboard:store_settings')
    from django.conf import settings as dj_settings
    return render(request, 'admin_dashboard/store_settings.html', {
        'form': form,
        'razorpay_enabled': razorpay.is_configured(),
        'razorpay_test_mode': razorpay.is_configured() and razorpay.is_test_mode(),
        'razorpay_webhook': bool(dj_settings.RAZORPAY_WEBHOOK_SECRET),
        'razorpay_problem': razorpay.key_problem(),
        'env_notes': [] if razorpay.is_configured() else __import__('config.envfile', fromlist=['diagnose']).diagnose(dj_settings.BASE_DIR),
    })


@vendor_admin_required
def banners_list(request):
    return render(request, 'admin_dashboard/banners_list.html', {'banners': HeroBanner.objects.all()})


@vendor_admin_required
def banner_form(request, pk=None):
    banner = get_object_or_404(HeroBanner, pk=pk) if pk else None
    form = HeroBannerForm(request.POST or None, request.FILES or None, instance=banner)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Banner saved.")
        return redirect('admin_dashboard:banners_list')
    return render(request, 'admin_dashboard/simple_form.html', {
        'form': form, 'title': 'Edit banner' if banner else 'New home-page banner', 'multipart': True,
        'back_url': reverse('admin_dashboard:banners_list')})


@vendor_admin_required
@require_POST
def banner_delete(request, pk):
    get_object_or_404(HeroBanner, pk=pk).delete()
    messages.info(request, "Banner deleted.")
    return redirect('admin_dashboard:banners_list')


@vendor_admin_required
def subscribers_list(request):
    subscribers = NewsletterSubscriber.objects.all()
    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="subscribers.csv"'
        writer = csv.writer(response)
        writer.writerow(['email', 'subscribed_on'])
        for s in subscribers:
            writer.writerow([s.email, timezone.localtime(s.created_at).strftime('%Y-%m-%d %H:%M')])
        return response
    return render(request, 'admin_dashboard/subscribers_list.html', {'subscribers': subscribers})
