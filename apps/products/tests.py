from decimal import Decimal

from django.test import TestCase

from apps.products.models import Product, ProductVariant


class ProductModelTests(TestCase):
    def test_slug_is_unique(self):
        a = Product.objects.create(title='Silk Saree', description='d', price=Decimal('10'))
        b = Product.objects.create(title='Silk Saree', description='d', price=Decimal('10'))
        self.assertEqual(a.slug, 'silk-saree')
        self.assertEqual(b.slug, 'silk-saree-1')

    def test_variant_stock_sync(self):
        p = Product.objects.create(title='Kurta', description='d', price=Decimal('10'), stock_quantity=99)
        ProductVariant.objects.create(product=p, size='S', stock=2)
        ProductVariant.objects.create(product=p, size='M', stock=3)
        p.sync_stock_from_variants()
        self.assertEqual(p.stock_quantity, 5)
        self.assertEqual(p.stock_for_size('M'), 3)
        self.assertEqual(p.stock_for_size('XL'), 0)
