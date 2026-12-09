from dataclasses import dataclass, field
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from videoflix.mail import queue_email


@dataclass(frozen=True)
class ContactRequest:
    first_name: str
    last_name: str
    email: str
    message: str
    company: str = ""
    received_at: datetime = field(default_factory=timezone.now)

    @property
    def name(self):
        return " ".join(f"{self.first_name} {self.last_name}".split())

    @property
    def subject(self):
        return f"Videoflix contact request from {self.name}"

    @property
    def body(self):
        return "\n".join([
            f"Date: {self.received_at:%Y-%m-%d %H:%M} UTC",
            f"Name: {self.name}",
            f"Company: {self.company or '-'}",
            f"Email: {self.email}",
            "",
            self.message,
        ])

    def send(self):
        queue_email(
            subject=self.subject,
            text_body=self.body,
            recipients=settings.CONTACT_RECIPIENTS,
            reply_to=[self.email],
        )
