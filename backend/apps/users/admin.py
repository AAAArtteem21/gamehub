from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import UserProfile, ProfileView, Notification, AppLog, OnboardingEvent
from .xp import add_xp

User = get_user_model()


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    fk_name = "user"
    extra = 0
    readonly_fields = ("referral_code", "created_at", "updated_at")
    fieldsets = (
        (None, {
            "fields": (
                "display_name",
                "handle",
                "avatar_url",
                "steam_id",
                "bio",
            )
        }),
        ("GameHub прогресс", {
            "fields": (
                "xp",
                "level",
                "boost_credits",
                "tags",
                "referral_code",
                "referred_by",
            )
        }),
        ("Служебное", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )


try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    inlines = [UserProfileInline]
    list_display = ("id", "username", "handle", "email", "is_staff", "is_active", "date_joined")
    list_filter = ("is_staff", "is_active", "is_superuser")
    search_fields = ("username", "email", "profile__handle")

    def handle(self, obj):
        profile = getattr(obj, "profile", None)
        return profile.handle if profile else None

    handle.short_description = "Handle"
    handle.admin_order_field = "profile__handle"


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "display_name",
        "handle",
        "level",
        "xp",
        "boost_credits",
        "referral_code",
        "referred_by",
        "steam_id",
        "updated_at",
    )
    list_filter = ("level",)
    search_fields = (
        "user__username",
        "display_name",
        "handle",
        "steam_id",
        "referral_code",
    )
    raw_id_fields = ("user", "referred_by")
    readonly_fields = ("referral_code", "created_at", "updated_at")
    actions = ("give_100_xp", "give_1_boost", "regenerate_referral_code")

    @admin.action(description="Выдать +100 XP")
    def give_100_xp(self, request, queryset):
        for p in queryset.select_related("user"):
            add_xp(p.user, 100, reason="admin")
        self.message_user(request, f"XP начислен: {queryset.count()} профилей")

    @admin.action(description="Выдать +1 boost")
    def give_1_boost(self, request, queryset):
        for p in queryset:
            p.boost_credits = (p.boost_credits or 0) + 1
            p.save(update_fields=["boost_credits"])
        self.message_user(request, f"Бусты выданы: {queryset.count()}")

    @admin.action(description="Сгенерировать referral_code заново")
    def regenerate_referral_code(self, request, queryset):
        for p in queryset:
            p.referral_code = None
            p.save()
        self.message_user(request, f"Коды обновлены: {queryset.count()}")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "kind", "title", "read", "created_at")
    list_filter = ("kind", "read", "created_at")
    search_fields = ("user__username", "title", "body")
    raw_id_fields = ("user",)
    readonly_fields = ("created_at",)
    actions = ("mark_read", "mark_unread")

    @admin.action(description="Пометить прочитанными")
    def mark_read(self, request, queryset):
        n = queryset.update(read=True)
        self.message_user(request, f"Прочитано: {n}")

    @admin.action(description="Пометить непрочитанными")
    def mark_unread(self, request, queryset):
        n = queryset.update(read=False)
        self.message_user(request, f"Непрочитано: {n}")


@admin.register(ProfileView)
class ProfileViewAdmin(admin.ModelAdmin):
    list_display = ("id", "viewer", "viewed_user", "viewed_at")
    list_filter = ("viewed_at",)
    search_fields = ("viewer__username", "viewed_user__username")
    raw_id_fields = ("viewer", "viewed_user")
    readonly_fields = ("viewed_at",)

@admin.register(AppLog)
class AppLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at", "level", "source", "status_code",
        "user", "ip", "method", "path_short", "msg_short",
    )
    list_filter = ("level", "source", "status_code", "method", "created_at")
    search_fields = ("message", "path", "ip", "user__username", "extra")
    readonly_fields = [f.name for f in AppLog._meta.fields]
    date_hierarchy = "created_at"
    list_per_page = 50
    ordering = ("-created_at",)

    @admin.display(description="path")
    def path_short(self, obj):
        return (obj.path or "")[:40]

    @admin.display(description="message")
    def msg_short(self, obj):
        return (obj.message or "")[:70]


@admin.register(OnboardingEvent)
class OnboardingEventAdmin(admin.ModelAdmin):
    list_display = ("id", "event_type", "created_at")
    list_filter = ("event_type", "created_at")
    search_fields = ("event_type",)
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
