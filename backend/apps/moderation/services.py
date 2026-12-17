from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.clans.models import Clan
from apps.users.display import user_public_name
from apps.users.models import Notification
from apps.users.services import notify

from .models import Report

MAX_REPORTS_PER_24H = 10


class ReportError(Exception):
    """Базовое исключение прикладных ошибок жалоб."""


class ReportValidationError(ReportError):
    pass


class ReportTargetNotFound(ReportError):
    pass


class ReportDuplicate(ReportError):
    pass


class ReportRateLimited(ReportError):
    pass


def _user_snapshot(target):
    profile = getattr(target, "profile", None)
    display_name = user_public_name(target)
    snapshot = {
        "user_id": target.id,
        "username": target.username,
        "display_name": display_name,
        "handle": getattr(profile, "handle", None) if profile else None,
    }
    return display_name[:150], snapshot


def _clan_snapshot(clan):
    game_label = dict(Clan.GAME_CHOICES).get(clan.game, clan.game)
    snapshot = {
        "clan_id": clan.id,
        "name": clan.name,
        "description": (clan.description or "")[:500],
        "game": clan.game,
        "game_label": game_label,
        "is_open": clan.is_open,
        "owner_id": clan.owner_id,
        "max_members": clan.max_members,
        "created_at": clan.created_at.isoformat() if clan.created_at else None,
    }
    return clan.name[:150], snapshot


def _active_report_exists(**filters):
    return Report.objects.filter(**filters).exists()


def create_report(*, reporter, target_type, target_id, reason, details=""):
    """
    Создаёт жалобу в одной транзакции.

    Блокируем строку автора жалобы, чтобы два параллельных запроса не обошли
    лимит жалоб за 24 часа. Уникальность активной жалобы дополнительно
    гарантируется частичными уникальными индексами в БД.
    """
    details = (details or "").strip()
    User = get_user_model()

    with transaction.atomic():
        User.objects.select_for_update().get(pk=reporter.pk)

        since = timezone.now() - timedelta(hours=24)
        recent = Report.objects.filter(
            reporter_id=reporter.pk,
            created_at__gte=since,
        ).count()
        if recent >= MAX_REPORTS_PER_24H:
            raise ReportRateLimited(
                "Слишком много жалоб за последние 24 часа. Попробуй позже."
            )

        if target_type == Report.TargetType.USER:
            try:
                target = User.objects.select_related("profile").get(
                    pk=target_id,
                    is_active=True,
                )
            except User.DoesNotExist:
                raise ReportTargetNotFound("Пользователь не найден")

            if target.pk == reporter.pk:
                raise ReportValidationError("Нельзя пожаловаться на самого себя")

            target_label, snapshot = _user_snapshot(target)
            target_user, target_clan = target, None
            duplicate_message = (
                "Ты уже отправлял жалобу на этого игрока. Она ещё на проверке."
            )
        elif target_type == Report.TargetType.CLAN:
            try:
                clan = Clan.objects.get(pk=target_id)
            except Clan.DoesNotExist:
                raise ReportTargetNotFound("Клан не найден")

            if clan.owner_id == reporter.pk:
                raise ReportValidationError("Нельзя пожаловаться на свой клан")

            target_label, snapshot = _clan_snapshot(clan)
            target_user, target_clan = None, clan
            duplicate_message = (
                "Ты уже отправлял жалобу на этот клан. Она ещё на проверке."
            )
        else:
            raise ReportValidationError("Некорректный тип цели")

        active_filter = dict(
            reporter_id=reporter.pk,
            status__in=Report.ACTIVE_STATUSES,
        )
        if target_user is not None:
            active_filter["target_user"] = target_user
        else:
            active_filter["target_clan"] = target_clan

        if _active_report_exists(**active_filter):
            raise ReportDuplicate(duplicate_message)

        try:
            with transaction.atomic():
                return Report.objects.create(
                    reporter_id=reporter.pk,
                    target_type=target_type,
                    target_user=target_user,
                    target_clan=target_clan,
                    target_label=target_label,
                    target_snapshot=snapshot,
                    reason=reason,
                    details=details,
                )
        except IntegrityError as exc:
            raise ReportDuplicate(duplicate_message) from exc


def _notify_reporter_resolution(report):
    if report.status == Report.Status.RESOLVED:
        title = "Жалоба рассмотрена"
        body = (
            f"Жалоба на {report.get_target_type_display().lower()} "
            f"«{report.target_label}» рассмотрена, меры приняты."
        )
    else:
        title = "Жалоба отклонена"
        body = (
            f"Жалоба на {report.get_target_type_display().lower()} "
            f"«{report.target_label}» отклонена после проверки."
        )
    notify(
        report.reporter,
        kind=Notification.Kind.MODERATION,
        title=title,
        body=body,
    )


def review_report(report_id, *, moderator, status, resolution_note=None):
    """
    Меняет статус жалобы под блокировкой строки.
    Уведомление автору отправляется только при переходе в финальный статус.
    """
    if status not in Report.Status.values:
        raise ReportValidationError("Некорректный статус жалобы")

    with transaction.atomic():
        try:
            report = Report.objects.select_for_update().get(pk=report_id)
        except Report.DoesNotExist:
            raise ReportTargetNotFound("Жалоба не найдена")

        old_status = report.status
        note_changed = (
            resolution_note is not None
            and resolution_note.strip() != report.resolution_note
        )
        if old_status == status and not note_changed:
            return report, False

        now = timezone.now()
        report.status = status
        if resolution_note is not None:
            report.resolution_note = resolution_note.strip()[:1000]

        if status in Report.TERMINAL_STATUSES:
            report.reviewed_by = moderator
            report.reviewed_at = now
        elif status == Report.Status.IN_REVIEW:
            report.reviewed_by = moderator
            report.reviewed_at = None
        else:
            report.reviewed_by = None
            report.reviewed_at = None

        update_fields = [
            "status",
            "resolution_note",
            "reviewed_by",
            "reviewed_at",
            "updated_at",
        ]
        report.save(update_fields=update_fields)

        entered_terminal = (
            old_status not in Report.TERMINAL_STATUSES
            and status in Report.TERMINAL_STATUSES
        )
        if entered_terminal:
            _notify_reporter_resolution(report)

        return report, True
