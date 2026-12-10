from django.core.validators import RegexValidator


validate_username = RegexValidator(
    r"^[A-Za-z0-9._-]{3,30}$", "3-30 characters: letters, digits, dot, underscore or hyphen."
)
