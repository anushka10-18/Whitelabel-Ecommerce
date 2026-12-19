from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.validators import RegexValidator

class CustomerRegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'First and last name',
            'autofocus': True,
            'id': 'reg_full_name'
        })
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'name@domain.com',
            'id': 'reg_email'
        })
    )
    username = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'Choose username (optional, defaults to email)',
            'id': 'reg_username'
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'At least 8 characters',
            'id': 'reg_password'
        })
    )
    confirm_password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'Re-enter password',
            'id': 'reg_confirm_password'
        })
    )

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists. Please sign in.")
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password:
            try:
                validate_password(password)
            except ValidationError as exc:
                self.add_error('password', exc)

        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', "Passwords do not match.")

        return cleaned_data

    def save(self):
        full_name = self.cleaned_data['full_name'].strip()
        email = self.cleaned_data['email'].strip().lower()
        username = self.cleaned_data.get('username', '').strip()
        
        if not username:
            base_username = email.split('@')[0]
            username = base_username
            counter = 1
            while User.objects.filter(username=username).exists():
                username = f"{base_username}{counter}"
                counter += 1
        elif User.objects.filter(username=username).exists():
            base_username = username
            counter = 1
            while User.objects.filter(username=username).exists():
                username = f"{base_username}{counter}"
                counter += 1

        first_name = full_name
        last_name = ''
        if ' ' in full_name:
            parts = full_name.split(' ', 1)
            first_name = parts[0]
            last_name = parts[1]

        user = User.objects.create_user(
            username=username,
            email=email,
            password=self.cleaned_data['password'],
            first_name=first_name,
            last_name=last_name
        )
        return user


class CustomerLoginForm(forms.Form):
    username_or_email = forms.CharField(
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'Email or Username',
            'autofocus': True,
            'id': 'login_ident'
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control luxury-input',
            'placeholder': 'Enter your password',
            'id': 'login_password'
        })
    )

    def clean(self):
        cleaned_data = super().clean()
        ident = cleaned_data.get('username_or_email', '').strip()
        password = cleaned_data.get('password', '')

        if ident and password:
            user = None
            if '@' in ident:
                user_obj = User.objects.filter(email__iexact=ident).first()
                if user_obj:
                    user = authenticate(username=user_obj.username, password=password)
            if not user:
                user = authenticate(username=ident, password=password)

            if not user:
                raise ValidationError("Invalid email/username or password. Please check your credentials.")
            if not user.is_active:
                raise ValidationError("This account is currently disabled.")
            cleaned_data['user'] = user

        return cleaned_data


PHONE_VALIDATOR = RegexValidator(r'^(\+?91[\s-]?)?[6-9]\d{9}$', 'Enter a valid 10-digit Indian mobile number.')
PIN_VALIDATOR = RegexValidator(r'^[1-9]\d{5}$', 'Enter a valid 6-digit PIN code.')

INDIAN_STATES = [
    'Andaman and Nicobar Islands', 'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chandigarh',
    'Chhattisgarh', 'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Goa', 'Gujarat', 'Haryana',
    'Himachal Pradesh', 'Jammu and Kashmir', 'Jharkhand', 'Karnataka', 'Kerala', 'Ladakh', 'Lakshadweep',
    'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha', 'Puducherry',
    'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand',
    'West Bengal',
]


class CheckoutForm(forms.Form):
    ADDRESS_TYPES = [('Home', 'Home'), ('Work', 'Work'), ('Other', 'Other')]

    customer_name = forms.CharField(label='Full name', max_length=255)
    customer_phone = forms.CharField(label='Mobile number', max_length=20, validators=[PHONE_VALIDATOR])
    customer_email = forms.EmailField(label='Email')
    shipping_address = forms.CharField(label='Flat, house no., building, street, area',
                                       widget=forms.Textarea(attrs={'rows': 2}), max_length=500)
    city = forms.CharField(max_length=100)
    state = forms.ChoiceField(choices=[('', 'Select state')] + [(s, s) for s in INDIAN_STATES])
    postal_code = forms.CharField(label='PIN code', max_length=6, validators=[PIN_VALIDATOR])
    address_type = forms.ChoiceField(choices=ADDRESS_TYPES, initial='Home', required=False, widget=forms.RadioSelect)

    is_gift = forms.BooleanField(required=False)
    gift_recipient_name = forms.CharField(required=False, max_length=255)
    gift_recipient_phone = forms.CharField(required=False, max_length=20)
    gift_message = forms.CharField(required=False, max_length=250, widget=forms.Textarea(attrs={'rows': 3}))
    gift_wrap = forms.BooleanField(required=False)
    hide_invoice_price = forms.BooleanField(required=False)

    payment_method = forms.ChoiceField(choices=[])
    coupon_code = forms.CharField(required=False, max_length=30)

    def __init__(self, *args, payment_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['payment_method'].choices = payment_choices or []
        for name, field in self.fields.items():
            if isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
                continue
            css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs.setdefault('class', f'{css} luxury-input')
        self.fields['customer_phone'].widget.attrs.update({'inputmode': 'tel', 'placeholder': '10-digit mobile number'})
        self.fields['postal_code'].widget.attrs.update({'inputmode': 'numeric', 'placeholder': '6-digit PIN'})

    def clean_address_type(self):
        return self.cleaned_data.get('address_type') or 'Home'

    def clean_customer_phone(self):
        digits = ''.join(ch for ch in self.cleaned_data['customer_phone'] if ch.isdigit())
        return digits[-10:]

    def clean(self):
        data = super().clean()
        if data.get('is_gift'):
            if not data.get('gift_recipient_name'):
                self.add_error('gift_recipient_name', 'Enter the gift recipient\'s name.')
        else:
            for key in ('gift_recipient_name', 'gift_recipient_phone', 'gift_message'):
                data[key] = ''
            data['gift_wrap'] = False
            data['hide_invoice_price'] = False
        return data


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(coerce=int, choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)])
    title = forms.CharField(required=False, max_length=120)
    comment = forms.CharField(min_length=10, max_length=2000, widget=forms.Textarea(attrs={'rows': 4}))
