"""Session cart.

Only product id, size and quantity are kept in the session. Prices, stock and
availability are always read fresh from the database, so a price change by the
store owner is reflected immediately and a customer can never pay an old price.
"""
from decimal import Decimal

from apps.products.models import Product

CART_SESSION_ID = 'shopping_cart'


def make_key(product_id, size=''):
    size = str(size or '').strip()
    return f"{product_id}_{size}" if size else str(product_id)


class Cart:
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_ID)
        if not isinstance(cart, dict):
            cart = self.session[CART_SESSION_ID] = {}
        self.cart = cart
        self._items = None

    # ---- mutation ---------------------------------------------------------
    def add(self, product, quantity=1, size='', override_quantity=False):
        """Add/update a line. Returns the quantity actually in the cart afterwards."""
        size = str(size or '').strip()
        key = make_key(product.id, size)
        line = self.cart.get(key) or {'product_id': product.id, 'size': size, 'quantity': 0}
        new_qty = int(quantity) if override_quantity else int(line.get('quantity', 0)) + int(quantity)
        available = product.stock_for_size(size)
        new_qty = max(0, min(new_qty, available))
        if new_qty <= 0:
            self.cart.pop(key, None)
        else:
            line['quantity'] = new_qty
            line.pop('price', None)  # legacy carts stored a price; never trust it
            self.cart[key] = line
        self.save()
        return new_qty

    def remove(self, key):
        self.cart.pop(str(key), None)
        self.save()

    def clear(self):
        self.session[CART_SESSION_ID] = {}
        self.cart = self.session[CART_SESSION_ID]
        self.save()

    def save(self):
        self._items = None
        self.session.modified = True

    # ---- reading ----------------------------------------------------------
    def _load(self):
        if self._items is not None:
            return self._items
        ids = set()
        for key, line in self.cart.items():
            pid = line.get('product_id') or str(key).split('_')[0]
            if str(pid).isdigit():
                ids.add(int(pid))
        products = {
            p.id: p for p in Product.objects.filter(id__in=ids, is_active=True)
            .select_related('category', 'subcategory').prefetch_related('images', 'variants')
        }
        items, stale = [], []
        for key, line in list(self.cart.items()):
            pid = line.get('product_id') or str(key).split('_')[0]
            product = products.get(int(pid)) if str(pid).isdigit() else None
            if not product:
                stale.append(key)
                continue
            size = line.get('size', '')
            try:
                quantity = int(line.get('quantity', 1))
            except (TypeError, ValueError):
                quantity = 1
            available = product.stock_for_size(size)
            price = product.price
            items.append({
                'item_key': key,
                'product': product,
                'quantity': quantity,
                'size': size,
                'price': price,
                'total_price': price * quantity,
                'available': available,
                'exceeds_stock': quantity > available,
            })
        if stale:
            for key in stale:
                self.cart.pop(key, None)
            self.session.modified = True
        self._items = items
        return items

    def __iter__(self):
        return iter(self._load())

    def __len__(self):
        return sum(item['quantity'] for item in self._load())

    def get_total_price(self):
        return sum((item['total_price'] for item in self._load()), Decimal('0.00'))

    @property
    def has_stock_problems(self):
        return any(item['exceeds_stock'] for item in self._load())
