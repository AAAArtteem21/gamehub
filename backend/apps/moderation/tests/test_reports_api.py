from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.clans.models import Clan
from apps.moderation.models import Report
from apps.moderation.services import (
    MAX_REPORTS_PER_24H,
    ReportDuplicate,
    ReportTargetNotFound,
    ReportValidationError,
)
from apps.users.models import Notification

User = get_user_model()


class ModerationTestMixin:
    def make_user(self, username):
        return User.objects.create_user(username=username, password="x")

    def make_clan(self, owner=None, name="Test Clan"):
        owner = owner or self.make_user(f"owner_{name.lower().replace(' ', '_')}")
        return Clan.objects.create(
            name=name,
            description="Clan description",
            game=Clan.GAME_DOTA2,
            owner=owner,
        )


class ReportAPITests(ModerationTestMixin, APITestCase):
    def setUp(self):
        self.reporter = self.make_user("reporter")
        self.target = self.make_user("target")
        self.client = APIClient()
        self.client.force_authenticate(self.reporter)

    def payload(self, **overrides):
        data = {
            "target_type": "user",
            "target_id": self.target.id,
            "reason": "toxic",
            "details": "Оскорблял в чате",
        }
        data.update(overrides)
        return data

    def test_requires_authentication(self):
        client = APIClient()
        resp = client.post("/api/reports/", self.payload(), format="json")
        self.assertIn(resp.status_code, (401, 403))

    def test_create_user_report_and_list_own(self):
        resp = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data["status"], "pending")
        self.assertEqual(resp.data["target_id"], self.target.id)
        self.assertEqual(resp.data["target_label"], "target")
        self.assertEqual(resp.data["reason_label"], "Токсичность / оскорбления")

        report = Report.objects.get(pk=resp.data["id"])
        self.assertEqual(report.reporter, self.reporter)
        self.assertEqual(report.target_user, self.target)
        self.assertIsNone(report.target_clan)
        self.assertEqual(report.target_snapshot["username"], "target")

        listed = self.client.get("/api/reports/my/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        self.assertEqual(listed.data[0]["id"], report.id)

    def test_other_user_cannot_see_reports_in_my_list(self):
        self.client.post("/api/reports/", self.payload(), format="json")
        stranger = self.make_user("stranger")
        client = APIClient()
        client.force_authenticate(stranger)
        resp = client.get("/api/reports/my/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, [])

    def test_create_clan_report(self):
        clan = self.make_clan(name="Evil Clan")
        resp = self.client.post(
            "/api/reports/",
            {
                "target_type": "clan",
                "target_id": clan.id,
                "reason": "scam",
                "details": "",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        report = Report.objects.get(pk=resp.data["id"])
        self.assertEqual(report.target_clan, clan)
        self.assertIsNone(report.target_user)
        self.assertEqual(report.target_label, "Evil Clan")
        self.assertEqual(report.target_snapshot["name"], "Evil Clan")
        self.assertEqual(report.target_snapshot["game_label"], "Dota 2")

    def test_cannot_report_self(self):
        resp = self.client.post(
            "/api/reports/",
            self.payload(target_id=self.reporter.id),
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Report.objects.exists())

    def test_cannot_report_own_clan(self):
        clan = self.make_clan(owner=self.reporter, name="Own Clan")
        resp = self.client.post(
            "/api/reports/",
            {
                "target_type": "clan",
                "target_id": clan.id,
                "reason": "spam",
                "details": "",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Report.objects.exists())

    def test_missing_target_returns_404(self):
        resp = self.client.post(
            "/api/reports/",
            self.payload(target_id=999999),
            format="json",
        )
        self.assertEqual(resp.status_code, 404)

    def test_inactive_target_returns_404(self):
        self.target.is_active = False
        self.target.save(update_fields=["is_active"])
        resp = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 404)

    def test_duplicate_active_report_returns_409(self):
        first = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(first.status_code, 201)
        second = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(second.status_code, 409)
        self.assertEqual(Report.objects.count(), 1)

    def test_new_report_allowed_after_resolution(self):
        first = self.client.post("/api/reports/", self.payload(), format="json")
        report = Report.objects.get(pk=first.data["id"])
        report.status = Report.Status.RESOLVED
        report.save(update_fields=["status"])

        second = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(second.status_code, 201)
        self.assertEqual(Report.objects.count(), 2)

    def test_rate_limit_returns_429(self):
        targets = [self.make_user(f"target_{i}") for i in range(MAX_REPORTS_PER_24H + 1)]
        for target in targets[:MAX_REPORTS_PER_24H]:
            resp = self.client.post(
                "/api/reports/",
                self.payload(target_id=target.id),
                format="json",
            )
            self.assertEqual(resp.status_code, 201, resp.data)

        resp = self.client.post(
            "/api/reports/",
            self.payload(target_id=targets[-1].id),
            format="json",
        )
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(Report.objects.count(), MAX_REPORTS_PER_24H)

    def test_rate_limit_window_expires(self):
        old = timezone.now() - timedelta(hours=25)
        for i in range(MAX_REPORTS_PER_24H):
            Report.objects.create(
                reporter=self.reporter,
                target_type=Report.TargetType.USER,
                target_user=self.make_user(f"old_target_{i}"),
                reason=Report.Reason.SPAM,
            )
        Report.objects.filter(reporter=self.reporter).update(created_at=old)

        resp = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(resp.status_code, 201, resp.data)

    def test_other_reason_requires_details(self):
        resp = self.client.post(
            "/api/reports/",
            self.payload(reason="other", details="short"),
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("details", resp.data)

        resp = self.client.post(
            "/api/reports/",
            self.payload(reason="other", details="Достаточно подробное описание проблемы"),
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.data)

    def test_validation_errors(self):
        cases = [
            {"reason": "unknown"},
            {"target_type": "message"},
            {"target_id": 0},
            {"target_id": "abc"},
            {"details": "x" * 1001},
            {"details": "bad\x00text"},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                resp = self.client.post(
                    "/api/reports/",
                    self.payload(**overrides),
                    format="json",
                )
                self.assertEqual(resp.status_code, 400, resp.data)
        self.assertFalse(Report.objects.exists())

    def test_details_are_trimmed(self):
        resp = self.client.post(
            "/api/reports/",
            self.payload(details="  пробелы по краям  "),
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(Report.objects.get().details, "пробелы по краям")

    def test_report_survives_target_deletion_with_snapshot(self):
        resp = self.client.post("/api/reports/", self.payload(), format="json")
        target_id = self.target.id
        self.target.delete()

        report = Report.objects.get(pk=resp.data["id"])
        self.assertIsNone(report.target_user_id)
        self.assertEqual(report.target_label, "target")
        self.assertEqual(report.target_snapshot["user_id"], target_id)

        listed = self.client.get("/api/reports/my/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data[0]["target_id"], None)
        self.assertEqual(listed.data[0]["target_label"], "target")

    def test_integrity_error_race_is_reported_as_duplicate(self):
        first = self.client.post("/api/reports/", self.payload(), format="json")
        self.assertEqual(first.status_code, 201)

        # Имитируем гонку: проверка «уже есть активная жалоба» не видит
        # существующую строку, но уникальный индекс в БД её ловит.
        from apps.moderation.services import create_report

        with patch(
            "apps.moderation.services._active_report_exists",
            return_value=False,
        ):
            with self.assertRaises(ReportDuplicate):
                create_report(
                    reporter=self.reporter,
                    target_type="user",
                    target_id=self.target.id,
                    reason="toxic",
                    details="",
                )

        self.assertEqual(Report.objects.count(), 1)


class ReportModelConstraintTests(ModerationTestMixin, TestCase):
    def setUp(self):
        self.reporter = self.make_user("reporter")
        self.target = self.make_user("target")
        self.clan = self.make_clan(name="Clan One")

    def test_target_must_match_type(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Report.objects.create(
                    reporter=self.reporter,
                    target_type=Report.TargetType.USER,
                    target_clan=self.clan,
                    reason=Report.Reason.SPAM,
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Report.objects.create(
                    reporter=self.reporter,
                    target_type=Report.TargetType.CLAN,
                    target_user=self.target,
                    reason=Report.Reason.SPAM,
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Report.objects.create(
                    reporter=self.reporter,
                    target_type=Report.TargetType.CLAN,
                    target_user=self.target,
                    target_clan=self.clan,
                    reason=Report.Reason.SPAM,
                )

    def test_target_links_become_null_after_target_deletion(self):
        report = Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.USER,
            target_user=self.target,
            target_label="target",
            reason=Report.Reason.SPAM,
        )
        self.target.delete()
        report.refresh_from_db()
        self.assertIsNone(report.target_user)
        self.assertEqual(report.target_label, "target")
        self.assertEqual(report.target_type, Report.TargetType.USER)

        clan_report = Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.CLAN,
            target_clan=self.clan,
            target_label="Clan One",
            reason=Report.Reason.SPAM,
        )
        self.clan.delete()
        clan_report.refresh_from_db()
        self.assertIsNone(clan_report.target_clan)
        self.assertEqual(clan_report.target_label, "Clan One")

    def test_unique_active_report_per_reporter_and_target(self):
        Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.USER,
            target_user=self.target,
            reason=Report.Reason.SPAM,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Report.objects.create(
                    reporter=self.reporter,
                    target_type=Report.TargetType.USER,
                    target_user=self.target,
                    reason=Report.Reason.TOXIC,
                )

    def test_another_reporter_can_report_same_target(self):
        other = self.make_user("other")
        Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.USER,
            target_user=self.target,
            reason=Report.Reason.SPAM,
        )
        Report.objects.create(
            reporter=other,
            target_type=Report.TargetType.USER,
            target_user=self.target,
            reason=Report.Reason.SPAM,
        )
        self.assertEqual(Report.objects.count(), 2)

    def test_resolved_report_does_not_block_new_active_report(self):
        report = Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.CLAN,
            target_clan=self.clan,
            reason=Report.Reason.SPAM,
            status=Report.Status.REJECTED,
        )
        Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.CLAN,
            target_clan=self.clan,
            reason=Report.Reason.SCAM,
        )
        self.assertEqual(Report.objects.count(), 2)
        self.assertEqual(report.status, Report.Status.REJECTED)


class ReportReviewTests(ModerationTestMixin, TestCase):
    def setUp(self):
        self.reporter = self.make_user("reporter")
        self.target = self.make_user("target")
        self.moderator = self.make_user("moderator")
        self.report = Report.objects.create(
            reporter=self.reporter,
            target_type=Report.TargetType.USER,
            target_user=self.target,
            target_label="target",
            reason=Report.Reason.TOXIC,
        )

    def test_in_review_sets_reviewer_without_notification(self):
        from apps.moderation.services import review_report

        report, changed = review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.IN_REVIEW,
        )
        self.assertTrue(changed)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.IN_REVIEW)
        self.assertEqual(report.reviewed_by, self.moderator)
        self.assertIsNone(report.reviewed_at)
        self.assertFalse(Notification.objects.filter(user=self.reporter).exists())

    def test_resolved_notifies_reporter_once(self):
        from apps.moderation.services import review_report

        report, changed = review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.RESOLVED,
            resolution_note="Выдан бан на 7 дней",
        )
        self.assertTrue(changed)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.RESOLVED)
        self.assertEqual(report.reviewed_by, self.moderator)
        self.assertIsNotNone(report.reviewed_at)
        self.assertEqual(report.resolution_note, "Выдан бан на 7 дней")

        notifications = Notification.objects.filter(
            user=self.reporter,
            kind=Notification.Kind.MODERATION,
        )
        self.assertEqual(notifications.count(), 1)
        self.assertIn("рассмотрена", notifications.get().title)

        # Повторное сохранение того же статуса не спамит уведомлением.
        _, changed_again = review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.RESOLVED,
            resolution_note="Выдан бан на 7 дней",
        )
        self.assertFalse(changed_again)
        self.assertEqual(notifications.count(), 1)

        # Изменение заметки у уже решённой жалобы тоже не шлёт второе уведомление.
        _, changed_note = review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.RESOLVED,
            resolution_note="Уточнение по мерам",
        )
        self.assertTrue(changed_note)
        self.assertEqual(notifications.count(), 1)

    def test_rejected_notifies_reporter(self):
        from apps.moderation.services import review_report

        review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.REJECTED,
        )
        notification = Notification.objects.get(
            user=self.reporter,
            kind=Notification.Kind.MODERATION,
        )
        self.assertIn("отклонена", notification.title)

    def test_reopen_clears_review_and_can_notify_again_after_resolution(self):
        from apps.moderation.services import review_report

        review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.RESOLVED,
        )
        report, changed = review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.PENDING,
        )
        self.assertTrue(changed)
        self.assertIsNone(report.reviewed_by)
        self.assertIsNone(report.reviewed_at)

        review_report(
            self.report.pk,
            moderator=self.moderator,
            status=Report.Status.REJECTED,
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.reporter,
                kind=Notification.Kind.MODERATION,
            ).count(),
            2,
        )

    def test_invalid_status_raises(self):
        from apps.moderation.services import review_report

        with self.assertRaises(ReportValidationError):
            review_report(
                self.report.pk,
                moderator=self.moderator,
                status="deleted",
            )

    def test_missing_report_raises(self):
        from apps.moderation.services import review_report

        with self.assertRaises(ReportTargetNotFound):
            review_report(
                999999,
                moderator=self.moderator,
                status=Report.Status.RESOLVED,
            )
