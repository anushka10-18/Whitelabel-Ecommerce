import io
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.orders.models import Coupon, Order, OrderItem
from apps.products.models import Category, Product, ProductReview
from apps.storefront.models import StoreSettings


def png(name='p.png'):
    buf = io.BytesIO()
    Image.new('RGB', (20, 20), 'red').save(buf, 'PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class DashboardTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('owner', 'o@example.com', 'Str0ng-pass-123', is_staff=True)
        self.customer = User.objects.create_user('buyer', 'b@example.com', 'Str0ng-pass-123')
        self.cat = Category.objects.create(name='Kurtas')
        self.product = Product.objects.create(title='Desk Mat', description='Felt', price=Decimal('250'), stock_quantity=15)

    def test_access_control(self):
        self.assertEqual(self.client.get(reverse('admin_dashboard:overview')).status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse('admin_dashboard:overview')).status_code, 302)
        self.client.force_login(self.staff)
        for name in ('overview', 'products_list', 'product_add', 'orders_list', 'categories_list', 'coupons_list',
                     'reviews_list', 'store_settings', 'banners_list', 'banner_add', 'coupon_add', 'subscribers_list'):
            self.assertEqual(self.client.get(reverse(f'admin_dashboard:{name}')).status_code, 200, name)

    def test_login_next_is_safe(self):
        r = self.client.post(reverse('admin_dashboard:login') + '?next=https://evil.example.com',
                             {'username': 'owner', 'password': 'Str0ng-pass-123'})
        self.assertEqual(r['Location'], reverse('admin_dashboard:overview'))

    def test_add_product_with_sizes_and_photos(self):
        self.client.force_login(self.staff)
        data = {
            'title': 'Block Print Kurta', 'brand': 'Jaipur Hands', 'category': self.cat.id, 'price': '999',
            'mrp': '1299', 'stock_quantity': '0', 'description': 'Cotton kurta', 'is_active': 'on',
            'color': 'Indigo', 'color_hex': '#1e3a8a', 'material': 'Cotton',
            'sizes-TOTAL_FORMS': '3', 'sizes-INITIAL_FORMS': '0', 'sizes-MIN_NUM_FORMS': '0', 'sizes-MAX_NUM_FORMS': '1000',
            'sizes-0-size': 'M', 'sizes-0-stock': '4', 'sizes-0-sort_order': '1',
            'sizes-1-size': 'L', 'sizes-1-stock': '3', 'sizes-1-sort_order': '2',
            'sizes-2-size': '', 'sizes-2-stock': '', 'sizes-2-sort_order': '0',
            'image': png(), 'gallery_images': [png('a.png'), png('b.png')],
        }
        r = self.client.post(reverse('admin_dashboard:product_add'), data)
        product = Product.objects.get(title='Block Print Kurta')
        self.assertRedirects(r, reverse('admin_dashboard:product_edit', args=[product.pk]))
        self.assertEqual(product.stock_quantity, 7)
        self.assertEqual(product.images.count(), 2)
        self.assertEqual(product.discount_percent, 23)
        self.assertEqual(product.brand, 'Jaipur Hands')

    def test_mrp_below_price_rejected(self):
        self.client.force_login(self.staff)
        r = self.client.post(reverse('admin_dashboard:product_add'), {
            'title': 'X', 'price': '500', 'mrp': '400', 'stock_quantity': '1', 'description': 'd',
            'sizes-TOTAL_FORMS': '0', 'sizes-INITIAL_FORMS': '0', 'sizes-MIN_NUM_FORMS': '0', 'sizes-MAX_NUM_FORMS': '1000'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('mrp', r.context['form'].errors)

    def test_toggle_visibility(self):
        self.client.force_login(self.staff)
        self.client.post(reverse('admin_dashboard:product_toggle_visibility', args=[self.product.pk]))
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)

    def test_cancel_returns_stock_once_and_cannot_reopen(self):
        order = Order.objects.create(customer_name='C', customer_email='c@x.com', shipping_address='x', total_amount=500)
        OrderItem.objects.create(order=order, product=self.product, quantity=2, price_at_purchase=250)
        Product.objects.filter(pk=self.product.pk).update(stock_quantity=13)
        self.client.force_login(self.staff)
        url = reverse('admin_dashboard:order_detail', args=[order.pk])
        self.client.post(url, {'status': 'Cancelled', 'payment_status': 'Pending'})
        self.client.post(url, {'status': 'Cancelled', 'payment_status': 'Pending'})
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 15)
        self.client.post(url, {'status': 'Processing', 'payment_status': 'Pending'})
        order.refresh_from_db()
        self.assertEqual(order.status, 'Cancelled')

    def test_mark_cod_paid_sets_paid_at(self):
        order = Order.objects.create(customer_name='C', customer_email='c@x.com', shipping_address='x', total_amount=500)
        self.client.force_login(self.staff)
        self.client.post(reverse('admin_dashboard:order_detail', args=[order.pk]), {'status': 'Delivered', 'payment_status': 'Paid'})
        order.refresh_from_db()
        self.assertTrue(order.is_paid)
        self.assertIsNotNone(order.paid_at)

    def test_store_settings_change_storefront(self):
        self.client.force_login(self.staff)
        form = self.client.get(reverse('admin_dashboard:store_settings')).context['form']
        data = {k: ('' if v is None else v) for k, v in form.initial.items() if k not in ('logo', 'about_image')}
        data.update({'store_name': 'Nanded Silks', 'accent_color': '#aa0000', 'dark_color': '#111111',
                     'cod_enabled': 'on', 'gift_wrap_enabled': 'on', 'gstin': ''})
        r = self.client.post(reverse('admin_dashboard:store_settings'), data)
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        self.assertEqual(StoreSettings.load().store_name, 'Nanded Silks')
        self.assertContains(self.client.get('/'), 'Nanded Silks')

    def test_coupon_crud_and_validation(self):
        self.client.force_login(self.staff)
        r = self.client.post(reverse('admin_dashboard:coupon_add'), {'code': 'bad code', 'discount_type': 'percent', 'value': '10', 'min_order': '0'})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse('admin_dashboard:coupon_add'), {'code': 'save15', 'discount_type': 'percent', 'value': '150', 'min_order': '0'})
        self.assertEqual(r.status_code, 200)
        self.client.post(reverse('admin_dashboard:coupon_add'), {'code': 'save15', 'discount_type': 'percent', 'value': '15', 'min_order': '0', 'is_active': 'on'})
        self.assertTrue(Coupon.objects.filter(code='SAVE15').exists())

    def test_review_moderation(self):
        review = ProductReview.objects.create(product=self.product, customer_name='B', rating=5, comment='Very nice mat')
        self.client.force_login(self.staff)
        self.client.post(reverse('admin_dashboard:review_action', args=[review.pk]), {'action': 'approve'})
        review.refresh_from_db()
        self.assertTrue(review.is_approved)

    def test_categories(self):
        self.client.force_login(self.staff)
        self.client.post(reverse('admin_dashboard:categories_list'), {'add_category': '1', 'cat-name': 'Sarees'})
        sarees = Category.objects.get(name='Sarees')
        self.client.post(reverse('admin_dashboard:categories_list'), {'add_subcategory': '1', 'sub-category': sarees.id, 'sub-name': 'Silk'})
        self.assertEqual(sarees.subcategories.count(), 1)


