from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.core.mail import send_mail
from django.core.cache import cache
from django.conf import settings
from django.utils.text import slugify
from django.contrib.auth import get_user_model, login, logout, authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import OperationalError, ProgrammingError, IntegrityError
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
import logging
import os
import json

from .models import Episode, LiveStream, Category, Subscription, ContactMessage, Comment, Event, Like
from .auth import owner_required, subscriber_required


User = get_user_model()
logger = logging.getLogger(__name__)



def home(request):
    try:
        published = Episode.objects.select_related('category').filter(is_published=True)
        latest_episodes = list(published.filter(episode_type='podcast')[:6])
        latest_videos = list(published.filter(episode_type='video')[:4])
        live_streams = list(LiveStream.objects.filter(status='live')[:4])
        featured = published.first()
        categories = list(Category.objects.all())
        category_ids_by_slug = {slugify(cat.name).replace('-', '_'): str(cat.id) for cat in categories}
    except (OperationalError, ProgrammingError) as e:
        logger.error('home: DB error: %s', e)
        latest_episodes = []
        latest_videos = []
        live_streams = []
        featured = None
        categories = []
        category_ids_by_slug = {}
    context = {
        'latest_episodes': latest_episodes,
        'latest_videos': latest_videos,
        'live_streams': live_streams,
        'featured': featured,
        'categories': categories,
        'category_ids_by_slug': category_ids_by_slug,
    }
    return render(request, 'Accueil.html', context)


def podcasts(request):
    # select_related('category') : la liste + les cartes affichent episode.category.name/icon
    # pour chaque ligne -- sans lui, chaque épisode déclenche sa propre requête (N+1).
    episodes = Episode.objects.select_related('category').filter(is_published=True, episode_type='podcast')
    categories = Category.objects.filter(for_type__in=['podcast', 'all'])
    selected_cat = request.GET.get('categorie')
    if selected_cat:
        if str(selected_cat).isdigit():
            episodes_filtered = episodes.filter(category__id=selected_cat)
        else:
            slug = slugify(str(selected_cat).replace('_', '-'))
            all_cats = Category.objects.all()
            cat_ids = [c.id for c in all_cats if slugify(c.name) == slug]
            episodes_filtered = episodes.filter(category_id__in=cat_ids) if cat_ids else episodes.none()
    else:
        episodes_filtered = episodes
    context = {'episodes': episodes_filtered, 'categories': categories, 'selected_cat': selected_cat}
    return render(request, 'podcasts.html', context)


def videos(request):
    episodes = Episode.objects.select_related('category').filter(is_published=True, episode_type='video')
    categories = Category.objects.filter(for_type__in=['video', 'all'])
    selected_cat = request.GET.get('categorie')
    if selected_cat:
        if str(selected_cat).isdigit():
            episodes_filtered = episodes.filter(category__id=selected_cat)
        else:
            slug = slugify(str(selected_cat).replace('_', '-'))
            all_cats = Category.objects.all()
            cat_ids = [c.id for c in all_cats if slugify(c.name) == slug]
            episodes_filtered = episodes.filter(category_id__in=cat_ids) if cat_ids else episodes.none()
    else:
        episodes_filtered = episodes
    context = {'episodes': episodes_filtered, 'categories': categories, 'selected_cat': selected_cat}
    return render(request, 'videos.html', context)


def podcast_detail(request, pk):
    episode = get_object_or_404(Episode, pk=pk, is_published=True, episode_type='podcast')
    similar = (
        Episode.objects.filter(
            is_published=True,
            episode_type='podcast',
            category=episode.category,
        )
        .exclude(pk=pk)[:3]
    )
    comments = episode.comments.filter(is_approved=True)
    context = {
        'episode': episode,
        'similar_episodes': similar,
        'youtube_embed_url': episode.get_youtube_embed_url(),
        'comments': comments,
        'comment_count': comments.count(),
        'likes_count': episode.likes.count(),
        'liked': request.user.is_authenticated and episode.likes.filter(user=request.user).exists(),
    }
    return render(request, 'podcast_detail.html', context)


