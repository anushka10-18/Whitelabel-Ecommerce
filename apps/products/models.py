from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Q
from django.utils.text import slugify

DEFAULT_CATEGORY_IMAGE = "https://images.unsplash.com/photo-1441986300917-64674bd600d8?w=800&auto=format&fit=crop&q=80"
DEFAULT_PRODUCT_IMAGE = "https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=800&auto=format&fit=crop&q=80"


def resolve_image_url(field, fallback=''):
    """ImageFields here may hold an uploaded file or (for demo data) a plain https URL."""
    if field:
        value = str(field)
        if value.startswith(('http://', 'https://')):
            return value
        try:
            return field.url
        except ValueError:
            pass
    return fallback


def unique_slug(model, value, instance_pk=None, max_length=50):
    base = slugify(value)[:max_length - 6] or 'item'
    slug, counter = base, 1
    while model.objects.filter(slug=slug).exclude(pk=instance_pk).exists():
        slug = f"{base}-{counter}"
        counter += 1
    return slug


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Category, self.name, self.pk)
        super().save(*args, **kwargs)

    @property
    def image_url(self):
        return resolve_image_url(self.image, DEFAULT_CATEGORY_IMAGE)

    def __str__(self):
        return self.name


class SubCategory(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='subcategories')
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True, blank=True)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Subcategories'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(SubCategory, self.name, self.pk)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.category.name} -> {self.name}"


class ProductQuerySet(models.QuerySet):
    def with_ratings(self):
        """Annotate real (approved) review statistics so cards don't run one query per product."""
        approved = Q(reviews__is_approved=True)
        return self.annotate(
            avg_rating=Avg('reviews__rating', filter=approved),
            approved_review_count=Count('reviews', filter=approved, distinct=True),
        )

    def storefront(self):
        return (self.filter(is_active=True)
                .select_related('category', 'subcategory')
                .prefetch_related('images', 'variants')
                .with_ratings())


class Product(models.Model):
    title = models.CharField(max_length=255)
    slug = models.SlugField(unique=True, blank=True, max_length=255)
    sku = models.CharField('SKU / item code', max_length=64, blank=True, default='')
    description = models.TextField()
    highlights = models.TextField(blank=True, default='', help_text='One key feature per line (optional).')

    price = models.DecimalField('Selling price', max_digits=10, decimal_places=2,
                                validators=[MinValueValidator(Decimal('0.01'))])
    mrp = models.DecimalField('MRP (optional)', max_digits=10, decimal_places=2, null=True, blank=True,
                              help_text='Printed maximum retail price. Leave blank if you do not offer a discount.')
    stock_quantity = models.PositiveIntegerField(
        default=0, help_text='For products with sizes, this is calculated automatically from size stock.')

    brand = models.CharField(max_length=100, blank=True, default='')
    color = models.CharField('Colour', max_length=60, blank=True, default='')
    color_hex = models.CharField('Colour swatch', max_length=7, blank=True, default='',
                                 help_text='Optional hex code like #1e3a8a for the colour filter swatch.')
    material = models.CharField(max_length=120, blank=True, default='')

    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    subcategory = models.ForeignKey(SubCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    image = models.ImageField(upload_to='products/', blank=True, null=True)
    size_chart = models.ImageField(upload_to='products/size-charts/', blank=True, null=True,
                                   help_text='Optional size chart image shown to customers.')

    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False, help_text='Show in the "Featured" section on the home page.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Product, self.title, self.pk, max_length=255)
        super().save(*args, **kwargs)

    # ---- stock & variants -------------------------------------------------
    @property
    def has_variants(self):
        return any(True for _ in self.variants.all())

    @property
    def size_variants(self):
        return list(self.variants.all())

    def stock_for_size(self, size):
        if not self.has_variants:
            return self.stock_quantity
        for v in self.variants.all():
            if v.size == size:
                return v.stock
        return 0

    def sync_stock_from_variants(self):
        if self.variants.exists():
            total = self.variants.aggregate(t=models.Sum('stock'))['t'] or 0
            Product.objects.filter(pk=self.pk).update(stock_quantity=total)
            self.stock_quantity = total

    @property
    def in_stock(self):
        return self.stock_quantity > 0

    @property
    def is_low_stock(self):
        return 0 < self.stock_quantity <= 5

    # ---- pricing (only from vendor-entered MRP) ---------------------------
    @property
    def is_on_sale(self):
        return bool(self.mrp and self.mrp > self.price)

    @property
    def discount_percent(self):
        if not self.is_on_sale:
            return 0
        return int(((self.mrp - self.price) / self.mrp * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

    @property
    def savings(self):
        if not self.is_on_sale:
            return Decimal('0.00')
        return (self.mrp - self.price).quantize(Decimal('0.01'))

    # ---- ratings (only from approved customer reviews) ---------------------
    @property
    def rating(self):
        value = getattr(self, 'avg_rating', None)
        if value is None and not hasattr(self, 'avg_rating'):
            value = self.reviews.filter(is_approved=True).aggregate(a=Avg('rating'))['a']
        return round(value, 1) if value else None

    @property
    def review_count(self):
        count = getattr(self, 'approved_review_count', None)
        if count is None:
            count = self.reviews.filter(is_approved=True).count()
        return count

    @property
    def highlight_list(self):
        return [line.strip(' •-\t') for line in self.highlights.splitlines() if line.strip(' •-\t')]

    @property
    def image_url(self):
        return resolve_image_url(self.image, DEFAULT_PRODUCT_IMAGE)

    @property
    def size_chart_url(self):
        return resolve_image_url(self.size_chart, '')

    def __str__(self):
        return self.title


class ProductVariant(models.Model):
    """A size option with its own stock, e.g. M = 4 pieces."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='variants')
    size = models.CharField(max_length=30)
    stock = models.PositiveIntegerField(default=0)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'id']
        constraints = [models.UniqueConstraint(fields=['product', 'size'], name='unique_size_per_product')]

    def __str__(self):
        return f"{self.product.title} – {self.size}"


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='products/gallery/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    @property
    def image_url(self):
        return resolve_image_url(self.image, DEFAULT_PRODUCT_IMAGE)

    def __str__(self):
        return f"Image for {self.product.title}"


class ProductReview(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='product_reviews')
    customer_name = models.CharField(max_length=255)
    customer_email = models.EmailField(blank=True, default='')
    rating = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=255, blank=True, default='')
    comment = models.TextField()
    is_verified_purchase = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=False, help_text='Only approved reviews are shown on the store.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def is_positive(self):
        return self.rating >= 4

    @property
    def is_critical(self):
        return self.rating <= 2

    def __str__(self):
        return f"{self.rating}★ by {self.customer_name} on {self.product.title}"