class ProductEditRoundTripTests(TestCase):
    def test_edit_keeps_sizes_and_allows_removing_one(self):
        from apps.products.models import ProductVariant
        staff = User.objects.create_user('owner', 'o@example.com', 'Str0ng-pass-123', is_staff=True)
        p = Product.objects.create(title='Kurta', description='d', price=Decimal('500'))
        m = ProductVariant.objects.create(product=p, size='M', stock=2, sort_order=1)
        l = ProductVariant.objects.create(product=p, size='L', stock=3, sort_order=2)
        p.sync_stock_from_variants()
        self.client.force_login(staff)
        r = self.client.get(reverse('admin_dashboard:product_edit', args=[p.pk]))
        form, formset = r.context['form'], r.context['formset']
        data = {k: v for k, v in form.initial.items() if v is not None and k not in ('image', 'size_chart', 'stock_quantity')}
        data['is_active'] = 'on'
        data['price'] = '450'
        mgmt = formset.management_form
        for name in ('TOTAL_FORMS', 'INITIAL_FORMS', 'MIN_NUM_FORMS', 'MAX_NUM_FORMS'):
            data[f'sizes-{name}'] = mgmt[name].value()
        for i, f in enumerate(formset.forms):
            data[f'sizes-{i}-id'] = f.instance.pk or ''
            data[f'sizes-{i}-size'] = f.instance.size if f.instance.pk else ''
            data[f'sizes-{i}-stock'] = f.instance.stock if f.instance.pk else '0'
            data[f'sizes-{i}-sort_order'] = f.instance.sort_order if f.instance.pk else '0'
        data['sizes-1-DELETE'] = 'on'   # remove size L
        data['sizes-2-size'] = 'XL'      # add size XL
        data['sizes-2-stock'] = '5'
        r = self.client.post(reverse('admin_dashboard:product_edit', args=[p.pk]), data)
        self.assertEqual(r.status_code, 302, r.context and (r.context['form'].errors, r.context['formset'].errors))
        p.refresh_from_db()
        self.assertEqual(sorted(p.variants.values_list('size', flat=True)), ['M', 'XL'])
        self.assertEqual(p.stock_quantity, 7)
        self.assertEqual(p.price, Decimal('450'))
