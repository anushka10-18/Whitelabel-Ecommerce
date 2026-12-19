from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.orders.models import Coupon, Order, OrderItem
from apps.products.models import Category, Product, ProductReview, ProductVariant
from apps.storefront.models import NewsletterSubscriber, StoreSettings

CHECKOUT_DATA = {
    'customer_name': 'Asha Patil', 'customer_phone': '9876543210', 'customer_email': 'asha@example.com',
    'shipping_address': 'Flat 4, MG Road', 'city': 'Pune', 'state': 'Maharashtra', 'postal_code': '411001',
    'address_type': 'Home', 'payment_method': Order.METHOD_COD, 'action': 'place_order',
}


class StoreTestCase(TestCase):
    def setUp(self):
        self.store = StoreSettings.load()
        self.store.store_name = 'Saree Corner'
        self.store.shipping_fee = Decimal('50')
        self.store.free_shipping_threshold = Decimal('2000')
        self.store.save()
        self.cat = Category.objects.create(name='Sarees')
        self.saree = Product.objects.create(title='Cotton Saree', description='Soft', price=Decimal('1000'),
                                            stock_quantity=5, category=self.cat, brand='Handloom Co',
                                            color='Red', material='Cotton', mrp=Decimal('1250'))
        self.kurta = Product.objects.create(title='Linen Kurta', description='Airy', price=Decimal('800'),
                                            stock_quantity=0, category=self.cat)
        ProductVariant.objects.create(product=self.kurta, size='M', stock=2)
        ProductVariant.objects.create(product=self.kurta, size='L', stock=0)
        self.kurta.sync_stock_from_variants()
        self.user = User.objects.create_user('asha', 'asha@example.com', 'Str0ng-pass-123', first_name='Asha')

    def login(self, user=None):
        self.client.force_login(user or self.user)

    def add(self, product, qty=1, size=''):
        return self.client.post(reverse('cart:cart_add', args=[product.id]), {'quantity': qty, 'size': size})


class WhiteLabelTests(StoreTestCase):
    def test_store_name_and_colour_come_from_settings(self):
        self.store.accent_color = '#123456'
        self.store.save()
        html = self.client.get('/').content.decode()
        self.assertIn('Saree Corner', html)
        self.assertIn('--aura-gold-600: #123456', html)
        self.assertNotIn('AURA', html)

    def test_policy_pages_exist(self):
        for slug in ('shipping', 'returns', 'privacy', 'terms', 'contact', 'about'):
            self.assertEqual(self.client.get(reverse('storefront:info_page', args=[slug])).status_code, 200)
        self.assertEqual(self.client.get('/pages/nope/').status_code, 404)

    def test_no_fake_ratings_or_discounts(self):
        self.assertIsNone(self.saree.rating)
        self.assertEqual(self.saree.review_count, 0)
        self.assertEqual(self.saree.discount_percent, 20)  # from vendor MRP 1250 -> 1000
        self.assertEqual(self.kurta.discount_percent, 0)   # no MRP -> no fake discount
        html = self.client.get(reverse('storefront:product_detail', args=[self.saree.slug])).content.decode()
        self.assertIn('No reviews yet', html)
        self.assertNotIn('verified ratings', html)

    def test_whatsapp_hidden_without_number(self):
        self.assertNotIn('storeWhatsappWidget', self.client.get('/').content.decode())
        self.store.whatsapp_number = '+91 98765 43210'
        self.store.save()
        self.assertIn("const phone = '919876543210'", self.client.get('/').content.decode())

    def test_filters_use_real_fields(self):
        r = self.client.get('/?brand=Handloom+Co')
        self.assertEqual([p.id for p in r.context['products']], [self.saree.id])
        r = self.client.get('/?on_sale=1')
        self.assertEqual([p.id for p in r.context['products']], [self.saree.id])
        r = self.client.get('/?q=linen')
        self.assertEqual([p.id for p in r.context['products']], [self.kurta.id])

    def test_newsletter_saved_in_database(self):
        self.client.post(reverse('storefront:newsletter_signup'), {'email': 'Fan@Example.com'})
        self.assertTrue(NewsletterSubscriber.objects.filter(email='fan@example.com').exists())


