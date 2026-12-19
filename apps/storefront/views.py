import json
import re
import logging
import secrets
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.cart.cart import Cart
from apps.orders.models import Coupon, Order, OrderItem
from apps.orders import razorpay
from apps.orders.services import (MIN_ONLINE_AMOUNT, PAYMENT_WINDOW, OrderError, calculate_totals, expire_unpaid_orders,
                                  find_coupon, mark_order_paid, mark_payment_failed, place_order,
                                  send_order_emails, start_online_payment)
from apps.products.models import Category, Product, ProductReview, SubCategory
from .forms import CheckoutForm, CustomerLoginForm, CustomerRegistrationForm, ReviewForm
from .models import HeroBanner, NewsletterSubscriber, StoreSettings
from .utils import safe_next_url, safe_redirect

logger = logging.getLogger(__name__)
SESSION_LIFETIME = 60 * 60 * 24 * 30


def _wishlist_ids(request):
    return {int(item) for item in request.session.get('wishlist', []) if str(item).isdigit()}


def best_seller_ids(limit=8):
    rows = (OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
            .filter(product__is_active=True)
            .values('product_id').annotate(units=Sum('quantity')).order_by('-units')[:limit])
    return [row['product_id'] for row in rows if row['units']]


def recommendations_for(user, limit=4):
    """Products from the same categories the customer bought before; newest products otherwise."""
    qs = Product.objects.storefront()
    if user.is_authenticated:
        bought = OrderItem.objects.filter(order__user=user).exclude(product=None)
        bought_ids = list(bought.values_list('product_id', flat=True))
        cat_ids = list(bought.exclude(product__category=None).values_list('product__category_id', flat=True))
        if cat_ids:
            recs = list(qs.filter(category_id__in=cat_ids).exclude(id__in=bought_ids)[:limit])
            if len(recs) < limit:
                recs += list(qs.exclude(id__in=bought_ids + [p.id for p in recs])[:limit - len(recs)])
            return recs
    return list(qs[:limit])


# --------------------------------------------------------------------------
# Catalogue
# --------------------------------------------------------------------------
PRICE_BUCKETS = [
    ('0-1000', 'Under ₹1,000', Decimal('0'), Decimal('1000')),
    ('1000-2500', '₹1,000 – ₹2,500', Decimal('1000'), Decimal('2500')),
    ('2500-5000', '₹2,500 – ₹5,000', Decimal('2500'), Decimal('5000')),
    ('5000-10000', '₹5,000 – ₹10,000', Decimal('5000'), Decimal('10000')),
    ('10000-plus', '₹10,000 & above', Decimal('10000'), None),
]
SORTS = [
    ('featured', 'Featured'), ('newest', 'Newest first'), ('price_low', 'Price: low to high'),
    ('price_high', 'Price: high to low'), ('discount', 'Biggest discount'), ('rating', 'Customer rating'),
    ('popular', 'Most bought'), ('name', 'Name (A–Z)'),
]
FILTER_PARAMS = ['category', 'subcategory', 'brand', 'color', 'material', 'price_range', 'min_price',
                 'max_price', 'min_discount', 'min_rating', 'in_stock', 'on_sale']


def _word_start(field, term):
    """Case-insensitive match at the start of a word: "shi" finds "Shirt" but not "Fashion"."""
    return Q(**{f'{field}__iregex': r'(^|\W)' + re.escape(term)})


SEARCH_FIELDS = ('title', 'brand', 'category__name', 'subcategory__name', 'color', 'material')


def search_products(qs, query, include_description=True):
    """Filter a product queryset so every typed word matches the start of a word in one of the fields."""
    fields = SEARCH_FIELDS + (('description',) if include_description else ())
    for term in query.split():
        cond = Q()
        for field in fields:
            cond |= _word_start(field, term)
        qs = qs.filter(cond)
    return qs


def _decimal(value):
    try:
        return Decimal(value) if value not in (None, '') else None
    except (InvalidOperation, ValueError):
        return None


