from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from apps.orders.models import Coupon, Order
from apps.products.models import Category, Product, ProductVariant, SubCategory
from apps.storefront.models import HeroBanner, StoreSettings

MAX_IMAGE_MB = 5


def check_image_size(image):
    if image and hasattr(image, 'size') and image.size > MAX_IMAGE_MB * 1024 * 1024:
        raise ValidationError(f"Image is too large (max {MAX_IMAGE_MB} MB).")
    return image


class StyledFormMixin:
    """Adds Bootstrap classes so templates can just render {{ field }}."""

    def _style(self):
        for field in self.fields.values():
            w = field.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs.setdefault('class', 'form-check-input')
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                w.attrs.setdefault('class', 'form-select')
            elif isinstance(w, forms.ClearableFileInput):
                w.attrs.setdefault('class', 'form-control')
                w.attrs.setdefault('accept', 'image/*')
            else:
                w.attrs.setdefault('class', 'form-control')


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'multiple': True, 'accept': 'image/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [check_image_size(single(d, initial)) for d in data if d]
        return [check_image_size(single(data, initial))] if data else []


class ProductForm(StyledFormMixin, forms.ModelForm):
    gallery_images = MultipleImageField(required=False, label='Add more photos',
                                        help_text='You can select several photos at once.')

    class Meta:
        model = Product
        fields = ['title', 'sku', 'brand', 'category', 'subcategory', 'price', 'mrp', 'stock_quantity',
                  'color', 'color_hex', 'material', 'description', 'highlights', 'image', 'size_chart',
                  'is_active', 'is_featured']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
            'highlights': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Pure cotton\nHand block printed\nMachine washable'}),
            'price': forms.NumberInput(attrs={'step': '0.01', 'min': '0.01'}),
            'mrp': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
            'stock_quantity': forms.NumberInput(attrs={'min': '0'}),
            'color_hex': forms.TextInput(attrs={'placeholder': '#1e3a8a (optional)'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
        self.fields['subcategory'].queryset = SubCategory.objects.select_related('category')
        if self.instance.pk and self.instance.has_variants:
            self.fields['stock_quantity'].disabled = True
            self.fields['stock_quantity'].help_text = 'Calculated from the size stock below.'

    def clean_image(self):
        return check_image_size(self.cleaned_data.get('image'))

    def clean_color_hex(self):
        value = self.cleaned_data.get('color_hex', '').strip()
        import re
        if value and not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
            raise ValidationError('Use a hex colour like #1e3a8a, or leave it empty.')
        return value

    def clean_size_chart(self):
        return check_image_size(self.cleaned_data.get('size_chart'))

    def clean(self):
        data = super().clean()
        price, mrp = data.get('price'), data.get('mrp')
        if mrp is not None and price is not None and mrp < price:
            self.add_error('mrp', 'MRP cannot be lower than the selling price.')
        sub, cat = data.get('subcategory'), data.get('category')
        if sub and cat and sub.category_id != cat.id:
            self.add_error('subcategory', f"'{sub.name}' belongs to {sub.category.name}, not {cat.name}.")
        if sub and not cat:
            data['category'] = sub.category
        return data


class VariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = ['size', 'stock', 'sort_order']
        widgets = {
            'size': forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'e.g. M or 32'}),
            'stock': forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'min': '0'}),
            'sort_order': forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'min': '0'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['stock'].required = False
        self.fields['sort_order'].required = False

    def has_changed(self):
        # A blank "size" box means "no row here", whatever the other boxes contain.
        if not self.instance.pk and not (self.data.get(self.add_prefix('size')) or '').strip():
            return False
        return super().has_changed()

    def clean_stock(self):
        return self.cleaned_data.get('stock') or 0

    def clean_sort_order(self):
        return self.cleaned_data.get('sort_order') or 0


VariantFormSet = inlineformset_factory(Product, ProductVariant, form=VariantForm, extra=3, can_delete=True)


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'description', 'image']
        widgets = {'description': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_image(self):
        return check_image_size(self.cleaned_data.get('image'))


class SubCategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = SubCategory
        fields = ['category', 'name']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()


class CouponForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ['code', 'description', 'discount_type', 'value', 'min_order', 'max_discount',
                  'valid_until', 'usage_limit', 'is_active', 'show_at_checkout']
        widgets = {'valid_until': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
        self.fields['valid_until'].input_formats = ['%Y-%m-%dT%H:%M']

    def clean_code(self):
        code = self.cleaned_data['code'].strip().upper()
        if not code.isalnum():
            raise ValidationError('Use only letters and numbers, no spaces.')
        qs = Coupon.objects.filter(code=code).exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError('A coupon with this code already exists.')
        return code

    def clean(self):
        data = super().clean()
        if data.get('discount_type') == Coupon.TYPE_PERCENT and data.get('value') and data['value'] > 100:
            self.add_error('value', 'A percentage discount cannot be more than 100.')
        return data


class StoreSettingsForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = StoreSettings
        exclude = ['updated_at']
        widgets = {
            'accent_color': forms.TextInput(attrs={'type': 'color'}),
            'dark_color': forms.TextInput(attrs={'type': 'color'}),
            'about_text': forms.Textarea(attrs={'rows': 4}),
            'address': forms.Textarea(attrs={'rows': 2}),
            'shipping_policy': forms.Textarea(attrs={'rows': 6}),
            'returns_policy': forms.Textarea(attrs={'rows': 6}),
            'privacy_policy': forms.Textarea(attrs={'rows': 6}),
            'terms': forms.Textarea(attrs={'rows': 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()
        for name in ('accent_color', 'dark_color'):
            self.fields[name].widget.attrs['class'] = 'form-control form-control-color'

    def clean_logo(self):
        return check_image_size(self.cleaned_data.get('logo'))

    def clean_about_image(self):
        return check_image_size(self.cleaned_data.get('about_image'))

    def clean_gstin(self):
        gstin = self.cleaned_data.get('gstin', '').strip().upper()
        if gstin and len(gstin) != 15:
            raise ValidationError('GSTIN must be 15 characters.')
        return gstin


class HeroBannerForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = HeroBanner
        fields = ['title', 'highlight', 'subtitle', 'image', 'button_text', 'button_link', 'sort_order', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style()

    def clean_image(self):
        return check_image_size(self.cleaned_data.get('image'))

    def clean_button_link(self):
        link = self.cleaned_data.get('button_link', '').strip()
        if link.lower().startswith(('javascript:', 'data:')):
            raise ValidationError('Enter a normal page link.')
        return link


class OrderUpdateForm(forms.Form):
    status = forms.ChoiceField(choices=Order.STATUS_CHOICES)
    payment_status = forms.ChoiceField(choices=Order.PAYMENT_STATUS_CHOICES, required=False)
