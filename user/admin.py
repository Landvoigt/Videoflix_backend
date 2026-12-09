from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm as BaseUserChangeForm

from .models import Profile, User, WatchlistEntry, WatchProgress


class UserCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("email",)


class UserChangeForm(BaseUserChangeForm):
    class Meta(BaseUserChangeForm.Meta):
        model = User
        fields = "__all__"


class ProfileInline(admin.TabularInline):
    model = Profile
    extra = 0
    fields = ("name", "avatar_id", "language", "created_at")
    readonly_fields = ("created_at",)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    inlines = [ProfileInline]

    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "is_active", "is_staff", "date_joined", "last_login")
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("email", "first_name", "last_name")
    readonly_fields = ("last_login", "date_joined")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "usable_password", "password1", "password2")}),
    )


class WatchlistEntryInline(admin.TabularInline):
    model = WatchlistEntry
    extra = 0
    autocomplete_fields = ("video",)
    readonly_fields = ("added_at",)


class WatchProgressInline(admin.TabularInline):
    model = WatchProgress
    extra = 0
    fields = ("video", "position", "completed", "updated_at")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "avatar_id", "language", "created_at")
    list_select_related = ("user",)
    search_fields = ("name", "user__email")
    readonly_fields = ("created_at",)
    autocomplete_fields = ("user",)
    inlines = [WatchlistEntryInline, WatchProgressInline]