def home(request):
    store = StoreSettings.load()
    categories = list(Category.objects.prefetch_related('subcategories').all())
    g = request.GET
    query = g.get('q', '').strip()
    sort = g.get('sort', 'featured')
    if sort not in dict(SORTS):
        sort = 'featured'
    sel = {k: g.get(k, '').strip() for k in FILTER_PARAMS}

    min_price, max_price = _decimal(sel['min_price']), _decimal(sel['max_price'])
    for bucket_id, _label, lo, hi in PRICE_BUCKETS:
        if sel['price_range'] == bucket_id:
            min_price, max_price = lo, hi

    base = Product.objects.storefront()
    if query:
        base = search_products(base, query)
    search_scope = list(base)

    def keep(p):
        if sel['category'] and (not p.category or p.category.slug != sel['category']):
            return False
        if sel['subcategory'] and (not p.subcategory or p.subcategory.slug != sel['subcategory']):
            return False
        if sel['brand'] and p.brand.lower() != sel['brand'].lower():
            return False
        if sel['color'] and p.color.lower() != sel['color'].lower():
            return False
        if sel['material'] and p.material.lower() != sel['material'].lower():
            return False
        if min_price is not None and p.price < min_price:
            return False
        if max_price is not None and p.price > max_price:
            return False
        if sel['in_stock'] and not p.in_stock:
            return False
        if sel['on_sale'] and not p.is_on_sale:
            return False
        if sel['min_discount'].isdigit() and p.discount_percent < int(sel['min_discount']):
            return False
        min_rating = _decimal(sel['min_rating'])
        if min_rating is not None and (p.rating or 0) < min_rating:
            return False
        return True

    products = [p for p in search_scope if keep(p)]

    units = dict(OrderItem.objects.exclude(order__status=Order.STATUS_CANCELLED)
                 .values_list('product_id').annotate(u=Sum('quantity')))
    sorters = {
        'featured': (lambda p: (not p.is_featured, -p.created_at.timestamp()), False),
        'newest': (lambda p: p.created_at, True),
        'price_low': (lambda p: p.price, False),
        'price_high': (lambda p: p.price, True),
        'discount': (lambda p: p.discount_percent, True),
        'rating': (lambda p: (p.rating or 0, p.review_count), True),
        'popular': (lambda p: units.get(p.id, 0), True),
        'name': (lambda p: p.title.lower(), False),
    }
    key, reverse_ = sorters[sort]
    products.sort(key=key, reverse=reverse_)

    def url_with(**changes):
        params = request.GET.copy()
        for k, v in changes.items():
            if v is None or params.get(k, '').lower() == str(v).lower():
                params.pop(k, None)
            else:
                params[k] = v
        if 'category' in changes:
            params.pop('subcategory', None)
        if 'price_range' in changes:
            params.pop('min_price', None)
            params.pop('max_price', None)
        qs = params.urlencode()
        return f"?{qs}#products-section" if qs else "?#products-section"

    def facet(attr, param):
        counts = {}
        for p in search_scope:
            value = getattr(p, attr)
            if value:
                entry = counts.setdefault(value.lower(), {'name': value, 'count': 0, 'hex': getattr(p, 'color_hex', '')})
                entry['count'] += 1
        out = sorted(counts.values(), key=lambda e: e['name'].lower())
        for e in out:
            e['is_active'] = sel[param].lower() == e['name'].lower()
            e['url'] = url_with(**{param: e['name']})
        return out

    category_facets = [{
        'category': c,
        'count': sum(1 for p in search_scope if p.category_id == c.id),
        'is_active': sel['category'] == c.slug,
        'url': url_with(category=c.slug),
    } for c in categories]
    price_facets = [{
        'label': label,
        'count': sum(1 for p in search_scope if p.price >= lo and (hi is None or p.price <= hi)),
        'is_active': sel['price_range'] == bid,
        'url': url_with(price_range=bid),
    } for bid, label, lo, hi in PRICE_BUCKETS]
    discount_facets = [{
        'label': f"{d}% off or more",
        'count': sum(1 for p in search_scope if p.discount_percent >= d),
        'is_active': sel['min_discount'] == str(d),
        'url': url_with(min_discount=str(d)),
    } for d in (10, 20, 30, 50)]
    discount_facets = [d for d in discount_facets if d['count']]
    rating_facets = [{
        'label': f"{r}★ & above", 'stars': r,
        'count': sum(1 for p in search_scope if (p.rating or 0) >= r),
        'is_active': sel['min_rating'] == str(r),
        'url': url_with(min_rating=str(r)),
    } for r in (4, 3)]
    rating_facets = [r for r in rating_facets if r['count']]

    labels = {
        'brand': 'Brand', 'color': 'Colour', 'material': 'Material', 'min_discount': 'Discount',
        'min_rating': 'Rating', 'in_stock': 'In stock only', 'on_sale': 'On sale',
    }
    active_filters = []
    if query:
        active_filters.append({'label': f'Search: “{query}”', 'remove_url': url_with(q=None)})
    if sel['category']:
        cat = next((c for c in categories if c.slug == sel['category']), None)
        active_filters.append({'label': f"Category: {cat.name if cat else sel['category']}",
                               'remove_url': url_with(category=None)})
    if sel['subcategory']:
        active_filters.append({'label': f"Type: {sel['subcategory'].replace('-', ' ').title()}",
                               'remove_url': url_with(subcategory=None)})
    if min_price is not None or max_price is not None:
        active_filters.append({'label': f"Price: ₹{min_price or 0} – {'₹' + str(max_price) if max_price else 'max'}",
                               'remove_url': url_with(price_range=None, min_price=None, max_price=None)})
    for param, label in labels.items():
        if sel[param]:
            value = '' if param in ('in_stock', 'on_sale') else f": {sel[param]}"
            if param == 'min_discount':
                value = f": {sel[param]}%+"
            if param == 'min_rating':
                value = f": {sel[param]}★+"
            active_filters.append({'label': f"{label}{value}", 'remove_url': url_with(**{param: None})})

    is_landing = not active_filters and sort == 'featured'
    context = {
        'products': products,
        'total_in_scope': len(search_scope),
        'query': query,
        'sort': sort,
        'sort_options': [{'value': v, 'label': l, 'url': url_with(sort=v) if v != sort else '',
                          'is_active': v == sort} for v, l in SORTS],
        'sel': sel,
        'selected_category_slug': sel['category'],
        'selected_subcategory_slug': sel['subcategory'],
        'min_price': sel['min_price'], 'max_price': sel['max_price'],
        'category_facets': category_facets,
        'brand_facets': facet('brand', 'brand'),
        'color_facets': facet('color', 'color'),
        'material_facets': facet('material', 'material'),
        'price_facets': price_facets,
        'discount_facets': discount_facets,
        'rating_facets': rating_facets,
        'in_stock_count': sum(1 for p in search_scope if p.in_stock),
        'on_sale_count': sum(1 for p in search_scope if p.is_on_sale),
        'in_stock_url': url_with(in_stock='1'),
        'on_sale_url': url_with(on_sale='1'),
        'active_filters': active_filters,
        'is_landing': is_landing,
    }

    if is_landing:
        all_active = list(Product.objects.storefront())
        by_id = {p.id: p for p in all_active}
        best_ids = best_seller_ids()
        context.update({
            'banners': HeroBanner.objects.filter(is_active=True),
            'featured_products': [p for p in all_active if p.is_featured][:8],
            'deal_products': sorted([p for p in all_active if p.is_on_sale],
                                    key=lambda p: p.discount_percent, reverse=True)[:8],
            'best_sellers': [by_id[i] for i in best_ids if i in by_id],
            'new_arrivals': sorted(all_active, key=lambda p: p.created_at, reverse=True)[:8],
            'category_sections': [
                {'category': c, 'products': [p for p in all_active if p.category_id == c.id][:8]}
                for c in categories
            ],
        })
        context['category_sections'] = [s for s in context['category_sections'] if s['products']]
    return render(request, 'storefront/home.html', context)


