from django.contrib import admin, messages
from django.contrib.admin.options import ActionLocation
from django.utils.html import format_html


AUDIT_FIELDS = ("created_at", "created_by", "updated_at", "updated_by")


class BaseAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), *AUDIT_FIELDS)

    def get_list_display(self, request):
        return (*super().get_list_display(request), "active")

    def get_list_filter(self, request):
        return ("active", *super().get_list_filter(request))

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            (name, {**options, "fields": [f for f in options["fields"] if f not in (*AUDIT_FIELDS, "active")]})
            for name, options in super().get_fieldsets(request, obj)
        ]
        name, options = fieldsets[0]
        fieldsets[0] = (name, {**options, "fields": ["active", *options["fields"]]})
        return [*fieldsets, ("History", {"fields": AUDIT_FIELDS, "classes": ("collapse",)})]

    def get_actions(self, request, action_location=ActionLocation.CHANGE_LIST):
        actions = super().get_actions(request, action_location)
        if action_location == ActionLocation.CHANGE_LIST:
            for name in ("activate", "deactivate"):
                actions[name] = self.get_action(name)
        return actions

    @admin.action(description="Activate selected")
    def activate(self, request, queryset):
        self._set_active(request, queryset, True)

    @admin.action(description="Deactivate selected (hidden from the frontend)")
    def deactivate(self, request, queryset):
        self._set_active(request, queryset, False)

    def _set_active(self, request, queryset, active):
        changed = 0
        for obj in queryset.filter(active=not active):
            obj.active = active
            obj.save(update_fields=["active"])
            changed += 1
        state = "activated" if active else "deactivated"
        self.message_user(request, f"{changed} item(s) {state}.", messages.SUCCESS)


admin.site.site_header = "Liamov administration"
admin.site.site_title = "Liamov admin"
admin.site.index_title = "Films, series and users"


def image_preview(image, height=48):
    """Small picture of an uploaded image for list and form pages."""
    if not image:
        return "–"
    return format_html('<img src="{}" alt="" style="height:{}px;width:auto;border-radius:4px;display:block">', image.url, height)


def duration_text(value):
    """timedelta or seconds as h:mm:ss (m:ss under an hour)."""
    if value is None:
        return "–"
    seconds = int(value if isinstance(value, (int, float)) else value.total_seconds())
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"
