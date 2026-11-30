from decouple import config
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.views.static import serve as media_serve

# URL secrète pour l'admin Django : ne jamais utiliser 'admin/' en production,
# c'est la premiere cible scannee par les bots. Valeur definie dans .env.
ADMIN_URL_PATH = config('ADMIN_URL_PATH', default='admin/')


def health(request):
    return JsonResponse({'status': 'ok'})


def google_site_verification(request):
    return HttpResponse(
        'google-site-verification: google5670bd1b4aeb5e36.html',
        content_type='text/html',
    )


def robots_txt(request):
    site_url = settings.SITE_URL.rstrip('/')
    content = (
        'User-agent: *\n'
        'Allow: /\n'
        f'Sitemap: {site_url}/sitemap.xml\n'
    )
    return HttpResponse(content, content_type='text/plain')


def sitemap_xml(request):
    site_url = settings.SITE_URL.rstrip('/')
    paths = [
        '', 'podcasts/', 'videos/', 'live/', 'evenements/', 'apropos/', 'contact/', 'don/',
    ]
    urls = ''.join(f'<url><loc>{site_url}/{p}</loc></url>' for p in paths)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f'{urls}'
        '</urlset>'
    )
    return HttpResponse(xml, content_type='application/xml')


urlpatterns = [
    path('health/', health),
    path('google5670bd1b4aeb5e36.html', google_site_verification),
    path('robots.txt', robots_txt),
    path('sitemap.xml', sitemap_xml),
    path(ADMIN_URL_PATH, admin.site.urls),
    path('', include('podcastSafe.urls')),
    path('api/v1/', include('podcastSafe.api_urls')),
    # Médias servis par Django même en DEBUG=False (fallback si nginx ne les
    # sert pas ; en production, le bloc "location /media/" de nginx est
    # prioritaire et plus performant).
    re_path(r'^media/(?P<path>.*)$', media_serve, {'document_root': settings.MEDIA_ROOT}),
]
