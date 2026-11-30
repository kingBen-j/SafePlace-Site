import logging

from celery import shared_task
from django.core.mail import send_mass_mail, mail_admins, send_mail
from django.core.management import call_command
from django.utils import timezone
from datetime import timedelta
from .models import Episode, LiveStream

logger = logging.getLogger(__name__)


@shared_task
def update_live_stream_status():
    """
    Mettre à jour le statut des live streams
    """
    now = timezone.now()

    scheduled_streams = LiveStream.objects.filter(
        status='scheduled',
        scheduled_at__lte=now
    )
    updated_count = scheduled_streams.update(status='live')
    return f"Updated {updated_count} streams"


@shared_task
def notify_subscribers_new_episode(episode_id):
    """
    Envoie un email à chaque abonné actif (préférence podcast/vidéo) quand
    un nouvel épisode est publié.
    """
    from django.conf import settings
    from django.urls import reverse
    from .models import Subscription

    try:
        episode = Episode.objects.get(pk=episode_id, is_published=True)
    except Episode.DoesNotExist:
        return "Episode not found or unpublished"

    pref_field = 'notify_podcasts' if episode.episode_type == 'podcast' else 'notify_videos'
    subscribers = Subscription.objects.filter(is_active=True, **{pref_field: True})

    if not subscribers.exists():
        return "No subscribers to notify"

    url_name = 'podcast_detail' if episode.episode_type == 'podcast' else 'video_detail'
    site_url = settings.SITE_URL.rstrip('/')
    episode_url = f"{site_url}{reverse(url_name, args=[episode.pk])}"
    kind = "podcast" if episode.episode_type == 'podcast' else "vidéo"

    subject = f"Nouveau {kind} : {episode.title}"
    sent = 0
    for sub in subscribers:
        message = (
            f"Bonjour {sub.first_name},\n\n"
            f"Un nouveau {kind} vient d'être publié sur The SafePlace by K :\n\n"
            f"{episode.title}\n{episode.description[:200]}\n\n"
            f"Écoutez/regardez-le ici : {episode_url}\n\n"
            f"— The SafePlace by K"
        )
        try:
            send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [sub.email], fail_silently=True)
            sent += 1
        except Exception as exc:
            logger.warning("Échec envoi notification à %s: %s", sub.email, exc)

    return f"Notified {sent} subscriber(s) for episode {episode_id}"


@shared_task
def send_daily_report():
    """
    Envoyer un rapport quotidien au propriétaire
    """
    from django.conf import settings

    today = timezone.now().date()
    new_episodes = Episode.objects.filter(created_at__date=today).count()

    message = f"""
    Rapport journalier - {today}

    Nouveaux épisodes: {new_episodes}
    """

    if settings.ADMINS:
        send_mass_mail(((
            'Rapport journalier SafePlace',
            message,
            settings.DEFAULT_FROM_EMAIL,
            [settings.ADMINS[0][1]],
        ),))

    return message


@shared_task(bind=True, max_retries=2, default_retry_delay=300)
def backup_database_task(self):
    """
    Sauvegarde automatique planifiée de la base de données (JSON, dumpdata).
    En cas d'échec : alerte les administrateurs par email puis relance
    l'exception pour que Celery marque la tâche en échec (visible en monitoring).
    """
    try:
        backup_path = call_command('backup_database')
        logger.info("Sauvegarde automatique réussie: %s", backup_path)
        return backup_path
    except Exception as exc:
        logger.error("Échec de la sauvegarde automatique: %s", exc)
        mail_admins(
            subject='[SafePlace] Échec de la sauvegarde automatique',
            message=(
                f"La tâche de sauvegarde automatique a échoué le {timezone.now():%Y-%m-%d %H:%M} UTC.\n\n"
                f"Erreur: {exc}"
            ),
            fail_silently=True,
        )
        raise
