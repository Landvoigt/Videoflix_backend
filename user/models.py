import re

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from core.models import BaseModel

from .validators import validate_username


class UserManager(BaseUserManager):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return (email or "").strip().lower()

    def get_by_natural_key(self, email):
        return self.get(email=self.normalize_email(email))

    def find_by_login(self, login):
        login = (login or "").strip()
        if "@" in login:
            return self.filter(email=self.normalize_email(login)).first()
        return self.filter(username__iexact=login).first()

    def username_is_taken(self, username, exclude=None):
        return self.filter(username__iexact=username).exclude(pk=getattr(exclude, "pk", None)).exists()

    def _unique_username_from(self, email):
        base = re.sub(r"[^A-Za-z0-9._-]", "", email.split("@")[0])[:26].ljust(3, "0")
        username, counter = base, 2
        while self.username_is_taken(username):
            username = f"{base}{counter}"
            counter += 1
        return username

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        extra_fields.setdefault("username", self._unique_username_from(email))
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("email_verified_at", timezone.now())
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("A superuser needs is_staff=True and is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(BaseModel, AbstractUser):
    username = models.CharField(max_length=30, validators=[validate_username])
    date_joined = None
    active = None
    email = models.EmailField("email address", unique=True)
    email_verified_at = models.DateTimeField(null=True, blank=True, editable=False)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("username"), name="unique_username_case_insensitive"),
        ]

    def __str__(self):
        return self.email

    @property
    def is_email_verified(self) -> bool:
        return self.email_verified_at is not None

    def verify_email(self):
        self.email_verified_at = timezone.now()
        self.is_active = True
        self.save(update_fields=["email_verified_at", "is_active"])

    def save(self, *args, **kwargs):
        self.email = UserManager.normalize_email(self.email)
        super().save(*args, **kwargs)
