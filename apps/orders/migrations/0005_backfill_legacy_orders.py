from django.db import migrations


def forwards(apps, schema_editor):
    """Old orders were all saved as "Paid" even though no payment was ever taken.

    Delivered orders are treated as paid (money collected on delivery); every other
    order goes back to "Pending" so the owner can confirm it. Product names are copied
    onto order lines so they survive if a product is later deleted.
    """
    Order = apps.get_model('orders', 'Order')
    OrderItem = apps.get_model('orders', 'OrderItem')
    for order in Order.objects.all():
        method = (order.payment_method or '').lower()
        order.payment_method = 'Cash on Delivery' if 'cash' in method or 'cod' in method else 'Online Payment'
        order.payment_status = 'Paid' if order.status == 'Delivered' else 'Pending'
        if order.status == 'Cancelled':
            order.stock_released = True
        order.save(update_fields=['payment_method', 'payment_status', 'stock_released'])
    for item in OrderItem.objects.select_related('product').filter(product_title=''):
        if item.product_id:
            item.product_title = item.product.title
            item.save(update_fields=['product_title'])


class Migration(migrations.Migration):
    dependencies = [
        ('orders', '0004_coupons_payment_status_and_more'),
        ('products', '0004_real_product_fields_and_variants'),
    ]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
