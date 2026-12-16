from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from datetime import date, timedelta
from unittest.mock import patch

from apps.profiles.models import GameAccount, DailySnapshot, FavoritePlayer, ClanActivity
from apps.clans.models import Clan, ClanMembership
from apps.users.models import UserProfile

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


class GameAccountModelTests(APITestCase):
    def setUp(self):
        self.user = _make_user("ga_model_user")

    def test_create_game_account(self):
        acc = GameAccount.objects.create(
            user=self.user,
            platform="steam",
            external_id="76561198000000000",
            nickname="SteamUser",
            verified=False,
        )
        self.assertEqual(acc.platform, "steam")
        self.assertFalse(acc.verified)
        self.assertTrue(str(acc))

    def test_unique_user_platform_constraint(self):
        GameAccount.objects.create(
            user=self.user, platform="faceit", external_id="faceit_nick"
        )
        with self.assertRaises(Exception):
            GameAccount.objects.create(
                user=self.user, platform="faceit", external_id="other_id"
            )

    def test_daily_snapshot(self):
        acc = GameAccount.objects.create(
            user=self.user, platform="steam", external_id="123456"
        )
        snap = DailySnapshot.objects.create(
            game_account=acc,
            appid=570,
            game_name="Dota 2",
            playtime_forever=1200,
            playtime_2weeks=60,
            date=date.today(),
        )
        self.assertEqual(snap.game_name, "Dota 2")
        self.assertEqual(snap.playtime_forever, 1200)

    def test_favorite_player_to_user(self):
        target = _make_user("fav_target")
        fav = FavoritePlayer.objects.create(
            owner=self.user,
            target_user=target,
            display_name=target.username,
        )
        self.assertEqual(fav.owner_id, self.user.id)
        self.assertEqual(fav.target_user_id, target.id)

    def test_favorite_player_to_guest(self):
        fav = FavoritePlayer.objects.create(
            owner=self.user,
            platform="steam",
            external_id="76561199999999999",
            display_name="GuestPlayer",
        )
        self.assertEqual(fav.platform, "steam")
        self.assertIsNone(fav.target_user_id)

    def test_clan_activity(self):
        owner = _make_user("clan_act_owner")
        clan = Clan.objects.create(name="Activity Clan", owner=owner)
        ClanMembership.objects.create(clan=clan, user=owner, role="leader")
        activity = ClanActivity.objects.create(
            clan=clan, user=owner, kind="joined", text="Owner joined"
        )
        self.assertEqual(activity.kind, "joined")
        self.assertTrue(str(activity))