def video_detail(request, pk):
    episode = get_object_or_404(Episode, pk=pk, is_published=True, episode_type='video')
    similar = (
        Episode.objects.filter(
            is_published=True,
            episode_type='video',
            category=episode.category,
        )
        .exclude(pk=pk)[:3]
    )
    comments = episode.comments.filter(is_approved=True)
    # Vérifie si le fichier local existe vraiment sur le disque
    file_exists = False
    if episode.video_file:
        try:
            file_exists = os.path.exists(episode.video_file.path)
        except Exception:
            pass
    has_downloadable = file_exists or bool((episode.video_url or '').strip())
    context = {
        'episode': episode,
        'similar_episodes': similar,
        'youtube_embed_url': episode.get_youtube_embed_url(),
        'comments': comments,
        'comment_count': comments.count(),
        'has_downloadable': has_downloadable,
        'likes_count': episode.likes.count(),
        'liked': request.user.is_authenticated and episode.likes.filter(user=request.user).exists(),
    }
    return render(request, 'video_detail.html', context)


def live(request):
    streams = LiveStream.objects.filter(status='live')
    scheduled = LiveStream.objects.filter(status='scheduled')
    context = {'streams': streams, 'scheduled': scheduled}
    return render(request, 'live.html', context)


@owner_required
@owner_required
def publish_episode(request):
    """CrÃ©er ou Ã©diter un Ã©pisode"""
    if request.method == 'POST':
        try:
            title = (request.POST.get('title') or '').strip()
            description = (request.POST.get('description') or '').strip()
            episode_type = request.POST.get('episode_type', 'podcast')
            if episode_type not in ('podcast', 'video'):
                episode_type = 'podcast'
            category_id = request.POST.get('category')
            audio_url = (request.POST.get('audio_url') or '').strip()
            video_url = (request.POST.get('video_url') or '').strip()
            thumbnail = (request.POST.get('thumbnail') or '').strip()
            duration = (request.POST.get('duration') or '').strip()
            cover_color = request.POST.get('cover_color', '#00261b') or '#00261b'

            if not title or not description:
                raise ValueError('Le titre et la description sont obligatoires.')
            if episode_type == 'podcast' and not audio_url:
                raise ValueError('Pour un podcast, renseignez une URL audio (fichier MP3 ou hÃ©bergeur).')
            if episode_type == 'video' and not video_url:
                raise ValueError('Pour une vidÃ©o, renseignez une URL (YouTube, lien direct, etc.).')

            category = Category.objects.get(id=category_id) if category_id else None

            episode = Episode(
                title=title,
                description=description,
                episode_type=episode_type,
                category=category,
                audio_url=audio_url,
                video_url=video_url,
                thumbnail=thumbnail,
                duration=duration,
                cover_color=cover_color,
                is_published=True,
            )
            episode.save()

            if episode.episode_type == 'video':
                return redirect('video_detail', pk=episode.id)
            return redirect('podcast_detail', pk=episode.id)
        except Exception as e:
            context = {'error': str(e), 'categories': Category.objects.all()}
            return render(request, 'publish_episode.html', context)

    categories = Category.objects.all()
    context = {'categories': categories}
    return render(request, 'publish_episode.html', context)


