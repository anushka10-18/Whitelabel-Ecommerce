import re
from decimal import Decimal

from django.core.validators import RegexValidator
from django.db import models

from apps.products.models import resolve_image_url

HEX_COLOR = RegexValidator(r'^#[0-9a-fA-F]{6}$', 'Use a 6-digit hex colour like #d97706.')

DEFAULT_SHIPPING_POLICY = """We ship to addresses across India.

• Orders are usually packed within 1–2 working days.
• Delivery normally takes 3–7 working days depending on your location.
• You will receive your order details by email after placing the order.

(Store owner: please edit this text in Dashboard → Store Settings.)"""

DEFAULT_RETURNS_POLICY = """We want you to be happy with your purchase.

• Returns or exchanges can be requested within 7 days of delivery.
• Items must be unused, with original tags and packaging.
• Refunds for prepaid orders are sent to the original payment method within 5–7 working days after we receive the item.
• Cancelled prepaid orders are refunded in full.

(Store owner: please edit this text in Dashboard → Store Settings.)"""

DEFAULT_PRIVACY_POLICY = """We collect only the details needed to process your order: name, email, phone number and delivery address.

• We use them to deliver your order and to contact you about it.
• We do not sell your personal data.
• Online payments are handled by our payment partner; we never see or store your card details.

(Store owner: please edit this text in Dashboard → Store Settings.)"""

DEFAULT_TERMS = """By placing an order on this website you agree to the following:

• Prices are in Indian Rupees (₹) and include applicable taxes unless stated otherwise.
• Product colours may vary slightly from the photos.
• We may cancel an order if an item is out of stock or the details provided are incorrect; any amount paid will be refunded.

(Store owner: please edit this text in Dashboard → Store Settings.)"""


def _mix(hex_color, other, ratio):
    hex_color = hex_color.lstrip('#')
    other = other.lstrip('#')
    a = [int(hex_color[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(other[i:i + 2], 16) for i in (0, 2, 4)]
    return '#' + ''.join(f"{round(x * (1 - ratio) + y * ratio):02x}" for x, y in zip(a, b))


class StoreSettings(models.Model):
    """Everything that makes this copy of the platform belong to one vendor."""

    store_name = models.CharField(max_length=80, default='My Store')
    tagline = models.CharField(max_length=160, blank=True, default='')
    logo = models.ImageField(upload_to='store/', blank=True, null=True,
                             help_text='Square or wide logo. If empty, the first letter of the store name is used.')
    accent_color = models.CharField('Brand colour', max_length=7, default='#d97706', validators=[HEX_COLOR])
    dark_color = models.CharField('Dark colour', max_length=7, default='#0f172a', validators=[HEX_COLOR])
    announcement = models.CharField('Top bar announcement', max_length=255, blank=True, default='',
                                    help_text='Separate several messages with | (for example: Free delivery over ₹999 | New arrivals every Friday)')

    about_title = models.CharField(max_length=120, blank=True, default='About us')
    about_text = models.TextField(blank=True, default='')
    about_image = models.ImageField(upload_to='store/', blank=True, null=True)

    contact_email = models.EmailField(blank=True, default='')
    contact_phone = models.CharField(max_length=20, blank=True, default='')
    whatsapp_number = models.CharField(max_length=20, blank=True, default='',
                                       help_text='With country code, e.g. 919876543210. Leave empty to hide the WhatsApp button.')
    address = models.TextField('Business address', blank=True, default='')
    gstin = models.CharField('GSTIN', max_length=15, blank=True, default='')
    instagram_url = models.URLField(blank=True, default='')
    facebook_url = models.URLField(blank=True, default='')
    youtube_url = models.URLField(blank=True, default='')

    shipping_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'),
                                       help_text='Delivery charge per order. 0 = always free.')
    free_shipping_threshold = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                                  help_text='Orders at or above this amount ship free. Leave blank if not used.')
    gift_wrap_enabled = models.BooleanField(default=True)
    gift_wrap_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('49.00'))
    cod_enabled = models.BooleanField('Allow Cash on Delivery', default=True)
    return_days = models.PositiveSmallIntegerField('Return window (days)', default=7)
    delivery_estimate = models.CharField(max_length=80, default='3–7 working days')

    shipping_policy = models.TextField(blank=True, default=DEFAULT_SHIPPING_POLICY)
    returns_policy = models.TextField('Returns & refund policy', blank=True, default=DEFAULT_RETURNS_POLICY)
    privacy_policy = models.TextField(blank=True, default=DEFAULT_PRIVACY_POLICY)
    terms = models.TextField('Terms & conditions', blank=True, default=DEFAULT_TERMS)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Store settings'
        verbose_name_plural = 'Store settings'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        return  # singleton – never delete

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    # ---- helpers used by templates ----------------------------------------
    @property
    def initial(self):
        return (self.store_name.strip()[:1] or 'S').upper()

    @property
    def logo_url(self):
        return resolve_image_url(self.logo, '')

    @property
    def about_image_url(self):
        return resolve_image_url(self.about_image, '')

    @property
    def announcement_items(self):
        return [part.strip() for part in self.announcement.split('|') if part.strip()]

    @property
    def whatsapp_digits(self):
        return re.sub(r'\D', '', self.whatsapp_number or '')

    @property
    def accent_dark(self):
        return _mix(self.accent_color, '#000000', 0.18)

    @property
    def accent_light(self):
        return _mix(self.accent_color, '#ffffff', 0.35)

    @property
    def accent_soft(self):
        return _mix(self.accent_color, '#ffffff', 0.88)

    @property
    def accent_softer(self):
        return _mix(self.accent_color, '#ffffff', 0.95)

    def shipping_for(self, subtotal):
        if self.free_shipping_threshold is not None and subtotal >= self.free_shipping_threshold:
            return Decimal('0.00')
        return self.shipping_fee

    def __str__(self):
        return self.store_name


class HeroBanner(models.Model):
    title = models.CharField(max_length=120)
    highlight = models.CharField('Second line (highlighted)', max_length=120, blank=True, default='')
    subtitle = models.CharField(max_length=255, blank=True, default='')
    image = models.ImageField(upload_to='banners/', blank=True, null=True,
                              help_text='Wide photo, at least 1600px across.')
    button_text = models.CharField(max_length=40, blank=True, default='Shop now')
    button_link = models.CharField(max_length=255, blank=True, default='#shop',
                                   help_text='Page link, e.g. /?category=sarees#products-section')
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['sort_order', 'id']

    @property
    def image_url(self):
        return resolve_image_url(self.image, '')

    def __str__(self):
        return self.title


class NewsletterSubscriber(models.Model):
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.email
