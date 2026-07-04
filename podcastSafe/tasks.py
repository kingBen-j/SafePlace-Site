import logging

from celery import shared_task
from django.core.mail import send_mass_mail, mail_admins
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
def send_new_episode_notifications():
    """
    Envoyer une notification pour les nouveaux épisodes
    """
    today = timezone.now().date()
    today_episodes = Episode.objects.filter(
        is_published=True,
        created_at__date=today
    )

    if not today_episodes.exists():
        return "No new episodes today"

    # TODO: implémenter l'envoi d'emails aux abonnés si nécessaire.
    return f"Notifications planned for {today_episodes.count()} episodes"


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
