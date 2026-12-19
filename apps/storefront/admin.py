from django.contrib import admin
from .models import HeroBanner, NewsletterSubscriber, StoreSettings

admin.site.register(StoreSettings)
admin.site.register(HeroBanner)
admin.site.register(NewsletterSubscriber)
