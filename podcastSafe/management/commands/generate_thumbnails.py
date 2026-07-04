"""Génère les miniatures manquantes des épisodes vidéo (fichiers locaux).

Usage : python manage.py generate_thumbnails [--force]
"""
from django.core.management.base import BaseCommand

from podcastSafe.api_views import generate_video_thumbnail
from podcastSafe.models import Episode


class Command(BaseCommand):
    help = "Génère avec ffmpeg les miniatures manquantes des épisodes ayant un fichier vidéo local."

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true',
                            help='Régénérer aussi les miniatures existantes')

    def handle(self, *args, **options):
        qs = Episode.objects.exclude(video_file='').exclude(video_file__isnull=True)
        done = skipped = failed = 0
        for episode in qs:
            if options['force'] and episode.thumbnail:
                episode.thumbnail = ''
                episode.save(update_fields=['thumbnail'])
            if episode.thumbnail:
                skipped += 1
                continue
            if generate_video_thumbnail(episode.id):
                done += 1
                self.stdout.write(self.style.SUCCESS(f'[OK] ep={episode.id} "{episode.title}"'))
            else:
                failed += 1
                self.stdout.write(self.style.WARNING(f'[ECHEC] ep={episode.id} "{episode.title}"'))
        self.stdout.write(f'{done} générée(s), {skipped} déjà présente(s), {failed} échec(s).')