def _parse_post_or_json(request):
    """Return a dict from JSON body or form POST."""
    ct = (request.META.get('CONTENT_TYPE') or '').lower()
    if 'application/json' in ct and request.body:
        try:
            return json.loads(request.body.decode('utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}
    return request.POST


@owner_required
def manage_live_streams(request):
    """GÃ©rer les Live Streams"""
    if request.method == 'POST':
        try:
            data = _parse_post_or_json(request)
            title = (data.get('title') or '').strip()
            description = (data.get('description') or '').strip()
            platform = (data.get('platform') or '').strip()
            stream_url = (data.get('stream_url') or '').strip()
            embed_url = (data.get('embed_url') or '').strip()
            status = (data.get('status') or 'scheduled').strip()

            if not title:
                return JsonResponse({'success': False, 'error': 'Le titre est obligatoire.'})
            if not platform:
                return JsonResponse({'success': False, 'error': 'Choisissez une plateforme.'})

            live_stream = LiveStream(
                title=title,
                description=description,
                platform=platform,
                stream_url=stream_url,
                embed_url=embed_url,
                status=status,
            )
            live_stream.save()

            return JsonResponse({'success': True, 'message': 'Live Stream crÃ©Ã© avec succÃ¨s'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})

    live_streams = LiveStream.objects.all()
    context = {
        'live_streams': live_streams,
        'platforms': LiveStream._meta.get_field('platform').choices,
        'statuses': LiveStream._meta.get_field('status').choices,
    }
    return render(request, 'manage_live_streams.html', context)


def _parse_bool(value):
    return str(value).lower() in ('true', '1', 'yes', 'on', 'checked')


MAX_PHOTO_SIZE = 5 * 1024 * 1024  # 5 Mo
ALLOWED_PHOTO_TYPES = ('image/jpeg', 'image/png', 'image/webp', 'image/gif')


def _validate_photo(photo):
    # Le Content-Type est fourni par le client et n'est qu'un premier filtre :
    # on vérifie ensuite les octets réels du fichier (Pillow) pour éviter
    # qu'un fichier arbitraire renommé/mislabellé soit accepté comme image.
    if photo.size > MAX_PHOTO_SIZE or (photo.content_type or '') not in ALLOWED_PHOTO_TYPES:
        return False
    try:
        from PIL import Image
        photo.seek(0)
        with Image.open(photo) as img:
            img.verify()
    except Exception:
        return False
    finally:
        photo.seek(0)
    return True


@never_cache
def register(request):
    if request.user.is_authenticated:
        return redirect('home')

    error_message = None
    if request.method == 'POST':
        first_name = _sanitize_header(request.POST.get('first_name', ''))
        email = _sanitize_header(request.POST.get('email', '')).lower()
        password = request.POST.get('password', '')
        password_confirm = request.POST.get('password_confirm', '')

        if not first_name or not email or not password:
            error_message = "Veuillez remplir tous les champs obligatoires."
        elif password != password_confirm:
            error_message = "Les mots de passe ne correspondent pas."
        elif User.objects.filter(email__iexact=email).exists():
            error_message = "Un compte existe déjà avec cet email."
        else:
            try:
                validate_password(password)
            except ValidationError as e:
                error_message = " ".join(e.messages)

            if not error_message:
                try:
                    user = User.objects.create_user(
                        username=email,
                        email=email,
                        first_name=first_name,
                        password=password,
                    )
                except IntegrityError:
                    error_message = "Un compte existe déjà avec cet email."
                else:
                    Subscription.objects.update_or_create(
                        email=email,
                        defaults={
                            'first_name': first_name,
                            'is_active': True,
                        },
                    )
                    login(request, user)
                    return redirect('home')

    return render(request, 'register.html', {'error_message': error_message, 'form_data': request.POST})


LOGIN_MAX_ATTEMPTS = 8
LOGIN_LOCKOUT_SECONDS = 15 * 60


def _client_ip(request):
    # X-Real-IP est fixé par Caddy à partir de sa propre vue de la connexion
    # entrante (voir Caddyfile: header_up X-Real-IP {remote_host}) et écrase
    # toute valeur envoyée par le client : il n'est pas falsifiable, contrairement
    # à X-Forwarded-For qui est une liste que le client peut préremplir pour
    # obtenir une IP différente à chaque requête et contourner le verrouillage
    # anti-bruteforce basé sur l'IP.
    real_ip = request.META.get('HTTP_X_REAL_IP')
    if real_ip:
        return real_ip.strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


@never_cache
def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    error = None
    if request.method == 'POST':
        cache_key = f'login_attempts:{_client_ip(request)}'
        attempts = cache.get(cache_key, 0)
        if attempts >= LOGIN_MAX_ATTEMPTS:
            error = "Trop de tentatives. Réessayez dans quelques minutes."
            return render(request, 'login.html', {'error': error, 'next': request.GET.get('next', '')})

        email = _sanitize_header(request.POST.get('email', '')).lower()
        password = request.POST.get('password', '')
        user = authenticate(request, username=email, password=password)
        if user is not None:
            cache.delete(cache_key)
            login(request, user)
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect('home')
        cache.set(cache_key, attempts + 1, LOGIN_LOCKOUT_SECONDS)
        error = "Email ou mot de passe incorrect."

    return render(request, 'login.html', {'error': error, 'next': request.GET.get('next', '')})


@never_cache
def logout_view(request):
    logout(request)
    response = redirect('home')
    # Purge le cache/stockage du navigateur pour cette origine afin qu'aucune
    # page ou requête mise en cache ne puisse encore refléter l'état connecté.
    response['Clear-Site-Data'] = '"cache", "cookies", "storage"'
    return response


@never_cache
def account(request):
    if not request.user.is_authenticated:
        return redirect('login')

    sub, _ = Subscription.objects.get_or_create(
        email=request.user.email,
        defaults={
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
        },
    )

    saved = False
    error = None
    if request.method == 'POST':
        photo = request.FILES.get('photo')
        if photo and not _validate_photo(photo):
            error = "La photo doit être une image (JPEG/PNG/WEBP) de moins de 5 Mo."
        else:
            sub.notify_podcasts = _parse_bool(request.POST.get('notify_podcasts'))
            sub.notify_live = _parse_bool(request.POST.get('notify_live'))
            sub.notify_videos = _parse_bool(request.POST.get('notify_videos'))
            sub.is_active = True
            if photo:
                sub.photo = photo
            sub.save()
            saved = True

    return render(request, 'account.html', {'subscription': sub, 'saved': saved, 'error': error})


def about(request):
    return render(request, 'about.html')


def _sanitize_header(value: str, max_len: int = 200) -> str:
    """Supprime les retours à la ligne pour prévenir l'injection d'en-têtes email."""
    import re
    return re.sub(r'[\r\n\t]', ' ', str(value or '')).strip()[:max_len]


def contact(request):
    """Traiter les demandes de contact"""
    success = False
    error = None

    if request.method == 'POST':
        try:
            if request.user.is_authenticated:
                first_name = request.user.first_name
                last_name = request.user.last_name
                email = request.user.email
            else:
                first_name = _sanitize_header(request.POST.get('first_name', ''))
                last_name  = _sanitize_header(request.POST.get('last_name', ''))
                email      = _sanitize_header(request.POST.get('email', ''))
            subject      = _sanitize_header(request.POST.get('subject', 'Question générale'))
            message_text = request.POST.get('message', '')[:5000]

            if not email or not message_text:
                error = "Veuillez remplir tous les champs obligatoires"
            else:
                full_name = f"{first_name} {last_name}".strip()

                ContactMessage.objects.create(
                    name=full_name,
                    email=email,
                    subject=subject,
                    message=message_text,
                )

                try:
                    send_mail(
                        f'Nouveau message de contact: {subject}',
                        f'De: {full_name} ({email})\n\n{message_text}',
                        settings.DEFAULT_FROM_EMAIL,
                        [settings.ADMINS[0][1]] if settings.ADMINS else ['admin@safeplace.com'],
                        fail_silently=True
                    )
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).warning("Erreur envoi email: %s", str(e))

                try:
                    send_mail(
                        'Votre message a Ã©tÃ© reÃ§u',
                        f'Bonjour {first_name},\n\nMerci de nous avoir contactÃ©. Nous vous rÃ©pondrons dans les plus brefs dÃ©lais.\n\nThe SafePlace by K',
                        settings.DEFAULT_FROM_EMAIL,
                        [email],
                        fail_silently=True
                    )
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).warning("Erreur envoi email confirmation: %s", str(e))

                success = True
        except Exception as e:
            error = f"Erreur lors de l'envoi du message: {str(e)}"

    context = {'success': success, 'error': error}
    return render(request, 'contact.html', context)


