from django.contrib.auth.backends import ModelBackend

from .models import User


class EmailOrUsernameBackend(ModelBackend):
    """Lets the admin login (and django.contrib.auth.authenticate) accept an email address or a username."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        login = username or kwargs.get(User.USERNAME_FIELD)
        if login is None or password is None:
            return None
        user = User.objects.find_by_login(login)
        if user is None:
            User().set_password(password)  # same hashing time as for real users, so no timing leak
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
