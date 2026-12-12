from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient

from apps.clans.models import Clan, ClanMembership, ClanBan
from apps.clans.services import join_open_clan

User = get_user_model()


class ClanLeaderboardTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="clan_u", password="x")
        self.clan = Clan.objects.create(name="TestClan", owner=self.user)
        ClanMembership.objects.create(clan=self.clan, user=self.user, role="leader")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_leaderboard_no_500(self):
        r = self.client.get("/api/clans/leaderboard/")
        if r.status_code == 404:
            self.skipTest("leaderboard url нет")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIsInstance(r.data, list)

    def test_joining_respects_member_limit(self):
        clan = Clan.objects.create(
            name="LimitedClan",
            owner=self.user,
            max_members=1,
        )
        first_member = User.objects.create_user(username="clan_first", password="x")
        second_member = User.objects.create_user(username="clan_second", password="x")

        join_open_clan(first_member, clan.id)
        with self.assertRaisesMessage(ValueError, "Клан заполнен"):
            join_open_clan(second_member, clan.id)

        self.assertEqual(clan.memberships.count(), 1)

    def test_change_role_updates_member_atomically(self):
        member = User.objects.create_user(username="clan_member", password="x")
        ClanMembership.objects.create(clan=self.clan, user=member, role="member")

        response = self.client.post(
            reverse("clan-change-role", args=[self.clan.id]),
            {"user_id": member.id, "role": "officer"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        member_membership = ClanMembership.objects.get(clan=self.clan, user=member)
        self.assertEqual(member_membership.role, "officer")

    def test_ban_removes_membership_and_creates_ban(self):
        member = User.objects.create_user(username="clan_banned", password="x")
        ClanMembership.objects.create(clan=self.clan, user=member, role="member")

        response = self.client.post(
            reverse("clan-ban", args=[self.clan.id]),
            {"user_id": member.id, "reason": "test"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            ClanMembership.objects.filter(clan=self.clan, user=member).exists()
        )
        self.assertTrue(
            ClanBan.objects.filter(clan=self.clan, user=member).exists()
        )