def search_suggest(request):
    """Live suggestions for the search box: completed keywords, products, categories and brands (JSON)."""
    query = ' '.join(request.GET.get('q', '').split())[:60]
    category_slug = request.GET.get('category', '').strip()
    empty = {'query': query, 'keywords': [], 'products': [], 'categories': [], 'brands': [], 'total': 0}
    if len(query) < 2:
        return JsonResponse(empty)

    terms = query.split()
    scope = Product.objects.storefront().select_related('category', 'subcategory')
    if category_slug:
        scope = scope.filter(category__slug=category_slug)
    qs = search_products(scope, query, include_description=False)
    matches = list(qs[:60])
    # Same count the results page will show (it also searches descriptions).
    total = search_products(scope, query).count()

    low = query.lower()
    def rank(p):
        title = p.title.lower()
        words = re.findall(r'\w+', title)
        return (0 if title.startswith(low) else 1 if any(w.startswith(terms[-1].lower()) for w in words) else
                2 if low in title else 3, not p.in_stock, title)
    matches.sort(key=rank)

    # Keyword completions: "shi" -> "shirt", "linen shi" -> "linen shirt"
    last = terms[-1].lower()
    prefix = ' '.join(terms[:-1])
    seen, keywords = set(), []
    sources = [p.title for p in matches] + [p.brand for p in matches if p.brand] + \
              [p.category.name for p in matches if p.category] + [p.subcategory.name for p in matches if p.subcategory]
    for text in sources:
        for word in re.findall(r"[\w'-]+", text):
            w = word.lower()
            if w.startswith(last) and len(w) > 1:
                phrase = f"{prefix} {w}".strip()
                if phrase not in seen:
                    seen.add(phrase)
                    keywords.append({'text': phrase, 'url': f"{reverse('storefront:home')}?{urllib.parse.urlencode({'q': phrase})}#products-section"})
        if len(keywords) >= 5:
            break

    def product_row(p):
        return {
            'title': p.title, 'url': reverse('storefront:product_detail', kwargs={'slug': p.slug}),
            'image': p.image_url, 'price': f"{p.price}", 'mrp': f"{p.mrp}" if p.is_on_sale else '',
            'category': p.category.name if p.category else '', 'in_stock': p.in_stock,
        }

    home = reverse('storefront:home')
    categories = [{'text': c.name, 'url': f"{home}?category={c.slug}#products-section"}
                  for c in Category.objects.filter(_word_start('name', query))[:3]]
    categories += [{'text': f"{s.name} in {s.category.name}",
                    'url': f"{home}?category={s.category.slug}&subcategory={s.slug}#products-section"}
                   for s in SubCategory.objects.filter(_word_start('name', query)).select_related('category')[:3]]
    # "shirt in Western Fashion" – where most matches live
    cat_counts = {}
    for p in matches:
        if p.category:
            cat_counts.setdefault(p.category, 0)
            cat_counts[p.category] += 1
    phrase = keywords[0]['text'] if keywords else query   # "shi" -> "shirt in Western Fashion"
    for cat, n in sorted(cat_counts.items(), key=lambda kv: -kv[1])[:2]:
        row = {'text': f"{phrase} in {cat.name}",
               'url': f"{home}?{urllib.parse.urlencode({'q': phrase, 'category': cat.slug})}#products-section"}
        if phrase == query.lower() or phrase == query:
            row['count'] = n
        categories.append(row)
    brands = sorted({p.brand for p in Product.objects.filter(_word_start('brand', query), is_active=True).only('brand')})[:3]

    return JsonResponse({
        'query': query,
        'keywords': keywords,
        'products': [product_row(p) for p in matches[:6]],
        'categories': categories[:5],
        'brands': [{'text': b, 'url': f"{home}?{urllib.parse.urlencode({'brand': b})}#products-section"} for b in brands],
        'total': total,
        'all_url': f"{home}?{urllib.parse.urlencode({'q': query, **({'category': category_slug} if category_slug else {})})}#products-section",
    })


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.storefront(), slug=slug)
    reviews = product.reviews.filter(is_approved=True).select_related('user')
    distribution = {r: 0 for r in range(5, 0, -1)}
    for row in reviews.values('rating').annotate(n=Count('id')):
        distribution[row['rating']] = row['n']
    total = sum(distribution.values())
    rating_rows = [{'stars': s, 'count': n, 'pct': round(n * 100 / total) if total else 0}
                   for s, n in distribution.items()]

    can_review, my_review = False, None
    if request.user.is_authenticated:
        can_review = _has_purchased(request.user, product)
        my_review = product.reviews.filter(user=request.user).first()

    related = (Product.objects.storefront().filter(category=product.category).exclude(id=product.id)[:4]
               if product.category_id else [])
    return render(request, 'storefront/product_detail.html', {
        'product': product,
        'reviews': reviews[:20],
        'rating_rows': rating_rows,
        'can_review': can_review,
        'my_review': my_review,
        'review_form': ReviewForm(initial={'rating': my_review.rating, 'title': my_review.title,
                                           'comment': my_review.comment} if my_review else None),
        'related_products': related,
        'wishlist_ids': _wishlist_ids(request),
    })


