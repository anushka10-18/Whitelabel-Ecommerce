import uuid
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.products.models import Product


class Coupon(models.Model):
    TYPE_PERCENT = 'percent'
    TYPE_FLAT = 'flat'
    TYPE_CHOICES = [(TYPE_PERCENT, 'Percentage off (%)'), (TYPE_FLAT, 'Flat amount off (₹)')]

    code = models.CharField(max_length=30, unique=True, help_text='Customers type this at checkout, e.g. DIWALI10')
    description = models.CharField(max_length=200, blank=True, default='')
    discount_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=TYPE_PERCENT)
    value = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    min_order = models.DecimalField('Minimum order value', max_digits=10, decimal_places=2, default=Decimal('0'))
    max_discount = models.DecimalField('Maximum discount (₹)', max_digits=10, decimal_places=2, null=True, blank=True,
                                       help_text='Optional cap for percentage coupons.')
    valid_until = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True, help_text='Leave blank for unlimited uses.')
    times_used = models.PositiveIntegerField(default=0, editable=False)
    is_active = models.BooleanField(default=True)
    show_at_checkout = models.BooleanField(default=True, help_text='List this coupon as a suggestion on the checkout page.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        super().save(*args, **kwargs)

    @property
    def badge(self):
        if self.discount_type == self.TYPE_PERCENT:
            return f"{self.value.normalize():f}% OFF"
        return f"₹{self.value.normalize():f} OFF"

    def evaluate(self, subtotal):
        """Return (discount, error_message). Discount is 0 when the coupon cannot be used."""
        zero = Decimal('0.00')
        if not self.is_active:
            return zero, f"Coupon {self.code} is not active."
        if self.valid_until and self.valid_until < timezone.now():
            return zero, f"Coupon {self.code} has expired."
        if self.usage_limit is not None and self.times_used >= self.usage_limit:
            return zero, f"Coupon {self.code} has reached its usage limit."
        if subtotal < self.min_order:
            return zero, f"Minimum order value for {self.code} is ₹{self.min_order}."
        if self.discount_type == self.TYPE_PERCENT:
            discount = (subtotal * self.value / Decimal('100')).quantize(Decimal('0.01'))
            if self.max_discount:
                discount = min(discount, self.max_discount)
        else:
            discount = self.value
        return min(discount, subtotal).quantize(Decimal('0.01')), None

    def __str__(self):
        return self.code


class Order(models.Model):
    STATUS_PENDING = 'Pending'
    STATUS_PROCESSING = 'Processing'
    STATUS_SHIPPED = 'Shipped'
    STATUS_DELIVERED = 'Delivered'
    STATUS_CANCELLED = 'Cancelled'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_PROCESSING, 'Processing'),
        (STATUS_SHIPPED, 'Shipped'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    PAYMENT_PENDING = 'Pending'
    PAYMENT_PAID = 'Paid'
    PAYMENT_FAILED = 'Failed'
    PAYMENT_REFUNDED = 'Refunded'
    PAYMENT_STATUS_CHOICES = [
        (PAYMENT_PENDING, 'Pending'),
        (PAYMENT_PAID, 'Paid'),
        (PAYMENT_FAILED, 'Failed'),
        (PAYMENT_REFUNDED, 'Refunded'),
    ]

    METHOD_COD = 'Cash on Delivery'
    METHOD_ONLINE = 'Online Payment'

    order_number = models.CharField(max_length=32, unique=True, editable=False)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    customer_name = models.CharField(max_length=255)
    customer_email = models.EmailField()
    customer_phone = models.CharField(max_length=20, blank=True, null=True)
    shipping_address = models.TextField()
    city = models.CharField(max_length=100, blank=True, default='')
    state = models.CharField(max_length=100, blank=True, default='')
    postal_code = models.CharField(max_length=20, blank=True, default='')
    address_type = models.CharField(max_length=50, blank=True, default='Home')

    subtotal_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    shipping_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    coupon_code = models.CharField(max_length=50, blank=True, default='')

    # Gift options
    is_gift = models.BooleanField(default=False)
    gift_recipient_name = models.CharField(max_length=255, blank=True, default='')
    gift_recipient_phone = models.CharField(max_length=20, blank=True, default='')
    gift_message = models.TextField(blank=True, default='')
    gift_wrap = models.BooleanField(default=False)
    gift_wrap_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    hide_invoice_price = models.BooleanField(default=False)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    payment_method = models.CharField(max_length=50, default=METHOD_COD)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default=PAYMENT_PENDING)
    paid_at = models.DateTimeField(null=True, blank=True)
    razorpay_order_id = models.CharField(max_length=64, blank=True, default='', db_index=True)
    razorpay_payment_id = models.CharField(max_length=64, blank=True, default='')
    payment_error = models.CharField(max_length=255, blank=True, default='')
    stock_released = models.BooleanField(default=False, editable=False,
                                         help_text='True once stock was returned after cancellation.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.order_number:
            self.order_number = f"ORD-{uuid.uuid4().hex[:10].upper()}"
        super().save(*args, **kwargs)

    @property
    def is_cod(self):
        return self.payment_method == self.METHOD_COD

    @property
    def is_paid(self):
        return self.payment_status == self.PAYMENT_PAID

    @property
    def is_online(self):
        return self.payment_method == self.METHOD_ONLINE

    @property
    def awaiting_online_payment(self):
        """Online order the customer still has to pay for (and may retry)."""
        return (self.is_online and bool(self.razorpay_order_id) and self.status == self.STATUS_PENDING
                and self.payment_status in (self.PAYMENT_PENDING, self.PAYMENT_FAILED))

    def release_stock(self):
        """Return reserved stock to inventory (used when an order is cancelled). Safe to call twice."""
        from apps.products.models import ProductVariant
        if self.stock_released:
            return False
        for item in self.items.select_related('product'):
            if not item.product_id:
                continue
            if item.size and ProductVariant.objects.filter(product_id=item.product_id, size=item.size).exists():
                ProductVariant.objects.filter(product_id=item.product_id, size=item.size).update(
                    stock=models.F('stock') + item.quantity)
                item.product.sync_stock_from_variants()
            else:
                Product.objects.filter(pk=item.product_id).update(
                    stock_quantity=models.F('stock_quantity') + item.quantity)
        self.stock_released = True
        self.save(update_fields=['stock_released', 'updated_at'])
        return True

    def __str__(self):
        return f"Order #{self.order_number} - {self.customer_name}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, related_name='order_items')
    product_title = models.CharField(max_length=255, blank=True, default='',
                                     help_text='Name at time of purchase (kept even if the product is deleted).')
    quantity = models.PositiveIntegerField(default=1)
    price_at_purchase = models.DecimalField(max_digits=10, decimal_places=2)
    size = models.CharField(max_length=50, blank=True, default='')

    @property
    def subtotal(self):
        return self.quantity * self.price_at_purchase

    @property
    def display_title(self):
        if self.product_title:
            return self.product_title
        return self.product.title if self.product else 'Deleted product'

    def __str__(self):
        size_str = f" ({self.size})" if self.size else ""
        return f"{self.quantity}x {self.display_title}{size_str} in {self.order.order_number}"