class CartTests(StoreTestCase):
    def test_cart_uses_current_database_price(self):
        self.add(self.saree)
        Product.objects.filter(pk=self.saree.pk).update(price=Decimal('3000'))
        r = self.client.get(reverse('cart:cart_detail'))
        self.assertEqual(r.context['cart'].get_total_price(), Decimal('3000'))

    def test_size_required_and_capped_by_size_stock(self):
        r = self.add(self.kurta)  # no size
        self.assertRedirects(r, reverse('storefront:product_detail', args=[self.kurta.slug]), fetch_redirect_response=False)
        self.add(self.kurta, qty=5, size='M')
        self.assertEqual(self.client.session['shopping_cart']['%d_M' % self.kurta.id]['quantity'], 2)
        self.add(self.kurta, qty=1, size='L')  # sold out size
        self.assertNotIn('%d_L' % self.kurta.id, self.client.session['shopping_cart'])
        self.add(self.kurta, qty=1, size='XXL')  # size that does not exist
        self.assertNotIn('%d_XXL' % self.kurta.id, self.client.session['shopping_cart'])

    def test_hidden_product_drops_out_of_cart(self):
        self.add(self.saree)
        Product.objects.filter(pk=self.saree.pk).update(is_active=False)
        self.assertEqual(len(self.client.get(reverse('cart:cart_detail')).context['cart']), 0)


class CheckoutTests(StoreTestCase):
    def test_checkout_requires_login(self):
        self.add(self.saree)
        r = self.client.get(reverse('storefront:checkout'))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('storefront:user_login'), r['Location'])

    def test_cod_order_is_pending_not_paid_and_stock_reduced(self):
        self.login()
        self.add(self.saree, qty=2)
        self.add(self.kurta, qty=1, size='M')
        r = self.client.post(reverse('storefront:checkout'), CHECKOUT_DATA)
        order = Order.objects.get()
        self.assertRedirects(r, reverse('storefront:order_detail', args=[order.order_number]))
        self.assertEqual(order.payment_status, Order.PAYMENT_PENDING)
        self.assertEqual(order.payment_method, Order.METHOD_COD)
        self.assertEqual(order.subtotal_amount, Decimal('2800'))
        self.assertEqual(order.shipping_amount, Decimal('0'))  # over free threshold
        self.assertEqual(order.total_amount, Decimal('2800'))
        self.saree.refresh_from_db(); self.kurta.refresh_from_db()
        self.assertEqual(self.saree.stock_quantity, 3)
        self.assertEqual(self.kurta.variants.get(size='M').stock, 1)
        self.assertEqual(self.kurta.stock_quantity, 1)
        self.assertEqual(order.items.get(size='M').product_title, 'Linen Kurta')
        self.assertEqual(len(self.client.session['shopping_cart']), 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(order.order_number, mail.outbox[0].body)

    def test_shipping_fee_below_threshold(self):
        self.login()
        self.add(self.saree)
        self.client.post(reverse('storefront:checkout'), CHECKOUT_DATA)
        self.assertEqual(Order.objects.get().total_amount, Decimal('1050'))

    def test_no_fake_address_when_fields_empty(self):
        self.login()
        self.add(self.saree)
        data = dict(CHECKOUT_DATA, shipping_address='', postal_code='12', customer_phone='123')
        r = self.client.post(reverse('storefront:checkout'), data)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Order.objects.exists())
        self.assertTrue(r.context['form'].errors.keys() >= {'shipping_address', 'postal_code', 'customer_phone'})

    def test_stock_changed_after_adding_to_cart(self):
        self.login()
        self.add(self.saree, qty=3)
        Product.objects.filter(pk=self.saree.pk).update(stock_quantity=1)
        r = self.client.post(reverse('storefront:checkout'), CHECKOUT_DATA)
        self.assertRedirects(r, reverse('cart:cart_detail'))
        self.assertFalse(Order.objects.exists())

    def test_coupon_from_database_with_limits(self):
        Coupon.objects.create(code='DIWALI10', discount_type=Coupon.TYPE_PERCENT, value=Decimal('10'), usage_limit=1)
        self.login()
        self.add(self.saree)
        self.client.post(reverse('storefront:checkout'), {'action': 'apply_coupon', 'coupon_code': 'diwali10'})
        self.assertEqual(self.client.session['applied_coupon'], 'DIWALI10')
        self.client.post(reverse('storefront:checkout'), CHECKOUT_DATA)
        order = Order.objects.get()
        self.assertEqual(order.discount_amount, Decimal('100'))
        self.assertEqual(order.coupon_code, 'DIWALI10')
        self.assertEqual(Coupon.objects.get().times_used, 1)
        # limit reached: cannot be used again
        self.add(self.saree)
        r = self.client.post(reverse('storefront:checkout'), {'action': 'apply_coupon', 'coupon_code': 'DIWALI10'})
        self.assertNotIn('applied_coupon', self.client.session)

    def test_unknown_coupon_rejected(self):
        self.login()
        self.add(self.saree)
        self.client.post(reverse('storefront:checkout'), {'action': 'apply_coupon', 'coupon_code': 'FESTIVE20'})
        self.assertNotIn('applied_coupon', self.client.session)

    def test_cod_disabled_means_no_orders(self):
        self.store.cod_enabled = False
        self.store.save()
        self.login()
        self.add(self.saree)
        self.client.post(reverse('storefront:checkout'), CHECKOUT_DATA)
        self.assertFalse(Order.objects.exists())


