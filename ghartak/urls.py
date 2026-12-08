from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from core.views import admin_dashboard

admin.site.site_header = 'GharTak Admin'
admin.site.site_title = 'GharTak Admin Portal'
admin.site.index_title = 'GharTak Cab Operations & Bookings'

urlpatterns = [
    path('admin/dashboard/', admin_dashboard, name='admin_dashboard'),
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
