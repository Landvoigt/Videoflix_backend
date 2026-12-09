import logging
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from .models import User


logger = logging.getLogger(__name__)

UNVERIFIED_ACCOUNT_DAYS = 7


def flush_expired_tokens():
    call_command("flushexpiredtokens")


def delete_unverified_accounts():
    cutoff = timezone.now() - timedelta(days=UNVERIFIED_ACCOUNT_DAYS)
    deleted, _ = User.objects.filter(
        is_active=False, is_staff=False, last_login__isnull=True, date_joined__lt=cutoff
    ).delete()
    logger.info("Deleted %s unverified account(s)", deleted)
