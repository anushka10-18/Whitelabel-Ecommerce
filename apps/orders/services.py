"""Order placement logic, kept out of the views so the Razorpay step can reuse it."""
import logging
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string

from apps.products.models import Product, ProductVariant
from .models import Coupon, Order, OrderItem

logger = logging.getLogger(__name__)


class OrderError(Exception):
    """Raised when an order cannot be placed (stock changed, coupon invalid, ...)."""


def find_coupon(code):
    code = (code or '').strip().upper()
    if not code:
        return None
    return Coupon.objects.filter(code=code).first()


def calculate_totals(subtotal, coupon, store, gift_wrap=False):
    """Single source of truth for the money maths shown at checkout and saved on the order."""
    discount, coupon_error = Decimal('0.00'), None
    if coupon:
        discount, coupon_error = coupon.evaluate(subtotal)
    after_discount = subtotal - discount
    shipping = store.shipping_for(after_discount) if subtotal > 0 else Decimal('0.00')
    gift = store.gift_wrap_fee if (gift_wrap and store.gift_wrap_enabled) else Decimal('0.00')
    total = max(Decimal('0.00'), after_discount + shipping + gift)
    return {
        'subtotal': subtotal,
        'discount': discount,
        'coupon_error': coupon_error,
        'shipping': shipping,
        'gift_wrap': gift,
        'total': total,
    }


@transaction.atomic
def place_order(*, user, cart, data, store, coupon_code='', payment_method=Order.METHOD_COD):
    """Create the order, lock and decrement stock, and count the coupon use – all or nothing."""
    lines = list(cart)
    if not lines:
        raise OrderError("Your bag is empty.")

    product_ids = {line['product'].id for line in lines}
    products = {p.id: p for p in Product.objects.select_for_update().filter(id__in=product_ids, is_active=True)}
    variants = {(v.product_id, v.size): v for v in
                ProductVariant.objects.select_for_update().filter(product_id__in=product_ids)}

    subtotal = Decimal('0.00')
    checked = []
    for line in lines:
        product = products.get(line['product'].id)
        if product is None:
            raise OrderError(f"'{line['product'].title}' is no longer available. Please remove it from your bag.")
        size, qty = line['size'], line['quantity']
        if qty < 1:
            continue
        variant = variants.get((product.id, size)) if size else None
        has_variants = any(pid == product.id for pid, _ in variants)
        if has_variants and variant is None:
            raise OrderError(f"Please choose a valid size for '{product.title}'.")
        available = variant.stock if variant else product.stock_quantity
        if available < qty:
            size_txt = f" (size {size})" if size else ''
            raise OrderError(f"Only {available} left of '{product.title}'{size_txt}. Please update your bag.")
        subtotal += product.price * qty
        checked.append((product, variant, size, qty))

    coupon = None
    if coupon_code:
        coupon = Coupon.objects.select_for_update().filter(code=coupon_code.strip().upper()).first()
        if coupon is None:
            raise OrderError(f"Coupon '{coupon_code}' does not exist.")
    totals = calculate_totals(subtotal, coupon, store, gift_wrap=data.get('gift_wrap'))
    if coupon and totals['coupon_error']:
        raise OrderError(totals['coupon_error'])

    order = Order.objects.create(
        user=user,
        customer_name=data['customer_name'],
        customer_email=data['customer_email'],
        customer_phone=data['customer_phone'],
        shipping_address=data['shipping_address'],
        city=data['city'],
        state=data.get('state', ''),
        postal_code=data['postal_code'],
        address_type=data.get('address_type', 'Home'),
        subtotal_amount=totals['subtotal'],
        discount_amount=totals['discount'],
        shipping_amount=totals['shipping'],
        gift_wrap_amount=totals['gift_wrap'],
        total_amount=totals['total'],
        coupon_code=coupon.code if coupon and totals['discount'] > 0 else '',
        is_gift=data.get('is_gift', False),
        gift_recipient_name=data.get('gift_recipient_name', ''),
        gift_recipient_phone=data.get('gift_recipient_phone', ''),
        gift_message=data.get('gift_message', ''),
        gift_wrap=bool(data.get('gift_wrap')) and store.gift_wrap_enabled,
        hide_invoice_price=data.get('hide_invoice_price', False),
        payment_method=payment_method,
        payment_status=Order.PAYMENT_PENDING,
        status=Order.STATUS_PENDING,
    )
    for product, variant, size, qty in checked:
        OrderItem.objects.create(order=order, product=product, product_title=product.title,
                                 quantity=qty, price_at_purchase=product.price, size=size)
        if variant:
            ProductVariant.objects.filter(pk=variant.pk).update(stock=F('stock') - qty)
        else:
            Product.objects.filter(pk=product.pk).update(stock_quantity=F('stock_quantity') - qty)
    for product in {p for p, v, _, _ in checked if v}:
        product.sync_stock_from_variants()
    if coupon and order.coupon_code:
        Coupon.objects.filter(pk=coupon.pk).update(times_used=F('times_used') + 1)
    return order


