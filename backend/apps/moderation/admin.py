from django.contrib import admin

from .models import Report
from .services import ReportTargetNotFound, review_report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "target_type",
        "target_label",
        "reason",
        "status",
        "reporter",
        "created_at",
        "reviewed_by",
        "reviewed_at",
    )
    list_filter = ("status", "target_type", "reason", "created_at")
    search_fields = (
        "target_label",
        "details",
        "reporter__username",
        "target_user__username",
        "target_clan__name",
    )
    readonly_fields = (
        "reporter",
        "target_type",
        "target_user",
        "target_clan",
        "target_label",
        "target_snapshot",
        "reason",
        "details",
        "created_at",
        "updated_at",
        "reviewed_by",
        "reviewed_at",
    )
    fields = readonly_fields + ("status", "resolution_note")
    date_hierarchy = "created_at"
    list_per_page = 50
    actions = ("mark_in_review", "mark_resolved", "mark_rejected")

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        report, _ = review_report(
            obj.pk,
            moderator=request.user,
            status=obj.status,
            resolution_note=obj.resolution_note,
        )
        for field in ("status", "resolution_note", "reviewed_by", "reviewed_at"):
            setattr(obj, field, getattr(report, field))

    @admin.action(description="Взять в работу")
    def mark_in_review(self, request, queryset):
        self._apply_status(request, queryset, Report.Status.IN_REVIEW)

    @admin.action(description="Отметить решённой")
    def mark_resolved(self, request, queryset):
        self._apply_status(request, queryset, Report.Status.RESOLVED)

    @admin.action(description="Отклонить")
    def mark_rejected(self, request, queryset):
        self._apply_status(request, queryset, Report.Status.REJECTED)

    def _apply_status(self, request, queryset, target_status):
        changed = 0
        for report_id in queryset.values_list("pk", flat=True):
            try:
                _, updated = review_report(
                    report_id,
                    moderator=request.user,
                    status=target_status,
                )
            except ReportTargetNotFound:
                continue
            changed += int(updated)
        self.message_user(request, f"Обновлено жалоб: {changed}")
