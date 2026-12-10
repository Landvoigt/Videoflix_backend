import django.core.validators
from django.db import migrations, models

import video.images

IMAGE_VALIDATOR = django.core.validators.FileExtensionValidator(["jpg", "jpeg", "png", "webp"])


def mark_existing_as_generated(apps, schema_editor):
    apps.get_model("video", "Video").objects.exclude(thumbnail="").update(thumbnail_generated=True)


class Migration(migrations.Migration):

    dependencies = [
        ("video", "0003_series_and_episodes"),
    ]

    operations = [
        migrations.RenameField(model_name="series", old_name="poster", new_name="thumbnail"),
        migrations.RenameField(model_name="video", old_name="poster", new_name="thumbnail"),
        migrations.AlterField(
            model_name="series",
            name="thumbnail",
            field=models.ImageField(
                blank=True, help_text="Leave empty to use the thumbnail of the first episode.",
                upload_to="thumbnails/series", validators=[IMAGE_VALIDATOR, video.images.validate_image_content],
            ),
        ),
        migrations.AlterField(
            model_name="video",
            name="thumbnail",
            field=models.ImageField(
                blank=True, help_text="Leave empty to use a frame from the video.",
                upload_to="thumbnails/videos", validators=[IMAGE_VALIDATOR, video.images.validate_image_content],
            ),
        ),
        migrations.AddField(
            model_name="video",
            name="thumbnail_generated",
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.RunPython(mark_existing_as_generated, migrations.RunPython.noop),
    ]
