import re

import django.db.models.functions.text
from django.db import migrations, models

import user.validators


def fill_usernames(apps, schema_editor):
    User = apps.get_model("user", "User")
    taken = set()
    for account in User.objects.order_by("pk"):
        base = re.sub(r"[^A-Za-z0-9._-]", "", account.email.split("@")[0])[:26].ljust(3, "0")
        username, counter = base, 2
        while username.lower() in taken:
            username = f"{base}{counter}"
            counter += 1
        taken.add(username.lower())
        account.username = username
        account.save(update_fields=["username"])


class Migration(migrations.Migration):

    dependencies = [
        ("user", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="username",
            field=models.CharField(default="", max_length=30, validators=[user.validators.validate_username]),
            preserve_default=False,
        ),
        migrations.RunPython(fill_usernames, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("username"), name="unique_username_case_insensitive"
            ),
        ),
    ]