def access_denied(request):
    """Page d'accÃ¨s refusÃ©"""
    return render(request, 'access_denied.html', status=403)


def download_episode(request, pk):
    episode = get_object_or_404(Episode, pk=pk, is_published=True)

    # Fichier local uploade (video ou audio) -> on le sert directement
    if episode.video_file:
        try:
            from django.http import FileResponse
            f = episode.video_file.open('rb')
            filename = os.path.basename(episode.video_file.name)
            return FileResponse(f, as_attachment=True, filename=filename)
        except (FileNotFoundError, OSError):
            pass  # fichier absent, on tombe sur la redirection URL en dessous

    # URL externe -> redirection
    if episode.episode_type == 'podcast':
        source_url = (episode.audio_url or '').strip()
    else:
        source_url = (episode.video_url or '').strip()

    if not source_url:
        detail_url = 'video_detail' if episode.episode_type == 'video' else 'podcast_detail'
        return redirect(detail_url, pk=episode.pk)

    # Redirection simple : les en-têtes Content-Type/Content-Disposition posés
    # ici ne s'appliqueraient qu'à cette réponse 302, jamais à la requête que
    # le navigateur refait ensuite vers source_url — impossible de forcer un
    # téléchargement "joli nom de fichier" sans proxyfier le fichier distant.
    return redirect(source_url)


