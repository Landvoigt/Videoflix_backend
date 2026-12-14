from django.apps import AppConfig
from django.conf import settings


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        settings.FILE_UPLOAD_TEMP_DIR.mkdir(parents=True, exist_ok=True)
