# Guide de déploiement Hostinger — The SafePlace by K

Ce projet est une application **Django 4.2** (Python). Sur Hostinger, elle se déploie
sur un **VPS Hostinger** (l'hébergement web mutualisé Hostinger ne supporte pas Django).

---

## 1. Checklist avant déploiement

- [ ] Copier `.env.example` en `.env` et remplir toutes les valeurs
- [ ] Générer une `SECRET_KEY` :
  `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
- [ ] `DEBUG=False` (déjà la valeur par défaut)
- [ ] `ALLOWED_HOSTS=mondomaine.com,www.mondomaine.com`
- [ ] Configurer la base PostgreSQL (`DATABASE_URL`) — ou laisser SQLite pour un petit site
- [ ] Prévoir l'espace disque du VPS : les vidéos uploadées sont stockées dans `media/` (servi par nginx)
- [ ] Configurer l'email SMTP (Hostinger fournit `smtp.hostinger.com`)

---

## 2. Déploiement sur VPS Hostinger (Ubuntu)

### Installation des dépendances système

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nginx ffmpeg
# ffmpeg est OBLIGATOIRE pour le studio de live streaming (/studio/)
```

### Installation de l'application

```bash
cd /var/www
# Téléversez le dossier du projet ici (via git, scp ou le gestionnaire de fichiers)
cd site-kaely-main

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
nano .env   # remplir les valeurs

python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

### Lancer avec Gunicorn

> ⚠️ **Important pour le live streaming** : le studio garde le processus FFmpeg
> en mémoire. Utilisez **1 seul worker** avec plusieurs threads.

```bash
gunicorn Safeplace.wsgi:application \
  --bind 127.0.0.1:8000 \
  --workers 1 --threads 8 --timeout 120
```

Pour un service systemd (`/etc/systemd/system/safeplace.service`) :

```ini
[Unit]
Description=SafePlace Django
After=network.target

[Service]
User=www-data
WorkingDirectory=/var/www/site-kaely-main
EnvironmentFile=/var/www/site-kaely-main/.env
ExecStart=/var/www/site-kaely-main/venv/bin/gunicorn Safeplace.wsgi:application --bind 127.0.0.1:8000 --workers 1 --threads 8 --timeout 120
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now safeplace
```

### Nginx (reverse proxy + SSL)

Le fichier `nginx.conf` du projet peut servir de base. L'essentiel :

```nginx
server {
    server_name mondomaine.com www.mondomaine.com;

    client_max_body_size 100M;   # uploads vidéo par chunks

    location /static/ { alias /var/www/site-kaely-main/staticfiles/; }
    location /media/  { alias /var/www/site-kaely-main/media/; }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

SSL gratuit avec Let's Encrypt :

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d mondomaine.com -d www.mondomaine.com
```

### Alternative : Docker

Le projet contient `Dockerfile` et `docker-compose.yml` :

```bash
docker compose up -d --build
```

---

## 3. Le live streaming en production

1. Connectez-vous en admin puis ouvrez **`/studio/`**.
2. Renseignez vos clés RTMP (YouTube, TikTok, Instagram).
3. Renseignez le **« Lien de visionnage public »** (lien YouTube de votre live) :
   il sera intégré automatiquement sur la page `/live/` du site pour que les
   visiteurs regardent le direct sans quitter le site.
4. Cliquez **GO LIVE** — la page `/live/` se met à jour automatiquement.

Prérequis serveur : `ffmpeg` installé + Gunicorn en **1 worker** (voir plus haut).

---

## 4. Vérifications après déploiement

- `https://mondomaine.com/health/` renvoie `{"status": "ok"}`
- Page d'accueil, `/podcasts/`, `/videos/`, `/live/`, `/evenements/` s'affichent
- Lecture d'un podcast (son OK) et d'une vidéo (image avant lecture + son OK)
- Envoi d'un message via `/contact/` (email reçu)
- `/admin/` accessible et sécurisé (HTTPS)
