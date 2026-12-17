from django.conf import settings
from django.db import models
from django.db.models import Q


class Report(models.Model):
    class TargetType(models.TextChoices):
        USER = "user", "Пользователь"
        CLAN = "clan", "Клан"

    class Reason(models.TextChoices):
        CHEATING = "cheating", "Читерство / скрипты"
        TOXIC = "toxic", "Токсичность / оскорбления"
        SCAM = "scam", "Скам / мошенничество"
        SPAM = "spam", "Спам / реклама"
        FAKE = "fake", "Фейковый профиль / клан"
        OFFENSIVE = "offensive", "Оскорбительный контент"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает проверки"
        IN_REVIEW = "in_review", "На проверке"
        RESOLVED = "resolved", "Решено"
        REJECTED = "rejected", "Отклонено"

    ACTIVE_STATUSES = (Status.PENDING, Status.IN_REVIEW)
    TERMINAL_STATUSES = (Status.RESOLVED, Status.REJECTED)

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reports_created",
    )
    target_type = models.CharField(
        max_length=16,
        choices=TargetType.choices,
        db_index=True,
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_about",
    )
    target_clan = models.ForeignKey(
        "clans.Clan",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_about",
    )
    target_label = models.CharField(max_length=150, blank=True, default="")
    target_snapshot = models.JSONField(default=dict, blank=True)

    reason = models.CharField(max_length=24, choices=Reason.choices, db_index=True)
    details = models.TextField(max_length=1000, blank=True, default="")
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    resolution_note = models.TextField(max_length=1000, blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(target_clan__isnull=True)
                    | Q(target_type="clan", target_user__isnull=True)
                )
                & (
                    Q(target_user__isnull=True)
                    | Q(target_type="user", target_clan__isnull=True)
                ),
                name="report_target_matches_type",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_user"],
                condition=Q(
                    target_user__isnull=False,
                    status__in=["pending", "in_review"],
                ),
                name="uniq_active_user_report_per_reporter",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_clan"],
                condition=Q(
                    target_clan__isnull=False,
                    status__in=["pending", "in_review"],
                ),
                name="uniq_active_clan_report_per_reporter",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="report_status_created_idx"),
            models.Index(fields=["target_type", "status"], name="report_type_status_idx"),
        ]

    def __str__(self):
        target = self.target_label or self.get_target_type_display()
        return f"Report #{self.pk}: {self.reporter_id} -> {target} ({self.status})"
