from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.http import JsonResponse
from django.views.static import serve as media_serve


def health(request):
    return JsonResponse({'status': 'ok'})


urlpatterns = [
    path('health/', health),
    path('admin/', admin.site.urls),
    path('', include('podcastSafe.urls')),
    path('api/v1/', include('podcastSafe.api_urls')),
    # Médias servis par Django même en DEBUG=False (fallback si nginx ne les
    # sert pas ; en production, le bloc "location /media/" de nginx est
    # prioritaire et plus performant).
    re_path(r'^media/(?P<path>.*)$', media_serve, {'document_root': settings.MEDIA_ROOT}),
]
