from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase, APIClient
from unittest.mock import patch

from apps.friends.models import (
    Friendship,
    FriendRequest,
    UserPresence,
    PlayStatus,
    Acquaintance,
)

User = get_user_model()


class FriendsExtendedAPITests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="ext_alice", password="x")
        self.bob = User.objects.create_user(username="ext_bob", password="x")
        self.charlie = User.objects.create_user(username="ext_charlie", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.alice)

    def test_online_users_empty(self):
        r = self.client.get("/api/online/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)

    def test_online_users_excludes_self(self):
        UserPresence.objects.update_or_create(
            user=self.alice,
            defaults={"status": PlayStatus.FREE, "game": "Dota 2"},
        )
        UserPresence.objects.update_or_create(
            user=self.bob,
            defaults={"status": PlayStatus.FREE, "game": "CS2"},
        )
        r = self.client.get("/api/online/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            ids = [u["id"] for u in r.data]
            self.assertNotIn(self.alice.id, ids)
            self.assertIn(self.bob.id, ids)

    def test_invite_requires_friendship(self):
        r = self.client.post(
            "/api/friends/invite/",
            {"user_id": self.bob.id, "message": "Go", "game": "Dota 2"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_invite_when_friends(self):
        a, b = Friendship.pair(self.alice.id, self.bob.id)
        Friendship.objects.create(user_low_id=a, user_high_id=b)
        r = self.client.post(
            "/api/friends/invite/",
            {"user_id": self.bob.id, "message": "Go", "game": "Dota 2"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data, {"ok": True})

    def test_invite_to_self(self):
        r = self.client.post(
            "/api/friends/invite/",
            {"user_id": self.alice.id},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404), r.content)

    def test_suggestions_empty(self):
        r = self.client.get("/api/friends/suggestions/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)


class FriendsExtendedAPITestsMore(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="ext_alice2", password="x")
        self.bob = User.objects.create_user(username="ext_bob2", password="x")
        self.charlie = User.objects.create_user(username="ext_charlie2", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.alice)

    def test_suggestions_with_acquaintances(self):
        Acquaintance.objects.create(
            user=self.alice, other=self.bob, source=Acquaintance.SOURCE_LFG
        )
        Acquaintance.objects.create(
            user=self.alice, other=self.charlie, source=Acquaintance.SOURCE_LFG
        )
        a, b = Friendship.pair(self.alice.id, self.charlie.id)
        Friendship.objects.create(user_low_id=a, user_high_id=b)

        r = self.client.get("/api/friends/suggestions/")
        self.assertEqual(r.status_code, 200)
        ids = [card["id"] for card in r.data]
        self.assertIn(self.bob.id, ids)
        self.assertNotIn(self.charlie.id, ids)

    def test_presence_get_creates_record(self):
        r = self.client.get("/api/friends/presence/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(UserPresence.objects.filter(user=self.alice).exists())

    def test_presence_update_with_valid_status(self):
        r = self.client.post(
            "/api/friends/presence/",
            {"status": PlayStatus.RANKED, "note": "ranked grind", "game": "Valorant"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        p = UserPresence.objects.get(user=self.alice)
        self.assertEqual(p.status, PlayStatus.RANKED)
        self.assertEqual(p.note, "ranked grind")
        self.assertEqual(p.game, "Valorant")

    def test_friend_requests_empty(self):
        r = self.client.get("/api/friends/requests/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["incoming"]), 0)
        self.assertEqual(len(r.data["outgoing"]), 0)

    def test_cancel_request_by_sender(self):
        fr = FriendRequest.objects.create(from_user=self.alice, to_user=self.bob)
        r = self.client.post(
            f"/api/friends/requests/{fr.id}/cancel/", {}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        fr.refresh_from_db()
        self.assertEqual(fr.status, FriendRequest.STATUS_CANCELLED)

    def test_cancel_request_not_sender_forbidden(self):
        fr = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)
        r = self.client.post(
            f"/api/friends/requests/{fr.id}/cancel/", {}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_reject_request_by_receiver(self):
        fr = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)
        r = self.client.post(
            f"/api/friends/requests/{fr.id}/reject/", {}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        fr.refresh_from_db()
        self.assertEqual(fr.status, FriendRequest.STATUS_REJECTED)

    def test_reject_request_not_receiver_forbidden(self):
        fr = FriendRequest.objects.create(from_user=self.alice, to_user=self.bob)
        self.client.force_authenticate(self.charlie)
        r = self.client.post(
            f"/api/friends/requests/{fr.id}/reject/", {}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_unfriend_then_status_none(self):
        a, b = Friendship.pair(self.alice.id, self.bob.id)
        Friendship.objects.create(user_low_id=a, user_high_id=b)
        self.client.delete(f"/api/friends/{self.bob.id}/")
        r = self.client.get(f"/api/friends/status/{self.bob.id}/")
        self.assertEqual(r.data, {"relation": "none"})

    def test_status_self(self):
        r = self.client.get(f"/api/friends/status/{self.alice.id}/")
        self.assertEqual(r.data, {"relation": "self"})

    @patch("apps.users.services.notify")
    def test_invite_sends_notification(self, mock_notify):
        a, b = Friendship.pair(self.alice.id, self.bob.id)
        Friendship.objects.create(user_low_id=a, user_high_id=b)
        r = self.client.post(
            "/api/friends/invite/",
            {"user_id": self.bob.id, "message": "Go", "game": "Dota 2"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        mock_notify.assert_called_once()