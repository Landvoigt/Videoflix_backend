"""Who may see a private film or series: staff, the allowed users and members of the allowed groups."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db.models import Prefetch, Q


def sees_everything(user):
    return user.is_authenticated and user.is_staff


def group_ids(user):
    """The user's group ids, loaded once per request."""
    if not hasattr(user, "_group_ids"):
        user._group_ids = frozenset(user.groups.values_list("id", flat=True))
    return user._group_ids


def shared_with(model, user, path=""):
    """Q for rows of `model` (reached via `path`, e.g. "series__") that are public or shared with the user."""
    public = Q(**{f"{path}private": False})
    if not user.is_authenticated:
        return public
    name = model._meta.concrete_model._meta.model_name
    by_user = model.users.through.objects.filter(user=user).values(f"{name}_id")
    by_group = model.groups.through.objects.filter(group__user=user).values(f"{name}_id")
    return public | Q(**{f"{path}pk__in": by_user}) | Q(**{f"{path}pk__in": by_group})


def access_prefetch():
    """Loads who a private item is shared with in two small queries (ids only)."""
    return (
        Prefetch("users", queryset=get_user_model().objects.only("id")),
        Prefetch("groups", queryset=Group.objects.only("id")),
    )


def access_of(obj):
    """Stored next to cached list items: None for public items, otherwise who may see them."""
    if not obj.private:
        return None
    return {
        "users": [user.pk for user in obj.users.all()],
        "groups": [group.pk for group in obj.groups.all()],
    }


def may_see(access, user):
    if access is None or sees_everything(user):
        return True
    return user.pk in access["users"] or not group_ids(user).isdisjoint(access["groups"])


def visible_items(items, user):
    """Filters cached list items for one user and drops the internal access info."""
    return [
        {key: value for key, value in item.items() if key != "_access"}
        for item in items
        if may_see(item["_access"], user)
    ]