class PrivacyAndSecurityTests(StoreTestCase):
    def make_order(self, user):
        order = Order.objects.create(user=user, customer_name='Asha Patil', customer_email='asha@example.com',
                                     shipping_address='Secret street 1', city='Pune', postal_code='411001',
                                     total_amount=Decimal('1000'))
        OrderItem.objects.create(order=order, product=self.saree, quantity=1, price_at_purchase=Decimal('1000'))
        return order

    def test_other_people_cannot_see_an_order(self):
        order = self.make_order(self.user)
        url = reverse('storefront:order_detail', args=[order.order_number])
        self.assertEqual(self.client.get(url).status_code, 302)  # anonymous -> login
        stranger = User.objects.create_user('t', 't@example.com', 'Str0ng-pass-123')
        self.login(stranger)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotContains(self.client.get(reverse('storefront:my_orders')), order.order_number)
        self.login()
        self.assertContains(self.client.get(url), 'Secret street 1')

    def test_my_orders_does_not_match_by_name(self):
        self.make_order(None)  # guest order whose name contains "a"
        user = User.objects.create_user('a', 'other@example.com', 'Str0ng-pass-123')
        self.login(user)
        self.assertEqual(len(self.client.get(reverse('storefront:my_orders')).context['orders']), 0)

    def test_open_redirect_blocked(self):
        r = self.client.post(reverse('storefront:user_login') + '?next=https://evil.example.com/',
                             {'username_or_email': 'asha', 'password': 'Str0ng-pass-123'})
        self.assertEqual(r['Location'], '/')
        r = self.client.post(reverse('storefront:toggle_wishlist', args=[self.saree.id]), {'next': '//evil.example.com'})
        self.assertFalse(r['Location'].startswith('//evil'))

    def test_google_page_cannot_log_in_without_google(self):
        admin = User.objects.create_superuser('boss', 'boss@example.com', 'Str0ng-pass-123')
        r = self.client.post(reverse('storefront:google_login'),
                             {'google_email': 'boss@example.com', 'google_password': 'anything'})
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(r.status_code, 302)
        self.assertFalse(self.client.get(reverse('admin_dashboard:overview')).status_code == 200)

    @override_settings(GOOGLE_CLIENT_ID='cid', GOOGLE_CLIENT_SECRET='secret')
    def test_google_oauth_checks_state_and_refuses_staff(self):
        r = self.client.get(reverse('storefront:google_login'))
        self.assertTrue(r['Location'].startswith('https://accounts.google.com/'))
        state = self.client.session['google_oauth_state']
        bad = self.client.get(reverse('storefront:google_login'), {'code': 'x', 'state': 'wrong'})
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertIn(reverse('storefront:user_login'), bad['Location'])

        User.objects.create_superuser('boss', 'boss@example.com', 'Str0ng-pass-123')
        self.client.get(reverse('storefront:google_login'))
        state = self.client.session['google_oauth_state']
        replies = [{'access_token': 't'}, {'email': 'boss@example.com', 'email_verified': True}]
        with mock.patch('apps.storefront.views._google_json', side_effect=replies):
            self.client.get(reverse('storefront:google_login'), {'code': 'x', 'state': state})
        self.assertNotIn('_auth_user_id', self.client.session)

        self.client.get(reverse('storefront:google_login'))
        state = self.client.session['google_oauth_state']
        replies = [{'access_token': 't'}, {'email': 'new@example.com', 'email_verified': True, 'given_name': 'New'}]
        with mock.patch('apps.storefront.views._google_json', side_effect=replies):
            self.client.get(reverse('storefront:google_login'), {'code': 'x', 'state': state})
        new_user = User.objects.get(email='new@example.com')
        self.assertEqual(int(self.client.session['_auth_user_id']), new_user.id)
        self.assertFalse(new_user.has_usable_password())

    def test_logout_requires_post(self):
        self.login()
        self.assertEqual(self.client.get(reverse('storefront:user_logout')).status_code, 405)
        self.client.post(reverse('storefront:user_logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_weak_password_rejected(self):
        r = self.client.post(reverse('storefront:user_register'), {
            'full_name': 'X Y', 'email': 'x@example.com', 'password': '123456', 'confirm_password': '123456'})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email='x@example.com').exists())