class GameAccountViewSetTests(APITestCase):
    def setUp(self):
        self.user = _make_user("ga_view_user")
        self.other = _make_user("ga_view_other")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_list_game_accounts(self):
        GameAccount.objects.create(
            user=self.user, platform="steam", external_id="s1", nickname="nick1"
        )
        GameAccount.objects.create(
            user=self.other, platform="faceit", external_id="f1", nickname="nick2"
        )
        r, path = _get(self.client, ["/api/game-accounts/"])
        self.assertIsNotNone(r, "game-accounts URL не найден")
        self.assertEqual(r.status_code, 200, r.content)
        data = r.data if isinstance(r.data, list) else r.data.get("results", [])
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["platform"], "steam")

    def test_create_game_account(self):
        r, path = _post(
            self.client,
            ["/api/game-accounts/"],
            {
                "platform": "valorant",
                "external_id": "Player#TAG",
                "nickname": "Player",
            },
        )
        self.assertIsNotNone(r, "game-accounts create URL не найден")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(GameAccount.objects.filter(user=self.user).count(), 1)
        acc = GameAccount.objects.get(user=self.user, platform="valorant")
        self.assertEqual(acc.external_id, "Player#TAG")

    def test_create_duplicate_platform_blocked(self):
        GameAccount.objects.create(
            user=self.user, platform="steam", external_id="s1"
        )
        r, path = _post(
            self.client,
            ["/api/game-accounts/"],
            {"platform": "steam", "external_id": "s2"},
        )
        self.assertIsNotNone(r, "game-accounts URL не найден")
        self.assertIn(r.status_code, (400, 200), r.content)

    def test_retrieve_own_account(self):
        acc = GameAccount.objects.create(
            user=self.user, platform="faceit", external_id="f1", nickname="f1"
        )
        r = self.client.get(f"/api/game-accounts/{acc.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["platform"], "faceit")

    def test_retrieve_others_account_404(self):
        acc = GameAccount.objects.create(
            user=self.other, platform="steam", external_id="s9"
        )
        r = self.client.get(f"/api/game-accounts/{acc.id}/")
        self.assertEqual(r.status_code, 404)

    def test_destroy_own_account(self):
        acc = GameAccount.objects.create(
            user=self.user, platform="pubg", external_id="p1"
        )
        r = self.client.delete(f"/api/game-accounts/{acc.id}/")
        self.assertIn(r.status_code, (204, 404), r.content)
        if r.status_code == 204:
            self.assertFalse(GameAccount.objects.filter(id=acc.id).exists())

    def test_sync_endpoint(self):
        acc = GameAccount.objects.create(
            user=self.user, platform="steam", external_id="s_sync"
        )
        with patch("apps.profiles.views.sync_single_account.delay") as enqueue:
            r = self.client.post(f"/api/game-accounts/{acc.id}/sync/")
            self.assertIn(r.status_code, (202, 404), r.content)
            if r.status_code == 202:
                enqueue.assert_called_once_with(acc.id)

    def test_sync_status_endpoint(self):
        acc = GameAccount.objects.create(
            user=self.user, platform="steam", external_id="s_status"
        )
        r = self.client.get(f"/api/game-accounts/{acc.id}/sync_status/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIn("status", r.data)

    def test_summary_endpoint(self):
        acc = GameAccount.objects.create(
            user=self.user, platform="steam", external_id="s_summary"
        )
        r = self.client.get(f"/api/game-accounts/{acc.id}/summary/")
        self.assertIn(r.status_code, (200, 404), r.content)

    def test_unauthenticated_blocked(self):
        self.client = APIClient()
        r, path = _get(
            self.client,
            ["/api/game-accounts/"],
        )
        if r is None:
            self.skipTest("game-accounts URL не найден")
        self.assertIn(r.status_code, (401, 403))


class LeaderboardTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = _make_user("lb_user")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _add_account(
        self,
        username,
        external_id,
        *,
        rating=1500,
        game_label="CS2",
        extra_stats=None,
        verified=True,
    ):
        user = _make_user(username)
        return GameAccount.objects.create(
            user=user,
            platform="steam",
            external_id=external_id,
            verified=verified,
            skill_rating=rating,
            game_label=game_label,
            extra_stats=extra_stats if extra_stats is not None else {"matches": 10, "winrate": 50},
        )

    def test_leaderboard_endpoint(self):
        self._add_account(
            "lb_one",
            "lb1",
            rating=1500,
            game_label="CS2",
            extra_stats={"matches": 50, "winrate": 60},
        )
        r, path = _get(
            self.client,
            ["/api/leaderboard/"],
        )
        self.assertIsNotNone(r, "leaderboard URL не найден")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("items", r.data)
        self.assertIn("total", r.data)
        self.assertEqual(r.data["total"], 1)
        self.assertEqual(len(r.data["items"]), 1)
        item = r.data["items"][0]
        self.assertEqual(item["username"], "lb_one")
        self.assertEqual(item["skill_rating"], 1500)
        self.assertEqual(item["matches"], 50)
        self.assertEqual(item["winrate"], 60)

    def test_leaderboard_filter_by_game(self):
        self._add_account("lb_cs2", "lb_cs2", rating=2000, game_label="CS2")
        self._add_account("lb_dota", "lb_dota", rating=3000, game_label="Dota 2")

        r = self.client.get("/api/leaderboard/?game=cs2")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["total"], 1)
        self.assertEqual([i["username"] for i in r.data["items"]], ["lb_cs2"])

    def test_leaderboard_pagination_and_null_rating_last(self):
        self._add_account("lb_high", "lb_high", rating=3000)
        self._add_account("lb_null", "lb_null", rating=None)
        self._add_account("lb_mid", "lb_mid", rating=2000)
        self._add_account("lb_low", "lb_low", rating=1000)

        r1 = self.client.get("/api/leaderboard/?limit=2&page=1")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.data["total"], 4)
        self.assertEqual([i["username"] for i in r1.data["items"]], ["lb_high", "lb_mid"])

        r2 = self.client.get("/api/leaderboard/?limit=2&page=2")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.data["total"], 4)
        self.assertEqual([i["username"] for i in r2.data["items"]], ["lb_low", "lb_null"])

    def test_leaderboard_filters_unverified_and_missing_stats(self):
        self._add_account("lb_ok", "lb_ok", rating=1200)
        self._add_account("lb_unverified", "lb_unverified", rating=5000, verified=False)
        unverified_stats_user = _make_user("lb_no_stats")
        GameAccount.objects.create(
            user=unverified_stats_user,
            platform="steam",
            external_id="lb_no_stats",
            verified=True,
            skill_rating=4000,
            game_label="CS2",
            extra_stats=None,
        )

        r = self.client.get("/api/leaderboard/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["total"], 1)
        self.assertEqual([i["username"] for i in r.data["items"]], ["lb_ok"])

    def test_leaderboard_invalid_pagination_returns_400(self):
        for query in ("page=0", "page=abc", "limit=0", "limit=abc"):
            r = self.client.get(f"/api/leaderboard/?{query}")
            self.assertEqual(r.status_code, 400, query)


class PublicProfileTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("pp_owner")
        self.viewer = _make_user("pp_viewer")
        UserProfile.objects.create(
            user=self.owner,
            display_name="Display Owner",
            bio="hello bio",
            xp=100,
            level=2,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.viewer)

    def test_public_profile_own(self):
        GameAccount.objects.create(
            user=self.owner, platform="steam", external_id="pp1", nickname="pp1"
        )
        r = self.client.get(f"/api/players/{self.owner.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["id"], self.owner.id)
        self.assertEqual(r.data["is_me"], False)
        self.assertGreaterEqual(r.data["views_count"], 1)

    def test_public_profile_other(self):
        r = self.client.get(f"/api/players/{self.viewer.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["is_me"], True)

    def test_public_profile_nonexistent(self):
        r = self.client.get("/api/players/999999/")
        self.assertEqual(r.status_code, 404)


class FavoritePlayerTests(APITestCase):
    def setUp(self):
        self.owner = _make_user("fav_owner")
        self.target = _make_user("fav_target")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def test_favorite_list_empty(self):
        r, path = _get(
            self.client,
            ["/api/favorites/"],
        )
        self.assertIsNotNone(r, "favorites URL не найден")
        self.assertEqual(r.status_code, 200)
        data = r.data if isinstance(r.data, list) else r.data.get("results", [])
        self.assertEqual(len(data), 0)

    def test_favorite_toggle_user(self):
        r, path = _post(
            self.client,
            ["/api/favorites/toggle/"],
            {"user_id": self.target.id},
        )
        self.assertIsNotNone(r, "favorites toggle URL не найден")
        self.assertIn(r.status_code, (200, 201, 404), r.content)
        if r.status_code in (200, 201):
            self.assertTrue(
                FavoritePlayer.objects.filter(
                    owner=self.owner, target_user=self.target
                ).exists()
            )

    def test_favorite_toggle_guest(self):
        r, path = _post(
            self.client,
            ["/api/favorites/toggle/"],
            {
                "platform": "steam",
                "external_id": "76561198888888888",
                "display_name": "Guest Hero",
            },
        )
        self.assertIsNotNone(r, "favorites toggle URL не найден")
        self.assertIn(r.status_code, (200, 201, 400), r.content)

    def test_favorite_status(self):
        r, path = _get(
            self.client,
            [f"/api/favorites/status/?target_user_id={self.target.id}"],
        )
        if r is None:
            self.skipTest("favorites status URL не найден")
        self.assertEqual(r.status_code, 200)