def send_order_emails(order, store):
    """Confirmation to the customer and an alert to the store owner. Never breaks checkout."""
    context = {'order': order, 'store': store, 'items': order.items.all()}
    subject = f"{store.store_name}: order {order.order_number} received"
    body = render_to_string('emails/order_confirmation.txt', context)
    from_email = settings.DEFAULT_FROM_EMAIL
    try:
        send_mail(subject, body, from_email, [order.customer_email], fail_silently=False)
        if store.contact_email:
            send_mail(f"New order {order.order_number} – ₹{order.total_amount}", body, from_email,
                      [store.contact_email], fail_silently=False)
    except Exception:  # email problems must not lose the order
        logger.exception("Could not send order email for %s", order.order_number)


# --------------------------------------------------------------------------
# Online payments (Razorpay)
# --------------------------------------------------------------------------
from datetime import timedelta  # noqa: E402

from django.utils import timezone  # noqa: E402

from . import razorpay  # noqa: E402

# How long an unpaid online order keeps its stock reserved before it is cancelled.
PAYMENT_WINDOW = timedelta(minutes=30)
MIN_ONLINE_AMOUNT = Decimal('1.00')  # Razorpay's minimum is ₹1


def start_online_payment(order, store):
    """Create (or reuse) the Razorpay order for this shop order. Raises razorpay.RazorpayError."""
    if order.razorpay_order_id:
        return order.razorpay_order_id
    rp = razorpay.create_order(order.total_amount, receipt=order.order_number,
                               notes={'order_number': order.order_number, 'store': store.store_name[:60]})
    order.razorpay_order_id = rp['id']
    order.save(update_fields=['razorpay_order_id', 'updated_at'])
    return order.razorpay_order_id


def mark_order_paid(order, payment_id, store=None, send_email=True):
    """Idempotent: safe to call from both the browser callback and the webhook."""
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.payment_status == Order.PAYMENT_PAID:
            return order, False
        order.payment_status = Order.PAYMENT_PAID
        order.paid_at = timezone.now()
        order.razorpay_payment_id = payment_id or order.razorpay_payment_id
        order.payment_error = ''
        if order.status == Order.STATUS_CANCELLED:
            # Money arrived after the order had already timed out – the owner must refund or re-open.
            order.payment_error = 'Payment received after the order was cancelled – please refund or contact the customer.'
        order.save(update_fields=['payment_status', 'paid_at', 'razorpay_payment_id', 'payment_error', 'updated_at'])
    if send_email and store is not None:
        send_order_emails(order, store)
    return order, True


def mark_payment_failed(order, reason='', payment_id=''):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.payment_status == Order.PAYMENT_PAID:
            return order
        order.payment_status = Order.PAYMENT_FAILED
        order.payment_error = (reason or 'Payment was not completed.')[:255]
        if payment_id:
            order.razorpay_payment_id = payment_id
        order.save(update_fields=['payment_status', 'payment_error', 'razorpay_payment_id', 'updated_at'])
    return order


def expire_unpaid_orders(now=None):
    """Cancel online orders that were never paid within PAYMENT_WINDOW and give their stock back."""
    cutoff = (now or timezone.now()) - PAYMENT_WINDOW
    stale = Order.objects.filter(payment_method=Order.METHOD_ONLINE, status=Order.STATUS_PENDING,
                                 payment_status__in=[Order.PAYMENT_PENDING, Order.PAYMENT_FAILED],
                                 created_at__lt=cutoff).exclude(razorpay_order_id='')
    count = 0
    for order in stale:
        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if locked.status != Order.STATUS_PENDING or locked.payment_status == Order.PAYMENT_PAID:
                continue
            locked.status = Order.STATUS_CANCELLED
            locked.payment_status = Order.PAYMENT_FAILED
            locked.payment_error = locked.payment_error or 'Not paid within 30 minutes – cancelled automatically.'
            locked.save(update_fields=['status', 'payment_status', 'payment_error', 'updated_at'])
            locked.release_stock()
            count += 1
    return count
