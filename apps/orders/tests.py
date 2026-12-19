from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.orders.models import Coupon


class CouponTests(TestCase):
    def test_rules(self):
        c = Coupon.objects.create(code='x10', discount_type=Coupon.TYPE_PERCENT, value=Decimal('10'),
                                  max_discount=Decimal('50'), min_order=Decimal('100'))
        self.assertEqual(c.code, 'X10')
        self.assertEqual(c.evaluate(Decimal('99'))[0], 0)
        self.assertEqual(c.evaluate(Decimal('200'))[0], Decimal('20.00'))
        self.assertEqual(c.evaluate(Decimal('2000'))[0], Decimal('50'))
        c.valid_until = timezone.now() - timezone.timedelta(minutes=1)
        self.assertIsNotNone(c.evaluate(Decimal('200'))[1])

    def test_flat_never_exceeds_subtotal(self):
        c = Coupon.objects.create(code='F500', discount_type=Coupon.TYPE_FLAT, value=Decimal('500'))
        self.assertEqual(c.evaluate(Decimal('300'))[0], Decimal('300.00'))
