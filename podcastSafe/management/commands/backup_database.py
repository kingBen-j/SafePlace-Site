"""
Commande de sauvegarde automatique de la base de données.

Exporte l'intégralité des données applicatives au format JSON (via `dumpdata`,
donc compatible SQLite comme PostgreSQL) et purge les sauvegardes les plus
anciennes au-delà du seuil de rétention configuré.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

logger = logging.getLogger(__name__)

# Tables techniques qu'il est inutile (et parfois risqué) de restaurer telles quelles.
DEFAULT_EXCLUDED_APPS = [
    'contenttypes',
    'auth.permission',
    'sessions.session',
    'admin.logentry',
]


class Command(BaseCommand):
    help = "Crée une sauvegarde JSON complète de la base de données et purge les anciennes sauvegardes."

    def add_arguments(self, parser):
        parser.add_argument(
            '--output-dir', default=None,
            help="Dossier de destination (défaut: settings.BACKUP_DIR).",
        )
        parser.add_argument(
            '--retention', type=int, default=None,
            help="Nombre de sauvegardes à conserver (défaut: settings.BACKUP_RETENTION_COUNT).",
        )

    def handle(self, *args, **options):
        output_dir = Path(
            options['output_dir']
            or getattr(settings, 'BACKUP_DIR', None)
            or (settings.BASE_DIR / 'backups')
        )
        retention = (
            options['retention']
            if options['retention'] is not None
            else getattr(settings, 'BACKUP_RETENTION_COUNT', 14)
        )

        output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = output_dir / f'backup_{timestamp}.json'

        try:
            # Fichier ouvert explicitement en UTF-8 : l'option --output de dumpdata
            # utilise l'encodage par défaut de la plateforme (cp1252 sur Windows),
            # ce qui casse les accents. On passe donc notre propre flux texte.
            with backup_path.open('w', encoding='utf-8') as f:
                call_command(
                    'dumpdata',
                    exclude=DEFAULT_EXCLUDED_APPS,
                    indent=2,
                    stdout=f,
                )
        except Exception as exc:
            backup_path.unlink(missing_ok=True)
            logger.error("Échec de la sauvegarde de la base de données: %s", exc)
            raise CommandError(f"Échec de la sauvegarde: {exc}") from exc

        if not backup_path.exists() or backup_path.stat().st_size == 0:
            backup_path.unlink(missing_ok=True)
            raise CommandError("La sauvegarde a produit un fichier vide ou manquant.")

        # Vérifie que le fichier généré est un JSON exploitable avant de le considérer valide.
        with backup_path.open('r', encoding='utf-8') as f:
            try:
                json.load(f)
            except json.JSONDecodeError as exc:
                backup_path.unlink(missing_ok=True)
                raise CommandError(f"La sauvegarde générée n'est pas un JSON valide: {exc}") from exc

        removed = self._rotate(output_dir, retention)

        self.stdout.write(self.style.SUCCESS(
            f"Sauvegarde créée: {backup_path} ({backup_path.stat().st_size} octets). "
            f"{removed} ancienne(s) sauvegarde(s) supprimée(s)."
        ))
        return str(backup_path)

    def _rotate(self, output_dir: Path, retention: int) -> int:
        """Supprime les sauvegardes excédentaires, en conservant les `retention` plus récentes."""
        if retention <= 0:
            return 0
        backups = sorted(
            output_dir.glob('backup_*.json'),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        to_remove = backups[retention:]
        for path in to_remove:
            path.unlink(missing_ok=True)
        return len(to_remove)
