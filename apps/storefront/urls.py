from django.urls import path
from . import views

app_name = 'storefront'

urlpatterns = [
    path('', views.home, name='home'),
    path('search/suggest/', views.search_suggest, name='search_suggest'),
    path('product/<slug:slug>/', views.product_detail, name='product_detail'),
    path('product/<int:product_id>/review/', views.add_product_review, name='add_product_review'),
    path('wishlist/', views.wishlist, name='wishlist'),
    path('wishlist/toggle/<int:product_id>/', views.toggle_wishlist, name='toggle_wishlist'),
    path('newsletter/', views.newsletter_signup, name='newsletter_signup'),
    path('checkout/', views.checkout, name='checkout'),
    path('orders/<str:order_number>/', views.order_detail, name='order_detail'),
    path('order-success/<str:order_number>/', views.order_detail, name='order_success'),
    path('orders/<str:order_number>/pay/', views.order_pay, name='order_pay'),
    path('orders/<str:order_number>/pay/verify/', views.order_pay_verify, name='order_pay_verify'),
    path('orders/<str:order_number>/pay/failed/', views.order_pay_failed, name='order_pay_failed'),
    path('payments/razorpay/webhook/', views.razorpay_webhook, name='razorpay_webhook'),

    path('account/register/', views.user_register, name='user_register'),
    path('account/login/', views.user_login, name='user_login'),
    path('account/logout/', views.user_logout, name='user_logout'),
    path('account/orders/', views.my_orders, name='my_orders'),
    path('my-orders/', views.my_orders, name='my_orders_alias'),
    path('account/google/', views.google_login, name='google_login'),

    path('pages/<slug:slug>/', views.info_page, name='info_page'),
]
