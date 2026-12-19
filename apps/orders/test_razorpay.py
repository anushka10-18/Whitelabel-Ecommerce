import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.orders import razorpay
from apps.orders.models import Order
from apps.orders.services import expire_unpaid_orders
from apps.products.models import Product, ProductVariant
from apps.storefront.models import StoreSettings

KEY_ID, KEY_SECRET, HOOK_SECRET = 'rzp_test_abc123', 'test_secret_xyz', 'hook_secret_123'
CHECKOUT = {
    'customer_name': 'Asha Patil', 'customer_phone': '9876543210', 'customer_email': 'asha@example.com',
    'shipping_address': 'Flat 4, MG Road', 'city': 'Pune', 'state': 'Maharashtra', 'postal_code': '411001',
    'payment_method': Order.METHOD_ONLINE, 'action': 'place_order',
}


def sign(message, secret=KEY_SECRET):
    return hmac.new(secret.encode(), message.encode() if isinstance(message, str) else message,
                    hashlib.sha256).hexdigest()


@override_settings(RAZORPAY_KEY_ID=KEY_ID, RAZORPAY_KEY_SECRET=KEY_SECRET, RAZORPAY_WEBHOOK_SECRET=HOOK_SECRET)
class RazorpayFlowTests(TestCase):
    def setUp(self):
        store = StoreSettings.load()
        store.shipping_fee = Decimal('0')
        store.save()
        self.user = User.objects.create_user('asha', 'asha@example.com', 'Str0ng-pass-123')
        self.product = Product.objects.create(title='Silk Saree', description='d', price=Decimal('1500'), stock_quantity=3)
        self.kurta = Product.objects.create(title='Kurta', description='d', price=Decimal('500'))
        ProductVariant.objects.create(product=self.kurta, size='M', stock=2)
        self.kurta.sync_stock_from_variants()
        self.client.force_login(self.user)
        self.create = mock.patch('apps.orders.razorpay.create_order', return_value={'id': 'order_RZP123'})
        self.create_mock = self.create.start()
        self.addCleanup(self.create.stop)

    def place(self):
        self.client.post(reverse('cart:cart_add', args=[self.product.id]), {'quantity': 1})
        self.client.post(reverse('cart:cart_add', args=[self.kurta.id]), {'quantity': 1, 'size': 'M'})
        return self.client.post(reverse('storefront:checkout'), CHECKOUT)

    def test_online_option_only_with_keys(self):
        self.client.post(reverse('cart:cart_add', args=[self.product.id]), {'quantity': 1})
        self.assertContains(self.client.get(reverse('storefront:checkout')), 'value="Online Payment"')
        with override_settings(RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET=''):
            self.assertNotContains(self.client.get(reverse('storefront:checkout')), 'value="Online Payment"')

    def test_checkout_creates_pending_order_and_reserves_stock(self):
        r = self.place()
        order = Order.objects.get()
        self.assertRedirects(r, reverse('storefront:order_pay', args=[order.order_number]), fetch_redirect_response=False)
        self.assertEqual(order.payment_status, Order.PAYMENT_PENDING)
        self.assertEqual(order.razorpay_order_id, 'order_RZP123')
        self.create_mock.assert_called_once()
        self.assertEqual(self.create_mock.call_args.args[0], Decimal('2000.00'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 2)
        self.assertEqual(len(mail.outbox), 0)  # no confirmation email before payment
        page = self.client.get(reverse('storefront:order_pay', args=[order.order_number]))
        self.assertContains(page, 'checkout.razorpay.com/v1/checkout.js')
        self.assertContains(page, 'amount: 200000,')
        self.assertContains(page, "order_id: 'order_RZP123'")
        self.assertContains(page, 'success@razorpay')  # test-mode hint

    def test_valid_signature_marks_paid_once(self):
        self.place()
        order = Order.objects.get()
        data = {'razorpay_order_id': 'order_RZP123', 'razorpay_payment_id': 'pay_ABC',
                'razorpay_signature': sign('order_RZP123|pay_ABC')}
        r = self.client.post(reverse('storefront:order_pay_verify', args=[order.order_number]), data)
        self.assertRedirects(r, reverse('storefront:order_detail', args=[order.order_number]))
        order.refresh_from_db()
        self.assertTrue(order.is_paid)
        self.assertEqual(order.razorpay_payment_id, 'pay_ABC')
        self.assertIsNotNone(order.paid_at)
        self.assertEqual(len(mail.outbox), 1)
        self.client.post(reverse('storefront:order_pay_verify', args=[order.order_number]), data)
        self.assertEqual(len(mail.outbox), 1)  # idempotent

    def test_tampered_signature_rejected(self):
        self.place()
        order = Order.objects.get()
        for bad in [
            {'razorpay_order_id': 'order_RZP123', 'razorpay_payment_id': 'pay_ABC', 'razorpay_signature': 'deadbeef'},
            {'razorpay_order_id': 'order_OTHER', 'razorpay_payment_id': 'pay_ABC', 'razorpay_signature': sign('order_OTHER|pay_ABC')},
            {'razorpay_order_id': 'order_RZP123', 'razorpay_payment_id': 'pay_ABC', 'razorpay_signature': sign('order_RZP123|pay_ABC', 'wrong')},
        ]:
            self.client.post(reverse('storefront:order_pay_verify', args=[order.order_number]), bad)
            order.refresh_from_db()
            self.assertFalse(order.is_paid)
        self.assertEqual(order.payment_status, Order.PAYMENT_FAILED)
        self.assertTrue(order.awaiting_online_payment)  # customer can still retry

    def test_other_customer_cannot_pay_or_view(self):
        self.place()
        order = Order.objects.get()
        stranger = User.objects.create_user('t', 't@example.com', 'Str0ng-pass-123')
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(reverse('storefront:order_pay', args=[order.order_number])).status_code, 404)
        r = self.client.post(reverse('storefront:order_pay_verify', args=[order.order_number]), {
            'razorpay_order_id': 'order_RZP123', 'razorpay_payment_id': 'pay_X', 'razorpay_signature': sign('order_RZP123|pay_X')})
        self.assertEqual(r.status_code, 404)

    def test_failed_attempt_recorded_and_retry_allowed(self):
        self.place()
        order = Order.objects.get()
        self.client.post(reverse('storefront:order_pay_failed', args=[order.order_number]), {'reason': 'Card declined'})
        order.refresh_from_db()
        self.assertEqual(order.payment_status, Order.PAYMENT_FAILED)
        self.assertEqual(order.payment_error, 'Card declined')
        self.assertEqual(self.client.get(reverse('storefront:order_pay', args=[order.order_number])).status_code, 200)
        self.assertEqual(self.create_mock.call_count, 1)  # same Razorpay order is reused for the retry

    def test_unpaid_order_expires_and_returns_stock(self):
        self.place()
        order = Order.objects.get()
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(minutes=31))
        self.assertEqual(expire_unpaid_orders(), 1)
        order.refresh_from_db(); self.product.refresh_from_db(); self.kurta.refresh_from_db()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.assertEqual(self.product.stock_quantity, 3)
        self.assertEqual(self.kurta.variants.get(size='M').stock, 2)
        self.assertEqual(expire_unpaid_orders(), 0)

    def test_cod_and_legacy_orders_never_expire(self):
        Order.objects.create(customer_name='x', customer_email='x@x.com', shipping_address='x', total_amount=10,
                             payment_method=Order.METHOD_ONLINE)  # legacy, never sent to Razorpay
        Order.objects.create(customer_name='x', customer_email='x@x.com', shipping_address='x', total_amount=10,
                             payment_method=Order.METHOD_COD)
        Order.objects.update(created_at=timezone.now() - timedelta(days=3))
        self.assertEqual(expire_unpaid_orders(), 0)

    def test_gateway_down_keeps_bag_and_stock(self):
        self.create_mock.side_effect = razorpay.RazorpayError('Authentication failed')
        r = self.place()
        self.assertRedirects(r, reverse('storefront:checkout'), fetch_redirect_response=False)
        order = Order.objects.get()
        self.assertEqual(order.status, Order.STATUS_CANCELLED)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 3)
        self.assertEqual(len(self.client.session['shopping_cart']), 2)

    def webhook(self, payload, secret=HOOK_SECRET):
        body = json.dumps(payload).encode()
        return self.client.post(reverse('storefront:razorpay_webhook'), body, content_type='application/json',
                                HTTP_X_RAZORPAY_SIGNATURE=sign(body, secret))

    def test_webhook_marks_paid_even_if_browser_closed(self):
        self.place()
        order = Order.objects.get()
        event = {'event': 'payment.captured', 'payload': {'payment': {'entity': {
            'id': 'pay_HOOK', 'order_id': 'order_RZP123', 'amount': 200000, 'status': 'captured'}}}}
        self.assertEqual(self.webhook(event, secret='wrong').status_code, 400)
        order.refresh_from_db()
        self.assertFalse(order.is_paid)
        self.assertEqual(self.webhook(event).status_code, 200)
        order.refresh_from_db()
        self.assertTrue(order.is_paid)
        self.assertEqual(order.razorpay_payment_id, 'pay_HOOK')

    def test_webhook_amount_mismatch_ignored(self):
        self.place()
        event = {'event': 'payment.captured', 'payload': {'payment': {'entity': {
            'id': 'pay_HOOK', 'order_id': 'order_RZP123', 'amount': 100, 'status': 'captured'}}}}
        self.webhook(event)
        self.assertFalse(Order.objects.get().is_paid)

    def test_signature_helpers(self):
        self.assertTrue(razorpay.verify_payment_signature('order_1', 'pay_1', sign('order_1|pay_1')))
        self.assertFalse(razorpay.verify_payment_signature('order_1', 'pay_1', ''))
        self.assertEqual(razorpay.to_paise(Decimal('1499.50')), 149950)