def loading(request):
    return render(request, 'loading.html')


@owner_required
def studio_live(request):
    """Studio de diffusion en direct — accessible au propriétaire uniquement."""
    from .models import MultiStreamConfig
    cfg, _ = MultiStreamConfig.objects.get_or_create(pk=1, defaults={'title': 'Studio SafePlace'})
    return render(request, 'studio.html', {'stream_config': cfg})


@require_http_methods(['POST'])
def add_comment(request, pk):
    """Ajouter un commentaire a un episode (podcast ou video). Necessite d'etre connecte."""
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'error': 'Connectez-vous pour commenter.'}, status=401)

    episode = get_object_or_404(Episode, pk=pk, is_published=True)

    author_name = request.user.get_full_name() or request.user.username
    author_email = request.user.email
    content = (request.POST.get('content') or '').strip()

    if not content:
        return JsonResponse({'success': False, 'error': 'Le commentaire est obligatoire.'}, status=400)

    if len(content) > 2000:
        return JsonResponse({'success': False, 'error': 'Le commentaire ne peut pas depasser 2000 caracteres.'}, status=400)

    comment = Comment.objects.create(
        episode=episode,
        user=request.user,
        author_name=author_name,
        author_email=author_email,
        content=content,
    )

    return JsonResponse({
        'success': True,
        'comment': {
            'id': comment.id,
            'author_name': comment.author_name,
            'content': comment.content,
            'created_at': comment.created_at.strftime('%d %B %Y'),
        }
    }, status=201)


@require_http_methods(['POST'])
def toggle_like(request, pk):
    """Aimer / ne plus aimer un épisode. Nécessite d'être connecté."""
    if not request.user.is_authenticated:
        return JsonResponse({'success': False, 'error': 'Connectez-vous pour aimer ce contenu.'}, status=401)

    episode = get_object_or_404(Episode, pk=pk, is_published=True)
    like, created = Like.objects.get_or_create(user=request.user, episode=episode)
    if not created:
        like.delete()
        liked = False
    else:
        liked = True

    return JsonResponse({
        'success': True,
        'liked': liked,
        'likes_count': episode.likes.count(),
    })


def evenements(request):
    from django.utils import timezone
    filter_type = request.GET.get('type', '').strip()
    valid_types = [t[0] for t in Event.TYPE_CHOICES]
    if filter_type not in valid_types:
        filter_type = ''

    try:
        now = timezone.now()
        qs = Event.objects.filter(is_published=True)
        if filter_type:
            qs = qs.filter(event_type=filter_type)

        upcoming_events = list(qs.filter(event_date__gte=now).order_by('event_date'))
        past_events     = list(qs.filter(event_date__lt=now).order_by('-event_date')[:12])

        all_qs         = Event.objects.filter(is_published=True)
        upcoming_count = all_qs.filter(event_date__gte=now).count()
        total_count    = all_qs.count()

        featured = all_qs.filter(is_featured=True, event_date__gte=now).first()
        if not featured and upcoming_events:
            featured = upcoming_events[0]

    except (OperationalError, ProgrammingError) as e:
        logger.error('evenements: DB error: %s', e)
        upcoming_events = []
        past_events     = []
        featured        = None
        upcoming_count  = 0
        total_count     = 0

    context = {
        'upcoming_events': upcoming_events,
        'past_events':     past_events,
        'featured':        featured,
        'upcoming_count':  upcoming_count,
        'total_count':     total_count,
        'filter_type':     filter_type,
    }
    return render(request, 'evenements.html', context)


def don(request):
    return render(request, 'don.html')
