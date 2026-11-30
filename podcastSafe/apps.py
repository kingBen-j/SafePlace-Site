from django.apps import AppConfig


class PodcastsafeConfig(AppConfig):
    name = 'podcastSafe'

    def ready(self):
        from . import signals  # noqa: F401