class EnvAndKeyCheckTests(TestCase):
    def test_env_parser_handles_notepad_mistakes(self):
        from config.envfile import parse_env
        text = ('﻿SECRET_KEY=abc\n'
                'RAZORPAY_KEY_ID=\n'                      # empty line from the template
                'RAZORPAY_KEY_SECRET=\n'
                '# RAZORPAY_KEY_ID=rzp_test_COMMENTED\n'
                'RAZORPAY_KEY_ID = "rzp_test_REAL123"\n'  # spaces + quotes
                'export RAZORPAY_KEY_SECRET=sec ret   # my secret\n'
                'RAZORPAY_KEY_SECRET=\n')                 # a later empty line must not wipe it
        env = parse_env(text)
        self.assertEqual(env['SECRET_KEY'], 'abc')
        self.assertEqual(env['RAZORPAY_KEY_ID'], 'rzp_test_REAL123')
        self.assertEqual(env['RAZORPAY_KEY_SECRET'], 'sec ret')

    def test_key_problems_are_explained(self):
        cases = [
            ('', '', 'No Razorpay keys'),
            ('rzp_test_x', '', 'SECRET is missing'),
            ('abc', 'secret', 'should start with rzp_test_'),
            ('rzp_test_x', 'rzp_test_y', 'swapped'),
        ]
        for key_id, secret, expected in cases:
            with override_settings(RAZORPAY_KEY_ID=key_id, RAZORPAY_KEY_SECRET=secret):
                self.assertIn(expected, razorpay.key_problem())
                self.assertFalse(razorpay.is_configured())
        with override_settings(RAZORPAY_KEY_ID='rzp_test_x', RAZORPAY_KEY_SECRET='s3cret'):
            self.assertEqual(razorpay.key_problem(), '')
            self.assertTrue(razorpay.is_configured())

    @override_settings(RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET='')
    def test_dashboard_test_connection_button(self):
        staff = User.objects.create_user('owner', 'o@example.com', 'Str0ng-pass-123', is_staff=True)
        self.client.force_login(staff)
        with mock.patch('apps.orders.razorpay.check_connection', return_value=(False, 'Authentication failed – wrong key')):
            r = self.client.post(reverse('admin_dashboard:store_settings'), {'action': 'test_razorpay'}, follow=True)
        self.assertContains(r, 'Authentication failed')
        self.assertContains(r, 'Online payments are <strong>off</strong>')

    def test_owner_sees_hint_at_checkout_when_keys_missing(self):
        staff = User.objects.create_user('owner', 'o@example.com', 'Str0ng-pass-123', is_staff=True)
        p = Product.objects.create(title='Mug', description='d', price=Decimal('100'), stock_quantity=5)
        self.client.force_login(staff)
        self.client.post(reverse('cart:cart_add', args=[p.id]), {'quantity': 1})
        with override_settings(RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET=''):
            self.assertContains(self.client.get(reverse('storefront:checkout')), 'Store owner note')


class EnvFileLocationTests(TestCase):
    def test_reads_env_txt_and_utf16_and_explains_wrong_file(self):
        import tempfile
        from pathlib import Path
        from config.envfile import diagnose, parse_env, read_text
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / '.env').write_bytes('RAZORPAY_KEY_ID=rzp_test_U16\r\nRAZORPAY_KEY_SECRET=s\r\n'.encode('utf-16'))
            self.assertEqual(parse_env(read_text(base / '.env'))['RAZORPAY_KEY_ID'], 'rzp_test_U16')
            (base / '.env').write_text('RAZORPAY_KEY_ID=\n')
            (base / '.env.example').write_text('RAZORPAY_KEY_ID=rzp_test_X\nRAZORPAY_KEY_SECRET=y\n')
            notes = ' '.join(diagnose(base))
            self.assertIn("Your keys are in '.env.example'", notes)