def _has_purchased(user, product):
    return OrderItem.objects.filter(product=product, order__user=user).exclude(
        order__status=Order.STATUS_CANCELLED).exists()


@login_required
@require_POST
def add_product_review(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    back = reverse('storefront:product_detail', kwargs={'slug': product.slug}) + '#reviews'
    if not _has_purchased(request.user, product):
        messages.error(request, "Only customers who bought this product can review it.")
        return redirect(back)
    form = ReviewForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please choose a rating and write at least 10 characters.")
        return redirect(back)
    review, created = ProductReview.objects.update_or_create(
        product=product, user=request.user,
        defaults={
            'customer_name': request.user.get_full_name() or request.user.username,
            'customer_email': request.user.email,
            'rating': form.cleaned_data['rating'],
            'title': form.cleaned_data['title'],
            'comment': form.cleaned_data['comment'],
            'is_verified_purchase': True,
            'is_approved': False,
        })
    messages.success(request, "Thanks! Your review was sent to the store and will appear once it is approved.")
    return redirect(back)


# --------------------------------------------------------------------------
# Wishlist & newsletter
# --------------------------------------------------------------------------
@require_POST
def toggle_wishlist(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    wishlist = _wishlist_ids(request)
    if product.id in wishlist:
        wishlist.remove(product.id)
        messages.info(request, f"{product.title} removed from your wishlist.")
    else:
        wishlist.add(product.id)
        messages.success(request, f"{product.title} saved to your wishlist.")
    request.session['wishlist'] = sorted(wishlist)
    return safe_redirect(request, request.POST.get('next'), fallback=reverse('storefront:home'))


def wishlist(request):
    ids = _wishlist_ids(request)
    products = Product.objects.storefront().filter(id__in=ids)
    return render(request, 'storefront/wishlist.html', {'products': products, 'wishlist_ids': ids})


@require_POST
def newsletter_signup(request):
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email
    email = request.POST.get('email', '').strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, 'Please enter a valid email address.')
    else:
        NewsletterSubscriber.objects.get_or_create(email=email)
        messages.success(request, "Thanks for subscribing! We'll email you about new arrivals and offers.")
    return safe_redirect(request, request.POST.get('next'), fallback=reverse('storefront:home'))


# --------------------------------------------------------------------------
# Checkout & orders
# --------------------------------------------------------------------------
def _payment_choices(store):
    choices = []
    if razorpay.is_configured():
        choices.append((Order.METHOD_ONLINE, 'Pay online – UPI, cards, net banking, wallets'))
    if store.cod_enabled:
        choices.append((Order.METHOD_COD, 'Cash on Delivery'))
    return choices


def _checkout_initial(user):
    initial = {'customer_name': user.get_full_name() or user.username, 'customer_email': user.email,
               'address_type': 'Home'}
    last = Order.objects.filter(user=user).order_by('-created_at').first()
    if last:
        initial.update({
            'customer_name': last.customer_name, 'customer_phone': last.customer_phone,
            'shipping_address': last.shipping_address, 'city': last.city, 'state': last.state,
            'postal_code': last.postal_code, 'address_type': last.address_type or 'Home',
        })
    return initial


@login_required
def checkout(request):
    store = StoreSettings.load()
    expire_unpaid_orders()
    cart = Cart(request)
    if len(cart) == 0:
        messages.warning(request, "Your bag is empty. Add items before checking out.")
        return redirect('storefront:home')

    payment_choices = _payment_choices(store)
    coupon_code = request.session.get('applied_coupon', '')
    form = None

    if request.method == 'POST':
        action = request.POST.get('action', 'place_order')
        if action in ('apply_coupon', 'remove_coupon'):
            if action == 'apply_coupon':
                code = request.POST.get('coupon_code', '').strip().upper()
                coupon = find_coupon(code)
                if not coupon:
                    messages.error(request, f"'{code}' is not a valid coupon." if code else "Enter a coupon code.")
                else:
                    discount, error = coupon.evaluate(cart.get_total_price())
                    if error:
                        messages.warning(request, error)
                    else:
                        request.session['applied_coupon'] = coupon.code
                        coupon_code = coupon.code
                        messages.success(request, f"Coupon {coupon.code} applied – you save ₹{discount}.")
            else:
                request.session.pop('applied_coupon', None)
                coupon_code = ''
                messages.info(request, "Coupon removed.")
            # keep what the customer already typed, without showing validation errors yet
            form = CheckoutForm(initial=request.POST.dict(), payment_choices=payment_choices)
        else:
            form = CheckoutForm(request.POST, payment_choices=payment_choices)
            if not payment_choices:
                messages.error(request, "This store is not accepting orders right now. Please contact the store.")
            elif cart.has_stock_problems:
                messages.error(request, "Some items in your bag are no longer available in that quantity. Please update your bag.")
                return redirect('cart:cart_detail')
            elif form.is_valid():
                method = form.cleaned_data['payment_method']
                preview = calculate_totals(cart.get_total_price(), find_coupon(coupon_code), store,
                                           gift_wrap=form.cleaned_data.get('gift_wrap'))
                if method == Order.METHOD_ONLINE and preview['total'] < MIN_ONLINE_AMOUNT:
                    messages.error(request, "Online payment needs a total of at least ₹1. Please choose Cash on Delivery.")
                else:
                    try:
                        order = place_order(user=request.user, cart=cart, data=form.cleaned_data, store=store,
                                            coupon_code=coupon_code, payment_method=method)
                    except OrderError as exc:
                        messages.error(request, str(exc))
                    else:
                        if method == Order.METHOD_ONLINE:
                            try:
                                start_online_payment(order, store)
                            except razorpay.RazorpayError as exc:
                                order.status = Order.STATUS_CANCELLED
                                order.payment_status = Order.PAYMENT_FAILED
                                order.payment_error = f"Could not start payment: {exc}"[:255]
                                order.save(update_fields=['status', 'payment_status', 'payment_error', 'updated_at'])
                                order.release_stock()
                                messages.error(request, f"Online payment is not available right now ({exc}). "
                                                        "Your bag is unchanged – please try again or choose Cash on Delivery.")
                                return redirect('storefront:checkout')
                            cart.clear()
                            request.session.pop('applied_coupon', None)
                            return redirect('storefront:order_pay', order_number=order.order_number)
                        cart.clear()
                        request.session.pop('applied_coupon', None)
                        send_order_emails(order, store)
                        messages.success(request, f"Order {order.order_number} placed successfully!")
                        return redirect('storefront:order_detail', order_number=order.order_number)
            else:
                messages.error(request, "Please correct the highlighted details.")

    if form is None:
        form = CheckoutForm(initial=_checkout_initial(request.user), payment_choices=payment_choices)
        if payment_choices:
            form.initial.setdefault('payment_method', payment_choices[0][0])

    coupon = find_coupon(coupon_code)
    gift_wrap_selected = bool(form.data.get('gift_wrap') if form.is_bound else form.initial.get('gift_wrap'))
    totals = calculate_totals(cart.get_total_price(), coupon, store, gift_wrap=gift_wrap_selected)
    if coupon and totals['coupon_error']:
        request.session.pop('applied_coupon', None)
        messages.warning(request, f"Coupon removed: {totals['coupon_error']}")
        coupon = None
        totals = calculate_totals(cart.get_total_price(), None, store, gift_wrap=gift_wrap_selected)

    return render(request, 'storefront/checkout.html', {
        'form': form,
        'cart': cart,
        'totals': totals,
        'totals_without_gift': calculate_totals(cart.get_total_price(), coupon, store, gift_wrap=False),
        'applied_coupon': coupon.code if coupon else '',
        'suggested_coupons': Coupon.objects.filter(is_active=True, show_at_checkout=True)[:4],
        'payment_choices': payment_choices,
        'online_payments_enabled': razorpay.is_configured(),
    })


@login_required
def order_detail(request, order_number):
    expire_unpaid_orders()
    order = get_object_or_404(Order.objects.prefetch_related('items__product'),
                              order_number=order_number, user=request.user)
    return render(request, 'storefront/order_success.html', {
        'order': order,
        'recommendations': recommendations_for(request.user),
        'wishlist_ids': _wishlist_ids(request),
    })


@login_required
def my_orders(request):
    expire_unpaid_orders()
    orders = request.user.orders.prefetch_related('items__product').order_by('-created_at')
    reviewed = set(ProductReview.objects.filter(user=request.user).values_list('product_id', flat=True))
    return render(request, 'storefront/my_orders.html', {
        'orders': orders,
        'reviewed_ids': reviewed,
        'recommendations': recommendations_for(request.user),
        'wishlist_ids': _wishlist_ids(request),
    })


# --------------------------------------------------------------------------
# Online payment (Razorpay)
# --------------------------------------------------------------------------
def _own_order(request, order_number):
    return get_object_or_404(Order, order_number=order_number, user=request.user)


@login_required
def order_pay(request, order_number):
    expire_unpaid_orders()
    order = _own_order(request, order_number)
    if order.is_paid:
        return redirect('storefront:order_detail', order_number=order.order_number)
    if not order.awaiting_online_payment or not razorpay.is_configured():
        messages.info(request, "This order cannot be paid online any more.")
        return redirect('storefront:order_detail', order_number=order.order_number)
    store = StoreSettings.load()
    try:
        start_online_payment(order, store)
    except razorpay.RazorpayError as exc:
        messages.error(request, f"Could not connect to the payment gateway: {exc}. Please try again in a moment.")
        return redirect('storefront:order_detail', order_number=order.order_number)
    return render(request, 'storefront/order_pay.html', {
        'order': order,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
        'amount_paise': razorpay.to_paise(order.total_amount),
        'test_mode': razorpay.is_test_mode(),
        'pay_before': order.created_at + PAYMENT_WINDOW,
    })


@login_required
@require_POST
def order_pay_verify(request, order_number):
    order = _own_order(request, order_number)
    payment_id = request.POST.get('razorpay_payment_id', '').strip()
    rp_order_id = request.POST.get('razorpay_order_id', '').strip()
    signature = request.POST.get('razorpay_signature', '').strip()
    if order.is_paid:
        return redirect('storefront:order_detail', order_number=order.order_number)
    if rp_order_id != order.razorpay_order_id or not razorpay.verify_payment_signature(rp_order_id, payment_id, signature):
        logger.warning("Razorpay signature check failed for %s", order.order_number)
        mark_payment_failed(order, 'Payment could not be verified.', payment_id)
        messages.error(request, "We could not verify this payment. If money was deducted, it will be "
                                "confirmed automatically or refunded – please contact the store.")
        return redirect('storefront:order_detail', order_number=order.order_number)
    order, _ = mark_order_paid(order, payment_id, store=StoreSettings.load())
    messages.success(request, f"Payment received – thank you! Order {order.order_number} is confirmed.")
    return redirect('storefront:order_detail', order_number=order.order_number)


@login_required
@require_POST
def order_pay_failed(request, order_number):
    order = _own_order(request, order_number)
    reason = request.POST.get('reason', '')[:200]
    mark_payment_failed(order, reason or 'Payment was cancelled or failed.', request.POST.get('payment_id', '')[:64])
    return JsonResponse({'ok': True})


@csrf_exempt
@require_POST
def razorpay_webhook(request):
    """Razorpay calls this URL directly (server to server), so it works even if the customer closes the browser."""
    if not razorpay.verify_webhook_signature(request.body, request.headers.get('X-Razorpay-Signature', '')):
        return HttpResponseBadRequest('invalid signature')
    try:
        event = json.loads(request.body.decode('utf-8'))
        payment = event['payload']['payment']['entity']
    except (ValueError, KeyError, TypeError):
        return HttpResponse('ignored')
    order = Order.objects.filter(razorpay_order_id=payment.get('order_id') or '').first()
    if not order:
        return HttpResponse('unknown order')
    kind = event.get('event', '')
    if kind in ('payment.captured', 'order.paid'):
        if int(payment.get('amount', 0)) != razorpay.to_paise(order.total_amount):
            logger.error("Webhook amount mismatch for %s", order.order_number)
            return HttpResponse('amount mismatch')
        mark_order_paid(order, payment.get('id', ''), store=StoreSettings.load())
    elif kind == 'payment.failed':
        mark_payment_failed(order, payment.get('error_description') or 'Payment failed.', payment.get('id', ''))
    return HttpResponse('ok')


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------
def _login_and_remember(request, user, backend='django.contrib.auth.backends.ModelBackend'):
    login(request, user, backend=backend)
    request.session.set_expiry(SESSION_LIFETIME)


def user_register(request):
    if request.user.is_authenticated:
        return redirect('storefront:home')
    next_url = safe_next_url(request, request.GET.get('next'), fallback=reverse('storefront:home'))
    form = CustomerRegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        _login_and_remember(request, user)
        messages.success(request, f"Welcome, {user.first_name or user.username}! Your account has been created.")
        return redirect(next_url)
    return render(request, 'storefront/register.html', {'form': form, 'next_url': next_url})


def user_login(request):
    if request.user.is_authenticated:
        return redirect('storefront:home')
    next_url = safe_next_url(request, request.GET.get('next'), fallback=reverse('storefront:home'))
    form = CustomerLoginForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.cleaned_data['user']
        _login_and_remember(request, user)
        messages.success(request, f"Welcome back, {user.first_name or user.username}!")
        return redirect(next_url)
    return render(request, 'storefront/login.html', {'form': form, 'next_url': next_url})


@require_POST
def user_logout(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect('storefront:home')


GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token'
GOOGLE_USERINFO_URL = 'https://openidconnect.googleapis.com/v1/userinfo'


def _google_json(url, data=None, token=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None)
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode('utf-8'))


def google_login(request):
    """Real "Sign in with Google" (OAuth 2.0 authorization-code flow).

    Only works when GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are set. The email is
    trusted only when Google says it is verified, and staff accounts can never be
    signed into through Google.
    """
    client_id, client_secret = settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET
    if not (client_id and client_secret):
        messages.info(request, "Google sign-in is not set up for this store. Please use email and password.")
        return redirect('storefront:user_login')
    redirect_uri = request.build_absolute_uri(reverse('storefront:google_login'))

    if 'code' not in request.GET and 'error' not in request.GET:
        state = secrets.token_urlsafe(32)
        request.session['google_oauth_state'] = state
        request.session['google_oauth_next'] = safe_next_url(request, request.GET.get('next'),
                                                             fallback=reverse('storefront:home'))
        params = urllib.parse.urlencode({
            'client_id': client_id, 'redirect_uri': redirect_uri, 'response_type': 'code',
            'scope': 'openid email profile', 'state': state, 'prompt': 'select_account',
        })
        return redirect(f"{GOOGLE_AUTH_URL}?{params}")

    expected_state = request.session.pop('google_oauth_state', None)
    next_url = request.session.pop('google_oauth_next', reverse('storefront:home'))
    if request.GET.get('error') or not expected_state or not secrets.compare_digest(
            expected_state, request.GET.get('state', '')):
        messages.error(request, "Google sign-in was cancelled or could not be verified. Please try again.")
        return redirect('storefront:user_login')
    try:
        token = _google_json(GOOGLE_TOKEN_URL, data={
            'code': request.GET['code'], 'client_id': client_id, 'client_secret': client_secret,
            'redirect_uri': redirect_uri, 'grant_type': 'authorization_code'})
        info = _google_json(GOOGLE_USERINFO_URL, token=token['access_token'])
    except (urllib.error.URLError, KeyError, ValueError):
        logger.exception("Google OAuth exchange failed")
        messages.error(request, "Could not reach Google. Please try again or use email and password.")
        return redirect('storefront:user_login')

    email = (info.get('email') or '').lower()
    if not email or not info.get('email_verified'):
        messages.error(request, "Your Google account email is not verified.")
        return redirect('storefront:user_login')

    user = User.objects.filter(email__iexact=email).first()
    if user and (user.is_staff or user.is_superuser):
        messages.error(request, "Store staff accounts must sign in with their password.")
        return redirect('storefront:user_login')
    if user and not user.is_active:
        messages.error(request, "This account is disabled.")
        return redirect('storefront:user_login')
    if not user:
        base = email.split('@')[0][:140] or 'customer'
        username, n = base, 1
        while User.objects.filter(username=username).exists():
            username, n = f"{base}{n}", n + 1
        user = User.objects.create_user(username=username, email=email,
                                        first_name=info.get('given_name', '')[:150],
                                        last_name=info.get('family_name', '')[:150])
        user.set_unusable_password()
        user.save()
    _login_and_remember(request, user)
    messages.success(request, f"Welcome, {user.first_name or user.username}! Signed in with Google.")
    return redirect(next_url)


# --------------------------------------------------------------------------
# Information pages (required by payment gateways such as Razorpay)
# --------------------------------------------------------------------------
PAGES = {
    'shipping': ('Shipping policy', 'shipping_policy'),
    'returns': ('Returns & refund policy', 'returns_policy'),
    'privacy': ('Privacy policy', 'privacy_policy'),
    'terms': ('Terms & conditions', 'terms'),
    'about': (None, 'about_text'),
    'contact': ('Contact us', None),
}


def info_page(request, slug):
    if slug not in PAGES:
        raise Http404
    store = StoreSettings.load()
    title, field = PAGES[slug]
    if slug == 'about':
        title = store.about_title or 'About us'
    body = getattr(store, field) if field else ''
    return render(request, 'storefront/info_page.html', {'page_title': title, 'body': body, 'slug': slug})
