from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.products.models import Product
from apps.storefront.utils import safe_redirect
from .cart import Cart, make_key


def cart_detail(request):
    cart = Cart(request)
    return render(request, 'storefront/cart.html', {'cart': cart})


@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product.objects.prefetch_related('variants'), id=product_id, is_active=True)
    try:
        quantity = int(request.POST.get('quantity', 1))
    except (ValueError, TypeError):
        quantity = 1
    override = request.POST.get('override', 'false').lower() == 'true'
    if not override and quantity < 1:
        quantity = 1

    size = request.POST.get('size', '').strip()
    if product.has_variants:
        valid_sizes = {v.size for v in product.variants.all()}
        if size not in valid_sizes:
            messages.error(request, f"Please choose a size for '{product.title}'.")
            return redirect('storefront:product_detail', slug=product.slug)
    else:
        size = ''

    available = product.stock_for_size(size)
    if available < 1 and not (override and quantity == 0):
        label = f" in size {size}" if size else ''
        messages.error(request, f"Sorry, '{product.title}'{label} is out of stock.")
        return safe_redirect(request, request.POST.get('next'), fallback=reverse('cart:cart_detail'))

    previous = int(cart.cart.get(make_key(product.id, size), {}).get('quantity', 0))
    wanted = quantity if override else previous + quantity
    final_qty = cart.add(product=product, quantity=quantity, size=size, override_quantity=override)
    size_msg = f" (Size: {size})" if size else ""
    if final_qty == 0:
        messages.info(request, f"'{product.title}'{size_msg} removed from your bag.")
    elif final_qty < wanted:
        messages.warning(request, f"Only {available} of '{product.title}'{size_msg} available — your bag has {final_qty}.")
    elif not override:
        messages.success(request, f"Added '{product.title}'{size_msg} to your bag.")

    if request.POST.get('checkout_direct') == 'true':
        return redirect('storefront:checkout')
    if override:
        return redirect('cart:cart_detail')
    return safe_redirect(request, request.POST.get('next'), fallback=reverse('cart:cart_detail'))


@require_POST
def cart_remove(request, item_key):
    Cart(request).remove(item_key)
    messages.info(request, "Item removed from your bag.")
    return redirect('cart:cart_detail')
