"""Load the DEMO catalogue (a sample fashion & lifestyle shop called "AURA").

Usage:
    python seed_data.py            # loads demo data only if the store has no products yet
    python seed_data.py --force    # adds/refreshes demo products even if products exist

It never deletes your own products, never touches existing user accounts and
never changes any password. Create the owner account with:
    python manage.py createsuperuser
"""
import os
import sys
from decimal import Decimal

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from apps.orders.models import Coupon  # noqa: E402
from apps.products.models import Category, Product, ProductImage, ProductVariant, SubCategory  # noqa: E402
from apps.storefront.models import HeroBanner, StoreSettings  # noqa: E402

# Extra, honest product facts for the demo items (brand, colour, material, MRP, sizes).
EXTRA = {
    'AURA Ananya Embroidered Chanderi Silk Kurti & Palazzo Set': dict(brand='AURA Riwaayat', color='Emerald', color_hex='#065f46', material='Chanderi silk', mrp='3499', sizes={'S': 4, 'M': 8, 'L': 7, 'XL': 5}, featured=True),
    'AURA Zuri Floral Handblock Pure Cotton Angrakha Kurti Set': dict(brand='AURA Riwaayat', color='Blush pink', color_hex='#f472b6', material='Mulmul cotton', mrp='2199', sizes={'S': 8, 'M': 12, 'L': 10, 'XL': 8}),
    'AURA Aarohi Royal Velvet Festive Kurti & Dupatta Ensemble': dict(brand='AURA Riwaayat', color='Navy', color_hex='#1e3a8a', material='Velvet', sizes={'M': 4, 'L': 5, 'XL': 3}, featured=True),
    'AURA Meera Handcrafted Ivory Chikankari Kurta & Pant Set': dict(brand='AURA Riwaayat', color='Ivory', color_hex='#fef9c3', material='Georgette', mrp='2799', sizes={'XS': 4, 'S': 6, 'M': 8, 'L': 6, 'XL': 4}),
    'AURA Signature 480 GSM Heavyweight Oversized Hoodie': dict(brand='AURA Studio', color='Charcoal', color_hex='#374151', material='Cotton fleece', sizes={'S': 6, 'M': 10, 'L': 8, 'XL': 6}),
    'AURA Milano Tailored Double-Breasted Wool Overcoat': dict(brand='AURA Studio', color='Camel', color_hex='#b45309', material='Wool blend', mrp='7990', sizes={'38': 2, '40': 3, '42': 2, '44': 1}, featured=True),
    'AURA Studio Relaxed Linen Blend Resort Shirt': dict(brand='AURA Studio', color='Sage', color_hex='#6ee7b7', material='Linen blend', sizes={'S': 10, 'M': 12, 'L': 10, 'XL': 8}),
    'AURA Chrono Automatic Sapphire Gold Timepiece': dict(brand='AURA Chrono', color='Gold', color_hex='#d97706', material='Stainless steel', mrp='10990', featured=True),
    'AURA Heritage Full-Grain Leather Executive Briefcase': dict(brand='AURA Leather', color='Brown', color_hex='#78350f', material='Leather'),
    'AURA Amalfi Titanium Polarized Luxury Sunglasses': dict(brand='AURA Studio', color='Black', color_hex='#0f172a', material='Titanium', mrp='3290'),
    'AURA Full-Grain Leather Minimalist RFID Cardholder': dict(brand='AURA Leather', color='Brown', color_hex='#78350f', material='Leather'),
    'AURA Studio ANC Wireless Studio Headphones': dict(brand='AURA Sound', color='Black', color_hex='#0f172a', material='Aluminium', mrp='5490'),
    'AURA Pulse OLED Smart Fitness & Health Tracker': dict(brand='AURA Tech', color='Black', color_hex='#0f172a', material='Aluminium'),
    'AURA Tactile Ultra-Slim RGB Mechanical Keyboard': dict(brand='AURA Tech', color='Grey', color_hex='#6b7280', material='Aluminium'),
    'AURA Amber Botanicals Scented Soy Candle & Diffuser': dict(brand='AURA Home', color='Amber', color_hex='#d97706', material='Soy wax'),
    'AURA Artisan Matte Ceramic Barista Mug Duo': dict(brand='AURA Home', color='White', color_hex='#f8fafc', material='Ceramic', mrp='890'),
    'AURA Halo Dimmable Smart Wireless Desk Lamp': dict(brand='AURA Home', color='Beige', color_hex='#d4c5b9', material='Aluminium'),
}


