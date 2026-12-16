"""
URL configuration for nada_erp project.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.core.views import universal_search

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls', namespace='accounts')),
    path('rentals/', include('apps.drilling_rentals.urls', namespace='drilling_rentals')),
    path('logistics/', include('apps.logistics_freight.urls', namespace='logistics_freight')),
    path('inventory/', include('apps.inventory_supplies.urls', namespace='inventory_supplies')),
    path('finance/', include('apps.finance.urls', namespace='finance')),
    path('search/', universal_search, name='global_search'),
    path('', include('apps.core.urls', namespace='core')),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
