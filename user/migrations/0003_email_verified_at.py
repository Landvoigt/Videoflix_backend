from django.db import migrations, models
from django.db.models import F


def mark_active_users_verified(apps, schema_editor):
    apps.get_model("user", "User").objects.filter(is_active=True).update(email_verified_at=F("created_at"))


class Migration(migrations.Migration):

    dependencies = [
        ("user", "0002_username"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="email_verified_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunPython(mark_active_users_verified, migrations.RunPython.noop),
    ]
