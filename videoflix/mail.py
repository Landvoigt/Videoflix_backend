import django_rq
from django.conf import settings
from django.core.mail import EmailMultiAlternatives


def send_email(subject, text_body, recipients, html_body=None, reply_to=None):
    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
        reply_to=reply_to,
    )
    if html_body:
        message.attach_alternative(html_body, "text/html")
    message.send()


def queue_email(**kwargs):
    """Send an email from the background worker so requests never wait for SMTP."""
    django_rq.enqueue(send_email, **kwargs)