def load_demo_catalog():
    # 2. Categories with vibrant imagery
    categories_data = [
        {
            "name": "Ethnic & Kurtis",
            "slug": "ethnic-wear",
            "description": "Handcrafted chanderi kurti sets, chikankari ensembles, and regal festive wear with intricate zari work.",
            "image": "https://images.unsplash.com/photo-1610030469983-98e550d6193c?w=900&auto=format&fit=crop&q=80"
        },
        {
            "name": "Western Fashion",
            "slug": "apparel",
            "description": "Heavyweight organic cotton hoodies, tailored merino coats, and relaxed French linen apparel.",
            "image": "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=900&auto=format&fit=crop&q=80"
        },
        {
            "name": "Timepieces & Leather",
            "slug": "accessories",
            "description": "Automatic sapphire watches, full-grain Italian leather bags, polarized eyewear, and EDC essentials.",
            "image": "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?w=900&auto=format&fit=crop&q=80"
        },
        {
            "name": "Audio & Smart Tech",
            "slug": "electronics",
            "description": "Studio-grade ANC titanium headphones, AMOLED fitness wearables, and custom mechanical keyboards.",
            "image": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=900&auto=format&fit=crop&q=80"
        },
        {
            "name": "Home & Aromatics",
            "slug": "home-living",
            "description": "Botanical soy candles, handcrafted ceramic barista mugs, and minimalist ambient smart lighting.",
            "image": "https://images.unsplash.com/photo-1603006905003-be475563bc59?w=900&auto=format&fit=crop&q=80"
        },
    ]

    category_objs = {}
    for cat_data in categories_data:
        cat = Category.objects.filter(slug=cat_data["slug"]).first()
        if not cat:
            cat = Category.objects.filter(name=cat_data["name"]).first()
        if not cat:
            cat = Category(slug=cat_data["slug"], name=cat_data["name"])
        cat.name = cat_data["name"]
        cat.slug = cat_data["slug"]
        cat.description = cat_data["description"]
        cat.image = cat_data["image"]
        cat.save()
        category_objs[cat.name] = cat
        print(f"  - Category: {cat.name}")

    # 3. Subcategories
    subcategories_data = [
        # Ethnic & Kurtis
        {"category": category_objs["Ethnic & Kurtis"], "name": "Embroidered Kurti Sets", "description": "Silk, chanderi, and festive 3-piece kurti sets"},
        {"category": category_objs["Ethnic & Kurtis"], "name": "Cotton Angrakha & Daily Kurtas", "description": "Pure cotton block print & angrakha styles"},
        {"category": category_objs["Ethnic & Kurtis"], "name": "Festive Chikankari Ensembles", "description": "Handcrafted georgette & velvet festive wear"},

        # Western Fashion
        {"category": category_objs["Western Fashion"], "name": "Heavyweight Hoodies", "description": "480 GSM French Terry luxury streetwear"},
        {"category": category_objs["Western Fashion"], "name": "Tailored Outerwear & Coats", "description": "Merino wool overcoats & trench jackets"},
        {"category": category_objs["Western Fashion"], "name": "Linen & Casual Shirts", "description": "Breathable French linen & resort shirts"},

        # Timepieces & Leather
        {"category": category_objs["Timepieces & Leather"], "name": "Automatic Timepieces", "description": "Sapphire crystal Japanese automatic watches"},
        {"category": category_objs["Timepieces & Leather"], "name": "Leather Briefcases & Bags", "description": "Full-grain Tuscan leather executive bags"},
        {"category": category_objs["Timepieces & Leather"], "name": "Eyewear & Cardholders", "description": "Titanium polarized shades & RFID wallets"},

        # Audio & Smart Tech
        {"category": category_objs["Audio & Smart Tech"], "name": "Studio & ANC Audio", "description": "High fidelity titanium driver headphones"},
        {"category": category_objs["Audio & Smart Tech"], "name": "Smart Fitness Trackers", "description": "AMOLED health tracking smart wearables"},
        {"category": category_objs["Audio & Smart Tech"], "name": "Custom Peripherals", "description": "CNC aluminum tactile mechanical keyboards"},

        # Home & Aromatics
        {"category": category_objs["Home & Aromatics"], "name": "Luxury Candles & Diffusers", "description": "Hand-poured botanical soy candles"},
        {"category": category_objs["Home & Aromatics"], "name": "Artisan Ceramics & Mugs", "description": "Matte glazed handcrafted ceramic drinkware"},
        {"category": category_objs["Home & Aromatics"], "name": "Ambient Smart Lighting", "description": "Touch dimmable architectural desk lamps"},
    ]

    subcategory_objs = {}
    for sub_data in subcategories_data:
        sub, _ = SubCategory.objects.get_or_create(
            category=sub_data["category"],
            name=sub_data["name"],
            defaults={"description": sub_data["description"]}
        )
        subcategory_objs[sub.name] = sub
        print(f"    * SubCategory: {sub.category.name} -> {sub.name}")

    # 4. Rich Vibrant Product Catalog with Real Models & Lifestyle Imagery
    products_data = [
        # --- ETHNIC & KURTIS ---
        {
            "title": "AURA Ananya Embroidered Chanderi Silk Kurti & Palazzo Set",
            "category": category_objs["Ethnic & Kurtis"],
            "subcategory": subcategory_objs["Embroidered Kurti Sets"],
            "price": 2899.00,
            "stock_quantity": 24,
            "description": "Exquisite Royal Emerald Chanderi Silk Kurti paired with matching flared palazzos and an organza zari dupatta. Featuring delicate gold gota patti and intricate hand zardozi work on neckline and sleeves. Perfect for festive celebrations, weddings, and formal soirees.",
            "image": "https://images.unsplash.com/photo-1610030469983-98e550d6193c?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1610030469983-98e550d6193c?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1617627143750-d86bc21e42bb?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1583391733956-3750e0ff4e8b?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Zuri Floral Handblock Pure Cotton Angrakha Kurti Set",
            "category": category_objs["Ethnic & Kurtis"],
            "subcategory": subcategory_objs["Cotton Angrakha & Daily Kurtas"],
            "price": 1749.00,
            "stock_quantity": 38,
            "description": "Crafted from 100% fine breathable Mulmul cotton, this Blush Rose Angrakha Kurti features traditional handblock floral motifs, artisan tassel tie-ups, and a relaxed silhouette for effortless all-day grace and comfort.",
            "image": "https://images.unsplash.com/photo-1594633312681-425c7b97ccd1?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1594633312681-425c7b97ccd1?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1567401893414-76b7b1e5a7a5?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1539109136881-3be0616acf4b?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Aarohi Royal Velvet Festive Kurti & Dupatta Ensemble",
            "category": category_objs["Ethnic & Kurtis"],
            "subcategory": subcategory_objs["Festive Chikankari Ensembles"],
            "price": 3499.00,
            "stock_quantity": 12,
            "description": "Indulge in pure opulence with our Midnight Royal micro-velvet straight kurti ensemble. Adorned with heritage metallic tilla threadwork and paired with a sheer tissue silk dupatta for grand wedding galas.",
            "image": "https://images.unsplash.com/photo-1509631179647-0177331693ae?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1509631179647-0177331693ae?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1496747611176-843222e1e57c?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Meera Handcrafted Ivory Chikankari Kurta & Pant Set",
            "category": category_objs["Ethnic & Kurtis"],
            "subcategory": subcategory_objs["Festive Chikankari Ensembles"],
            "price": 2299.00,
            "stock_quantity": 28,
            "description": "Timeless Ivory Pearl pure georgette kurta set embellished with intricate Lucknawi Chikankari needlework, pearl bead accents, and matched with tapered scalloped lace cigarette trousers.",
            "image": "https://images.unsplash.com/photo-1572804013309-59a88b7e92f1?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1572804013309-59a88b7e92f1?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1558769132-cb1aea458c5e?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },

        # --- WESTERN FASHION ---
        {
            "title": "AURA Signature 480 GSM Heavyweight Oversized Hoodie",
            "category": category_objs["Western Fashion"],
            "subcategory": subcategory_objs["Heavyweight Hoodies"],
            "price": 2490.00,
            "stock_quantity": 30,
            "description": "Architectural oversized hoodie spun from 480 GSM 100% organic French Terry cotton. Features a structured double-layered hood, dropped shoulders, and subtle matte tonal branding embroidery.",
            "image": "https://images.unsplash.com/photo-1556905055-8f358a7a47b2?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1556905055-8f358a7a47b2?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1509967419530-da38b4704bc6?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Milano Tailored Double-Breasted Wool Overcoat",
            "category": category_objs["Western Fashion"],
            "subcategory": subcategory_objs["Tailored Outerwear & Coats"],
            "price": 6490.00,
            "stock_quantity": 8,
            "description": "Sartorial Warm Camel tailored double-breasted overcoat tailored in premium Virgin Merino Wool with horn button fastenings and a satin interior lining for refined winter layering.",
            "image": "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1488161628813-04466f872be2?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1516257984-b1b4d707412e?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Studio Relaxed Linen Blend Resort Shirt",
            "category": category_objs["Western Fashion"],
            "subcategory": subcategory_objs["Linen & Casual Shirts"],
            "price": 1490.00,
            "stock_quantity": 40,
            "description": "Breathable Sage Mist organic French linen shirt with a relaxed camp collar, natural mother-of-pearl buttons, and a breezy lightweight drape tailored for tropical elegance.",
            "image": "https://images.unsplash.com/photo-1602810318383-e386cc2a3ccf?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1602810318383-e386cc2a3ccf?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1521572267360-ee0c2909d518?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },

        # --- TIMEPIECES & LEATHER ---
        {
            "title": "AURA Chrono Automatic Sapphire Gold Timepiece",
            "category": category_objs["Timepieces & Leather"],
            "subcategory": subcategory_objs["Automatic Timepieces"],
            "price": 8990.00,
            "stock_quantity": 6,
            "description": "Masterpiece mechanical wristwatch featuring Japanese 24-jewel automatic movement, scratch-proof sapphire crystal glass, 5 ATM water resistance, and an interchangeable Tuscan saddle leather strap.",
            "image": "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1524805444758-089113d48a6d?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Heritage Full-Grain Leather Executive Briefcase",
            "category": category_objs["Timepieces & Leather"],
            "subcategory": subcategory_objs["Leather Briefcases & Bags"],
            "price": 4990.00,
            "stock_quantity": 14,
            "description": "Handmade Cognac Brown vegetable-tanned Italian leather briefcase. Features a plush micro-suede 15.6-inch laptop pocket, antique brass hardware, and a detachable padded shoulder strap.",
            "image": "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1622560480605-d83c853bc5c3?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Amalfi Titanium Polarized Luxury Sunglasses",
            "category": category_objs["Timepieces & Leather"],
            "subcategory": subcategory_objs["Eyewear & Cardholders"],
            "price": 2790.00,
            "stock_quantity": 22,
            "description": "Featherweight aerospace-grade titanium frame with Japanese CR-39 polarized lenses providing 100% UVA/UVB protection and anti-reflective optical clarity.",
            "image": "https://images.unsplash.com/photo-1511499767150-a48a237f0083?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1511499767150-a48a237f0083?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1508296695146-257a814070b4?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Full-Grain Leather Minimalist RFID Cardholder",
            "category": category_objs["Timepieces & Leather"],
            "subcategory": subcategory_objs["Eyewear & Cardholders"],
            "price": 890.00,
            "stock_quantity": 55,
            "description": "Ultra-slim 6-slot cardholder handcrafted from genuine vegetable-tanned Cognac leather with integrated RFID anti-theft blocking mesh.",
            "image": "https://images.unsplash.com/photo-1627123424574-724758594e93?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1627123424574-724758594e93?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1606503153255-59d8b8b82176?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },

        # --- AUDIO & SMART TECH ---
        {
            "title": "AURA Studio ANC Wireless Studio Headphones",
            "category": category_objs["Audio & Smart Tech"],
            "subcategory": subcategory_objs["Studio & ANC Audio"],
            "price": 4490.00,
            "stock_quantity": 18,
            "description": "Studio-grade over-ear wireless headphones with hybrid Active Noise Cancellation, custom 40mm titanium drivers, 38-hour battery playback, and memory-foam ear cushions.",
            "image": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1484704849700-f032a568e944?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1546435770-a3e426bf472b?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Pulse OLED Smart Fitness & Health Tracker",
            "category": category_objs["Audio & Smart Tech"],
            "subcategory": subcategory_objs["Smart Fitness Trackers"],
            "price": 3290.00,
            "stock_quantity": 25,
            "description": "Vibrant curved AMOLED display smart fitness tracker. Tracks continuous heart rate, blood oxygen (SpO2), sleep metrics, 40+ sport modes, and delivers 10-day battery stamina.",
            "image": "https://images.unsplash.com/photo-1579586337278-3befd40fd17a?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1579586337278-3befd40fd17a?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1508685096489-7aacd43bd3b1?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1510017803434-a899398421b3?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Tactile Ultra-Slim RGB Mechanical Keyboard",
            "category": category_objs["Audio & Smart Tech"],
            "subcategory": subcategory_objs["Custom Peripherals"],
            "price": 2890.00,
            "stock_quantity": 16,
            "description": "CNC machined anodized aluminum mechanical keyboard. Equipped with factory pre-lubed tactile switches, PBT double-shot keycaps, Bluetooth 5.2/2.4GHz multi-device connectivity, and RGB per-key illumination.",
            "image": "https://images.unsplash.com/photo-1587829741301-dc798b83add3?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1587829741301-dc798b83add3?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1618384887929-16ec33fab9ef?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1595225476474-87563907a212?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },

        # --- HOME & AROMATICS ---
        {
            "title": "AURA Amber Botanicals Scented Soy Candle & Diffuser",
            "category": category_objs["Home & Aromatics"],
            "subcategory": subcategory_objs["Luxury Candles & Diffusers"],
            "price": 1190.00,
            "stock_quantity": 42,
            "description": "Hand-poured 100% natural soy wax candle infused with organic sandalwood, cedar, and smoky amber essential oils. Features a crackling natural wood wick for 65 hours of tranquil ambiance.",
            "image": "https://images.unsplash.com/photo-1603006905003-be475563bc59?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1603006905003-be475563bc59?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1506880018603-83d5b814b5a6?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Artisan Matte Ceramic Barista Mug Duo",
            "category": category_objs["Home & Aromatics"],
            "subcategory": subcategory_objs["Artisan Ceramics & Mugs"],
            "price": 690.00,
            "stock_quantity": 60,
            "description": "Pair of artisanal wheel-thrown ceramic mugs with a tactile Chalk White satin matte finish. Double-insulated 350ml capacity designed for specialty pour-over coffee and matcha.",
            "image": "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1517256064527-09c73fc73e38?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
        {
            "title": "AURA Halo Dimmable Smart Wireless Desk Lamp",
            "category": category_objs["Home & Aromatics"],
            "subcategory": subcategory_objs["Ambient Smart Lighting"],
            "price": 2190.00,
            "stock_quantity": 20,
            "description": "Minimalist architectural LED lamp with stepless capacitive touch dimming, 3 color temperature modes (2700K - 6500K), and an integrated 15W Qi wireless fast charging base.",
            "image": "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?w=900&auto=format&fit=crop&q=80",
            "gallery": [
                "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?w=900&auto=format&fit=crop&q=80",
                "https://images.unsplash.com/photo-1513506003901-1e6a229e2d15?w=900&auto=format&fit=crop&q=80"
            ],
            "is_active": True,
        },
    ]

    for prod_data in products_data:
        gallery_urls = prod_data.pop("gallery", [])
        extra = EXTRA.get(prod_data["title"], {})
        sizes = extra.get('sizes')
        p, created = Product.objects.get_or_create(title=prod_data["title"], defaults=prod_data)
        for key in ('category', 'subcategory', 'price', 'description', 'image', 'is_active'):
            setattr(p, key, Decimal(str(prod_data[key])) if key == "price" else prod_data[key])
        p.brand = extra.get('brand', '')
        p.color = extra.get('color', '')
        p.color_hex = extra.get('color_hex', '')
        p.material = extra.get('material', '')
        p.mrp = Decimal(extra['mrp']) if extra.get('mrp') else None
        p.is_featured = extra.get('featured', False)
        if not sizes:
            p.stock_quantity = prod_data['stock_quantity']
        p.save()
        if created:
            for g_url in gallery_urls:
                ProductImage.objects.create(product=p, image=g_url)
            for order, (size, stock) in enumerate((sizes or {}).items()):
                ProductVariant.objects.create(product=p, size=size, stock=stock, sort_order=order)
            p.sync_stock_from_variants()
        print(f"  + {p.title} (₹{p.price}, stock {p.stock_quantity})")


def load_demo_store_settings():
    store = StoreSettings.load()
    if store.store_name == 'My Store':
        store.store_name = 'AURA'
        store.tagline = 'Modern Indian fashion & lifestyle essentials'
        store.announcement = 'Free delivery on orders over ₹1,499 | Cash on Delivery available | Easy 7-day returns'
        store.shipping_fee = Decimal('79.00')
        store.free_shipping_threshold = Decimal('1499.00')
        store.about_title = 'About AURA'
        store.about_text = ('AURA is a demo store that shows how this platform works. Replace this text in '
                            'Dashboard → Store settings with the story of your own shop.')
        store.about_image = 'https://images.unsplash.com/photo-1519710164239-da123dc03ef4?w=1400&auto=format&fit=crop&q=80'
        store.save()
        print("[+] Demo store settings applied (store name: AURA)")
    if not HeroBanner.objects.exists():
        HeroBanner.objects.create(title='Festive kurti sets', highlight='Handcrafted in India',
                                  subtitle='Chanderi silk, chikankari and hand-block cotton for every celebration.',
                                  image='https://images.unsplash.com/photo-1610030469983-98e550d6193c?w=2000&auto=format&fit=crop&q=80',
                                  button_text='Shop ethnic wear', button_link='/?category=ethnic-wear#products-section', sort_order=1)
        HeroBanner.objects.create(title='Everyday essentials', highlight='Hoodies, shirts & coats',
                                  subtitle='Comfortable basics in natural fabrics.',
                                  image='https://images.unsplash.com/photo-1539571696357-5a69c17a67c6?w=2000&auto=format&fit=crop&q=80',
                                  button_text='Shop western wear', button_link='/?category=apparel#products-section', sort_order=2)
        print("[+] Demo home-page banners created")
    for code, kind, value, min_order, desc in [
        ('WELCOME10', Coupon.TYPE_PERCENT, '10', '0', '10% off your first order'),
        ('FLAT200', Coupon.TYPE_FLAT, '200', '1999', '₹200 off on orders of ₹1,999+'),
    ]:
        Coupon.objects.get_or_create(code=code, defaults=dict(discount_type=kind, value=Decimal(value),
                                                              min_order=Decimal(min_order), description=desc))


def main():
    force = '--force' in sys.argv
    if Product.objects.exists() and not force:
        print("Store already has products – demo catalogue not loaded (use --force to add it anyway).")
        return
    print("--- Loading demo catalogue ---")
    load_demo_store_settings()
    load_demo_catalog()
    print(f"--- Done. Products: {Product.objects.count()} ---")


if __name__ == '__main__':
    main()
