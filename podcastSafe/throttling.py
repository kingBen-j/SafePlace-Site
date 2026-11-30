"""
Classes de limitation de débit DRF basées sur l'IP réelle du client.

Les classes par défaut de DRF (AnonRateThrottle/UserRateThrottle) identifient
un client anonyme via X-Forwarded-For, qui est un en-tête cumulatif que le
client peut préremplir : sans NUM_PROXIES configuré, DRF prend cette valeur
telle quelle, ce qui permet de contourner la limite en envoyant une IP
différente à chaque requête.

X-Real-IP est fixé par Caddy (voir Caddyfile: header_up X-Real-IP {remote_host})
à partir de sa propre vue de la connexion TCP entrante et écrase toute valeur
envoyée par le client : il n'est pas falsifiable.
"""
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


def real_client_ip(request):
    real_ip = request.META.get('HTTP_X_REAL_IP')
    if real_ip:
        return real_ip.strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


class RealIpAnonRateThrottle(AnonRateThrottle):
    def get_ident(self, request):
        return real_client_ip(request)


class RealIpUserRateThrottle(UserRateThrottle):
    def get_ident(self, request):
        return real_client_ip(request)
