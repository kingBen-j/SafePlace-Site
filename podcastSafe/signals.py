from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Episode


@receiver(post_save, sender=Episode)
def notify_on_new_episode(sender, instance, created, **kwargs):
    """Déclenche l'envoi des notifications par email lors de la publication d'un épisode."""
    if created and instance.is_published:
        from .tasks import notify_subscribers_new_episode
        notify_subscribers_new_episode.delay(instance.pk)
