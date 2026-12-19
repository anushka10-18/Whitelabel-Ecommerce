from django.urls import path
from . import views

app_name = 'admin_dashboard'

urlpatterns = [
    path('login/', views.admin_login, name='login'),
    path('logout/', views.admin_logout, name='logout'),
    path('', views.overview, name='overview'),

    # Products
    path('products/', views.products_list, name='products_list'),
    path('products/add/', views.product_add, name='product_add'),
    path('products/<int:pk>/edit/', views.product_edit, name='product_edit'),
    path('products/<int:pk>/images/<int:image_id>/delete/', views.product_image_delete, name='product_image_delete'),
    path('products/<int:pk>/toggle-visibility/', views.product_toggle_visibility, name='product_toggle_visibility'),
    path('products/<int:pk>/delete/', views.product_delete, name='product_delete'),

    # Categories
    path('categories/', views.categories_list, name='categories_list'),
    path('categories/<int:pk>/edit/', views.category_edit, name='category_edit'),
    path('categories/<int:pk>/delete/', views.category_delete, name='category_delete'),
    path('subcategories/<int:pk>/delete/', views.subcategory_delete, name='subcategory_delete'),

    # Coupons
    path('coupons/', views.coupons_list, name='coupons_list'),
    path('coupons/add/', views.coupon_form, name='coupon_add'),
    path('coupons/<int:pk>/edit/', views.coupon_form, name='coupon_edit'),
    path('coupons/<int:pk>/delete/', views.coupon_delete, name='coupon_delete'),

    # Reviews
    path('reviews/', views.reviews_list, name='reviews_list'),
    path('reviews/<int:pk>/action/', views.review_action, name='review_action'),

    # Orders
    path('orders/', views.orders_list, name='orders_list'),
    path('orders/<int:pk>/', views.order_detail, name='order_detail'),

    # Store
    path('settings/', views.store_settings, name='store_settings'),
    path('banners/', views.banners_list, name='banners_list'),
    path('banners/add/', views.banner_form, name='banner_add'),
    path('banners/<int:pk>/edit/', views.banner_form, name='banner_edit'),
    path('banners/<int:pk>/delete/', views.banner_delete, name='banner_delete'),
    path('subscribers/', views.subscribers_list, name='subscribers_list'),
]