class ReviewTests(StoreTestCase):
    def test_must_be_logged_in_buyer_and_starts_hidden(self):
        url = reverse('storefront:add_product_review', args=[self.saree.id])
        self.client.post(url, {'rating': 5, 'comment': 'Lovely fabric and colour'})
        self.assertFalse(ProductReview.objects.exists())  # anonymous
        self.login()
        self.client.post(url, {'rating': 5, 'comment': 'Lovely fabric and colour'})
        self.assertFalse(ProductReview.objects.exists())  # did not buy
        order = Order.objects.create(user=self.user, customer_name='Asha', customer_email='a@x.com',
                                     shipping_address='x', total_amount=1000)
        OrderItem.objects.create(order=order, product=self.saree, quantity=1, price_at_purchase=1000)
        self.client.post(url, {'rating': 4, 'comment': 'Lovely fabric and colour'})
        review = ProductReview.objects.get()
        self.assertFalse(review.is_approved)
        self.assertTrue(review.is_verified_purchase)
        self.assertIsNone(Product.objects.storefront().get(pk=self.saree.pk).rating)
        review.is_approved = True
        review.save()
        self.assertEqual(Product.objects.storefront().get(pk=self.saree.pk).rating, 4)
        # a second post updates the same review instead of adding fake extra ones
        self.client.post(url, {'rating': 2, 'comment': 'Colour faded after wash'})
        self.assertEqual(ProductReview.objects.count(), 1)
        self.assertFalse(ProductReview.objects.get().is_approved)


class SearchSuggestTests(StoreTestCase):
    def suggest(self, q, **extra):
        r = self.client.get(reverse('storefront:search_suggest'), {'q': q, **extra})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_short_query_returns_nothing(self):
        data = self.suggest('s')
        self.assertEqual(data['products'], [])
        self.assertEqual(data['total'], 0)

    def test_partial_word_completes_and_finds_products(self):
        data = self.suggest('sar')
        self.assertIn('saree', [k['text'] for k in data['keywords']])
        # The kurta also matches (it's in the "Sarees" category) but the title match ranks first.
        self.assertEqual([p['title'] for p in data['products']], ['Cotton Saree', 'Linen Kurta'])
        self.assertTrue(data['all_url'].startswith('/?q=sar'))

    def test_matches_brand_colour_and_material(self):
        for q in ('handloom', 'red', 'cotton'):
            self.assertEqual(self.suggest(q)['products'][0]['title'], 'Cotton Saree', q)
        self.assertIn('Handloom Co', [b['text'] for b in self.suggest('handl')['brands']])

    def test_multi_word_query(self):
        titles = [p['title'] for p in self.suggest('linen kur')['products']]
        self.assertEqual(titles, ['Linen Kurta'])

    def test_hidden_products_are_excluded(self):
        self.saree.is_active = False
        self.saree.save()
        self.assertNotIn('Cotton Saree', [p['title'] for p in self.suggest('saree')['products']])

    def test_matches_start_of_words_only(self):
        # "ott" is inside "Cotton" but doesn't start a word, so it shouldn't match.
        self.assertEqual(self.suggest('ott')['products'], [])
        results = self.client.get('/', {'q': 'ott'}).context['products']
        self.assertNotIn('Cotton Saree', [p.title for p in results])
        self.assertIn('Cotton Saree', [p.title for p in self.client.get('/', {'q': 'cott'}).context['products']])

    def test_unknown_word_is_empty(self):
        data = self.suggest('zzzzqq')
        self.assertEqual((data['products'], data['total']), ([], 0))

    def test_header_has_dropdown_hooks(self):
        html = self.client.get('/').content.decode()
        self.assertIn('id="auraSuggest"', html)
        self.assertIn('search_suggest.js', html)
