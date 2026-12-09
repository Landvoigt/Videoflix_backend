# Recurring jobs. Start the scheduler next to the worker:
#   python manage.py rqcron videoflix.cron
from rq import cron

from user.tasks import delete_unverified_accounts, flush_expired_tokens

cron.register(flush_expired_tokens, queue_name="default", cron="0 3 * * *")
cron.register(delete_unverified_accounts, queue_name="default", cron="15 3 * * *")
