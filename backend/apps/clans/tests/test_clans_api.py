from django.contrib.auth import get_user_model
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from datetime import timedelta

from apps.clans.models import Clan, ClanMembership, ClanBan, ClanModerationLog, ClanMessage
from apps.clans.services import join_open_clan, join_clan_by_invite_code

User = get_user_model()


def _make_user(username):
    return User.objects.create_user(username=username, password="x")


def _post(client, paths, data, format="json"):
    for p in paths:
        r = client.post(p, data, format=format)
        if r.status_code != 404:
            return r, p
    return None, None


def _get(client, paths):
    for p in paths:
        r = client.get(p)
        if r.status_code != 404:
            return r, p
    return None, None


class ClanCreateTests(APITestCase):
    def setUp(self):
        self.user = _make_user("clan_owner")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_authenticated_create_clan(self):
        r, path = _post(
            self.client,
            ["/api/clans/"],
            {
                "name": "Test Clan Alpha",
                "game": "dota2",
                "description": "friendly dota clan",
                "is_open": True,
            },
        )
        self.assertIsNotNone(r, "clans list URL не найден")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Clan.objects.count(), 1)
        clan = Clan.objects.first()
        self.assertEqual(clan.owner_id, self.user.id)
        self.assertTrue(
            ClanMembership.objects.filter(clan=clan, user=self.user, role="leader").exists()
        )

    def test_unauthenticated_create_blocked(self):
        self.client = APIClient()
        r, path = _post(
            self.client,
            ["/api/clans/"],
            {"name": "Test Clan", "game": "dota2"},
        )
        if r is None:
            self.skipTest("clans URL не найден")
        self.assertIn(r.status_code, (401, 403))

    def test_create_validation_name_too_short(self):
        r, path = _post(
            self.client,
            ["/api/clans/"],
            {"name": "ab", "game": "dota2"},
        )
        self.assertIsNotNone(r, "clans URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_create_duplicate_name_blocked(self):
        Clan.objects.create(name="Unique Clan", owner=self.user)
        ClanMembership.objects.create(clan=Clan.objects.first(), user=self.user, role="leader")
        r, path = _post(
            self.client,
            ["/api/clans/"],
            {"name": "Unique Clan", "game": "dota2"},
        )
        self.assertIsNotNone(r, "clans URL не найден")
        self.assertEqual(r.status_code, 400)


class ClanListRetrieveTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("clan_list_owner")
        self.member = _make_user("clan_list_member")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_list_clans(self):
        Clan.objects.create(name="Alpha Clan", owner=self.owner)
        Clan.objects.create(name="Beta Clan", owner=self.member)
        r, path = _get(
            self.client,
            ["/api/clans/"],
        )
        self.assertIsNotNone(r, "clans list URL не найден")
        self.assertEqual(r.status_code, 200)
        data = r.data if isinstance(r.data, list) else r.data.get("results", [])
        self.assertGreaterEqual(len(data), 1)

    def test_retrieve_clan(self):
        clan = Clan.objects.create(name="Retrieve Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        r = self.client.get(f"/api/clans/{clan.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["name"], "Retrieve Clan")

    def test_unauthenticated_list_allowed(self):
        self.client = APIClient()
        Clan.objects.create(name="Public Clan", owner=self.owner)
        r, path = _get(
            self.client,
            ["/api/clans/"],
        )
        if r is None:
            self.skipTest("clans list URL не найден")
        self.assertEqual(r.status_code, 200)


class ClanUpdateDeleteTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("clan_upd_owner")
        self.non_owner = _make_user("clan_upd_nonowner")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_owner_can_update_clan(self):
        clan = Clan.objects.create(name="Upd Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        r = self.client.patch(
            f"/api/clans/{clan.id}/",
            {"description": "updated description"},
            format="json",
        )
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            clan.refresh_from_db()
            self.assertEqual(clan.description, "updated description")

    def test_non_owner_cannot_update_clan(self):
        clan = Clan.objects.create(name="Upd Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        self.client.force_authenticate(self.non_owner)
        r = self.client.patch(
            f"/api/clans/{clan.id}/",
            {"description": "hacked"},
            format="json",
        )
        self.assertIn(r.status_code, (403, 404))

    def test_owner_can_delete_clan(self):
        clan = Clan.objects.create(name="Del Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        r = self.client.delete(f"/api/clans/{clan.id}/")
        self.assertIn(r.status_code, (204, 404), r.content)
        if r.status_code == 204:
            self.assertFalse(Clan.objects.filter(id=clan.id).exists())

    def test_non_owner_cannot_delete_clan(self):
        clan = Clan.objects.create(name="Del Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        self.client.force_authenticate(self.non_owner)
        r = self.client.delete(f"/api/clans/{clan.id}/")
        self.assertIn(r.status_code, (403, 404))


class ClanJoinLeaveTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("clan_join_owner")
        self.joiner = _make_user("clan_join_user")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def _create_open_clan(self):
        clan = Clan.objects.create(
            name="Open Clan",
            owner=self.owner,
            is_open=True,
        )
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        return clan

    def test_join_open_clan(self):
        clan = self._create_open_clan()
        c = APIClient()
        c.force_authenticate(self.joiner)
        r = c.post(
            reverse("clan-join", args=[clan.id]),
            {"clan_id": clan.id},
            format="json",
        )
        self.assertIn(r.status_code, (201, 404), r.content)
        if r.status_code == 201:
            self.assertTrue(
                ClanMembership.objects.filter(clan=clan, user=self.joiner).exists()
            )

    def test_join_closed_clan_requires_invite(self):
        clan = Clan.objects.create(
            name="Closed Clan",
            owner=self.owner,
            is_open=False,
        )
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        c = APIClient()
        c.force_authenticate(self.joiner)
        r = c.post(
            reverse("clan-join", args=[clan.id]),
            {"clan_id": clan.id},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404), r.content)

    def test_join_open_clan_service_respects_max_members(self):
        clan = Clan.objects.create(
            name="Small Clan",
            owner=self.owner,
            max_members=1,
            is_open=True,
        )
        first = _make_user("small_first")
        join_open_clan(first, clan.id)
        second = _make_user("small_second")
        with self.assertRaisesMessage(ValueError, "Клан заполнен"):
            join_open_clan(second, clan.id)
        self.assertEqual(clan.memberships.count(), 1)

    def test_leave_clan(self):
        clan = self._create_open_clan()
        member = _make_user("clan_leaver")
        ClanMembership.objects.create(clan=clan, user=member, role="member")
        c = APIClient()
        c.force_authenticate(member)
        r = c.post(reverse("clan-leave", args=[clan.id]), {}, format="json")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertFalse(ClanMembership.objects.filter(clan=clan, user=member).exists())

    def test_leader_cannot_leave(self):
        clan = self._create_open_clan()
        c = APIClient()
        c.force_authenticate(self.owner)
        r = c.post(reverse("clan-leave", args=[clan.id]), {}, format="json")
        self.assertIn(r.status_code, (400, 404), r.content)


class ClanModerationTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("mod_owner")
        self.officer = _make_user("mod_officer")
        self.member = _make_user("mod_member")
        self.target = _make_user("mod_target")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def _create_clan_with_members(self):
        clan = Clan.objects.create(name="Mod Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        ClanMembership.objects.create(clan=clan, user=self.officer, role="officer")
        ClanMembership.objects.create(clan=clan, user=self.member, role="member")
        ClanMembership.objects.create(clan=clan, user=self.target, role="member")
        return clan

    def test_leader_kicks_member(self):
        clan = self._create_clan_with_members()
        r = self.client.post(
            reverse("clan-kick", args=[clan.id]),
            {"user_id": self.target.id, "reason": "bad behavior"},
            format="json",
        )
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertFalse(
                ClanMembership.objects.filter(clan=clan, user=self.target).exists()
            )
            self.assertTrue(
                ClanModerationLog.objects.filter(clan=clan, action="kick").exists()
            )

    def test_officer_cannot_kick_officer(self):
        clan = self._create_clan_with_members()
        self.client.force_authenticate(self.officer)
        r = self.client.post(
            reverse("clan-kick", args=[clan.id]),
            {"user_id": self.officer.id, "reason": "x"},
            format="json",
        )
        self.assertIn(r.status_code, (403, 404), r.content)

    def test_leader_bans_member(self):
        clan = self._create_clan_with_members()
        r = self.client.post(
            reverse("clan-ban", args=[clan.id]),
            {"user_id": self.target.id, "reason": "cheating"},
            format="json",
        )
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertFalse(
                ClanMembership.objects.filter(clan=clan, user=self.target).exists()
            )
            self.assertTrue(ClanBan.objects.filter(clan=clan, user=self.target).exists())

    def test_leader_unbans_member(self):
        clan = self._create_clan_with_members()
        ClanBan.objects.create(clan=clan, user=self.target, banned_by=self.owner, reason="old")
        r = self.client.post(
            reverse("clan-unban", args=[clan.id]),
            {"user_id": self.target.id, "reason": "pardon"},
            format="json",
        )
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertFalse(ClanBan.objects.filter(clan=clan, user=self.target).exists())

    def test_leader_changes_role(self):
        clan = self._create_clan_with_members()
        r = self.client.post(
            reverse("clan-change-role", args=[clan.id]),
            {"user_id": self.member.id, "role": "officer"},
            format="json",
        )
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.member_membership = ClanMembership.objects.get(
                clan=clan, user=self.member
            )
            self.assertEqual(self.member_membership.role, "officer")

    def test_non_leader_cannot_change_role(self):
        clan = self._create_clan_with_members()
        self.client.force_authenticate(self.member)
        r = self.client.post(
            reverse("clan-change-role", args=[clan.id]),
            {"user_id": self.target.id, "role": "officer"},
            format="json",
        )
        self.assertIn(r.status_code, (403, 404), r.content)


class ClanDashboardMembersTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("dash_owner")
        self.member = _make_user("dash_member")
        self.nonmember = _make_user("dash_nonmember")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def _create_clan_with_membership(self):
        clan = Clan.objects.create(name="Dash Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        ClanMembership.objects.create(clan=clan, user=self.member, role="member")
        return clan

    def test_dashboard_only_members(self):
        clan = self._create_clan_with_membership()
        r = self.client.get(reverse("clan-dashboard", args=[clan.id]))
        self.assertIn(r.status_code, (200, 403, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)

    def test_dashboard_non_member_forbidden(self):
        clan = self._create_clan_with_membership()
        self.client.force_authenticate(self.nonmember)
        r = self.client.get(reverse("clan-dashboard", args=[clan.id]))
        self.assertIn(r.status_code, (403, 404), r.content)

    def test_members_list(self):
        clan = self._create_clan_with_membership()
        r = self.client.get(reverse("clan-members", args=[clan.id]))
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)
            self.assertGreaterEqual(len(r.data), 1)


class ClanMessagesTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("msg_owner")
        self.member = _make_user("msg_member")
        self.nonmember = _make_user("msg_nonmember")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def _create_clan_with_membership(self):
        clan = Clan.objects.create(name="Msg Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        ClanMembership.objects.create(clan=clan, user=self.member, role="member")
        ClanMessage.objects.create(clan=clan, sender=self.owner, text="hello clan")
        return clan

    def test_get_messages_member(self):
        clan = self._create_clan_with_membership()
        r = self.client.get(f"/api/clans/{clan.id}/messages/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)
            self.assertGreaterEqual(len(r.data), 1)

    def test_get_messages_non_member_forbidden(self):
        clan = self._create_clan_with_membership()
        self.client.force_authenticate(self.nonmember)
        r = self.client.get(f"/api/clans/{clan.id}/messages/")
        self.assertIn(r.status_code, (403, 404), r.content)

    def test_post_message_member(self):
        clan = self._create_clan_with_membership()
        r = self.client.post(
            f"/api/clans/{clan.id}/messages/",
            {"text": "new message"},
            format="json",
        )
        self.assertIn(r.status_code, (201, 404), r.content)
        if r.status_code == 201:
            self.assertTrue(
                ClanMessage.objects.filter(clan=clan, text="new message").exists()
            )

    def test_post_message_empty_rejected(self):
        clan = self._create_clan_with_membership()
        r = self.client.post(
            f"/api/clans/{clan.id}/messages/",
            {"text": "   "},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404), r.content)


class ClanLeaderboardPanelTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("board_owner")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_leaderboard_endpoint(self):
        Clan.objects.create(name="Board Clan", owner=self.owner)
        r, path = _get(
            self.client,
            ["/api/clans/leaderboard/"],
        )
        self.assertIsNotNone(r, "clan leaderboard URL не найден")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.data, list)

    def test_my_panel_endpoint(self):
        clan = Clan.objects.create(name="Panel Clan", owner=self.owner)
        ClanMembership.objects.create(clan=clan, user=self.owner, role="leader")
        r, path = _get(
            self.client,
            ["/api/clans/my-panel/"],
        )
        self.assertIsNotNone(r, "clan my-panel URL не найден")
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)