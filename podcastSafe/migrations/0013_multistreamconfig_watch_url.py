from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('podcastSafe', '0012_episode_thumbnail'),
    ]

    operations = [
        migrations.AddField(
            model_name='multistreamconfig',
            name='watch_url',
            field=models.URLField(
                blank=True,
                help_text='Lien public de visionnage (ex: https://youtube.com/watch?v=… ou https://youtube.com/@chaine/live)',
                max_length=600,
            ),
        ),
    ]
