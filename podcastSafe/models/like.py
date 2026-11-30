from django.conf import settings
from django.db import models
from .episode import Episode


class Like(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='likes')
    episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} ♥ {self.episode.title[:40]}"

    class Meta:
        unique_together = ('user', 'episode')
        verbose_name = "Like"
        verbose_name_plural = "Likes"
