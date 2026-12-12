from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from unittest.mock import patch

from apps.friends.models import (
    Acquaintance,
    Friendship,
    FriendRequest,
    PlayStatus,
    UserPresence,
)


User = get_user_model()


class FriendRequestModelTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="x")
        self.bob = User.objects.create_user(username="bob", password="x")

    def test_accept_creates_friendship_and_cancels_reverse_request(self):
        request = FriendRequest.objects.create(
            from_user=self.alice,
            to_user=self.bob,
        )
        reverse = FriendRequest.objects.create(
            from_user=self.bob,
            to_user=self.alice,
        )

        self.assertTrue(request.accept())

        a, b = Friendship.pair(self.alice.id, self.bob.id)
        self.assertTrue(
            Friendship.objects.filter(
                user_low_id=a,
                user_high_id=b,
            ).exists()
        )
        request.refresh_from_db()
        reverse.refresh_from_db()
        self.assertEqual(request.status, FriendRequest.STATUS_ACCEPTED)
        self.assertIsNotNone(request.decided_at)
        self.assertEqual(reverse.status, FriendRequest.STATUS_CANCELLED)
        self.assertIsNotNone(reverse.decided_at)

    def test_accept_twice_returns_false(self):
        request = FriendRequest.objects.create(
            from_user=self.alice,
            to_user=self.bob,
        )

        self.assertTrue(request.accept())
        self.assertFalse(request.accept())

    def test_reject_and_cancel_update_status_and_time(self):
        rejected = FriendRequest.objects.create(
            from_user=self.alice,
            to_user=self.bob,
        )
        rejected.status = FriendRequest.STATUS_REJECTED
        rejected.decided_at = timezone.now()
        rejected.save(update_fields=["status", "decided_at"])
        self.assertEqual(rejected.status, FriendRequest.STATUS_REJECTED)

        cancelled = FriendRequest.objects.create(
            from_user=self.bob,
            to_user=self.alice,
        )
        cancelled.status = FriendRequest.STATUS_CANCELLED
        cancelled.decided_at = timezone.now()
        cancelled.save(update_fields=["status", "decided_at"])
        self.assertEqual(cancelled.status, FriendRequest.STATUS_CANCELLED)


class FriendsAPITests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="x")
        self.bob = User.objects.create_user(username="bob", password="x")
        self.charlie = User.objects.create_user(username="charlie", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.alice)

    def _friendship(self, user_a=None, user_b=None):
        user_a = user_a or self.alice
        user_b = user_b or self.bob
        a, b = Friendship.pair(user_a.id, user_b.id)
        return Friendship.objects.create(user_low_id=a, user_high_id=b)

    def test_presence_get_and_update(self):
        get_response = self.client.get("/api/friends/presence/")
        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.data["status"], PlayStatus.OFFLINE)

        update_response = self.client.post(
            "/api/friends/presence/",
            {"status": PlayStatus.LFG, "note": "Need support", "game": "Dota 2"},
            format="json",
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.data["status"], PlayStatus.LFG)
        self.assertEqual(update_response.data["note"], "Need support")

        presence = UserPresence.objects.get(user=self.alice)
        self.assertEqual(presence.status, PlayStatus.LFG)
        self.assertEqual(presence.game, "Dota 2")

    def test_presence_rejects_unknown_status(self):
        response = self.client.post(
            "/api/friends/presence/",
            {"status": "unknown"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_send_request_and_list_incoming_outgoing(self):
        response = self.client.post(
            "/api/friends/requests/",
            {"user_id": self.bob.id, "message": "  play together  "},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

        request = FriendRequest.objects.get(id=response.data["id"])
        self.assertEqual(request.message, "play together")
        self.assertEqual(request.status, FriendRequest.STATUS_PENDING)

        list_response = self.client.get("/api/friends/requests/")
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data["incoming"]), 0)
        self.assertEqual(len(list_response.data["outgoing"]), 1)
        self.assertEqual(list_response.data["outgoing"][0]["id"], request.id)

    def test_send_request_to_self_is_rejected(self):
        response = self.client.post(
            "/api/friends/requests/",
            {"user_id": self.alice.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(FriendRequest.objects.exists())

    def test_send_request_to_missing_user_is_rejected(self):
        response = self.client.post(
            "/api/friends/requests/",
            {"user_id": 999999},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_duplicate_pending_request_is_rejected(self):
        FriendRequest.objects.create(from_user=self.alice, to_user=self.bob)

        response = self.client.post(
            "/api/friends/requests/",
            {"user_id": self.bob.id},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            FriendRequest.objects.filter(
                from_user=self.alice,
                to_user=self.bob,
                status=FriendRequest.STATUS_PENDING,
            ).count(),
            1,
        )

    def test_incoming_pending_request_is_reported_as_conflict(self):
        FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)

        response = self.client.post(
            "/api/friends/requests/",
            {"user_id": self.bob.id},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("входящая", str(response.data))

    def test_already_friends_cannot_receive_request(self):
        self._friendship()

        response = self.client.post(
            "/api/friends/requests/",
            {"user_id": self.bob.id},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("друз", str(response.data))

    @patch("apps.users.services.Notification.objects.create")
    def test_integrity_error_during_create_returns_400(self, _notification_create):
        with patch(
            "apps.friends.views.FriendRequest.objects.create",
            side_effect=IntegrityError("duplicate"),
        ):
            response = self.client.post(
                "/api/friends/requests/",
                {"user_id": self.bob.id},
                format="json",
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.data,
            {"detail": "Заявка уже отправлена"},
        )

    def test_accept_request_creates_friendship(self):
        request = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)

        response = self.client.post(
            f"/api/friends/requests/{request.id}/accept/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "accepted"})
        self.assertTrue(Friendship.are_friends(self.alice.id, self.bob.id))

    def test_accept_twice_returns_400(self):
        request = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)
        first = self.client.post(
            f"/api/friends/requests/{request.id}/accept/",
            {},
            format="json",
        )
        second = self.client.post(
            f"/api/friends/requests/{request.id}/accept/",
            {},
            format="json",
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(second.data, {"detail": "Уже обработано"})

    def test_request_owner_can_reject_request(self):
        request = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)

        response = self.client.post(
            f"/api/friends/requests/{request.id}/reject/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        request.refresh_from_db()
        self.assertEqual(request.status, FriendRequest.STATUS_REJECTED)
        self.assertIsNotNone(request.decided_at)

    def test_reject_after_accept_is_already_processed(self):
        request = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)
        accept_response = self.client.post(
            f"/api/friends/requests/{request.id}/accept/",
            {},
            format="json",
        )
        reject_response = self.client.post(
            f"/api/friends/requests/{request.id}/reject/",
            {},
            format="json",
        )

        self.assertEqual(accept_response.status_code, 200)
        self.assertEqual(reject_response.status_code, 400)
        request.refresh_from_db()
        self.assertEqual(request.status, FriendRequest.STATUS_ACCEPTED)

    def test_sender_can_cancel_request(self):
        self.client.force_authenticate(self.alice)
        request = FriendRequest.objects.create(from_user=self.alice, to_user=self.bob)

        response = self.client.post(
            f"/api/friends/requests/{request.id}/cancel/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        request.refresh_from_db()
        self.assertEqual(request.status, FriendRequest.STATUS_CANCELLED)
        self.assertIsNotNone(request.decided_at)

    def test_user_cannot_accept_someones_request(self):
        request = FriendRequest.objects.create(
            from_user=self.bob,
            to_user=self.charlie,
        )

        response = self.client.post(
            f"/api/friends/requests/{request.id}/accept/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        request.refresh_from_db()
        self.assertEqual(request.status, FriendRequest.STATUS_PENDING)

    def test_unknown_action_returns_400(self):
        request = FriendRequest.objects.create(from_user=self.bob, to_user=self.alice)

        response = self.client.post(
            f"/api/friends/requests/{request.id}/unknown/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_friends_list_and_status_relation(self):
        self._friendship()

        list_response = self.client.get("/api/friends/")
        relation_response = self.client.get(f"/api/friends/status/{self.bob.id}/")

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual([card["id"] for card in list_response.data], [self.bob.id])
        self.assertEqual(relation_response.data, {"relation": "friends"})

    def test_relation_incoming_outgoing_self_and_none(self):
        self_request = self.client.get(f"/api/friends/status/{self.alice.id}/")
        self.assertEqual(self_request.data, {"relation": "self"})

        none_response = self.client.get(f"/api/friends/status/{self.bob.id}/")
        self.assertEqual(none_response.data, {"relation": "none"})

        outgoing = FriendRequest.objects.create(
            from_user=self.alice,
            to_user=self.bob,
        )
        outgoing_response = self.client.get(f"/api/friends/status/{self.bob.id}/")
        self.assertEqual(outgoing_response.data, {"relation": "outgoing"})
        outgoing.delete()

        incoming = FriendRequest.objects.create(
            from_user=self.bob,
            to_user=self.alice,
        )
        incoming_response = self.client.get(f"/api/friends/status/{self.bob.id}/")
        self.assertEqual(
            incoming_response.data,
            {"relation": "incoming", "request_id": incoming.id},
        )

    def test_unfriend_removes_friendship(self):
        self._friendship()

        response = self.client.delete(f"/api/friends/{self.bob.id}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Friendship.are_friends(self.alice.id, self.bob.id))

    def test_unfriend_missing_friendship_returns_404(self):
        response = self.client.delete(f"/api/friends/{self.bob.id}/")

        self.assertEqual(response.status_code, 404)

    def test_suggestions_exclude_friends_and_self(self):
        Acquaintance.objects.create(
            user=self.alice,
            other=self.bob,
            source=Acquaintance.SOURCE_LFG,
        )
        Acquaintance.objects.create(
            user=self.alice,
            other=self.charlie,
            source=Acquaintance.SOURCE_LFG,
        )
        self._friendship(user_a=self.alice, user_b=self.charlie)

        response = self.client.get("/api/friends/suggestions/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([card["id"] for card in response.data], [self.bob.id])

    def test_invite_requires_friendship(self):
        response = self.client.post(
            "/api/friends/invite/",
            {"user_id": self.bob.id, "message": "Go", "game": "Dota 2"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_friend_can_receive_invite(self):
        self._friendship()

        response = self.client.post(
            "/api/friends/invite/",
            {"user_id": self.bob.id, "message": "Go", "game": "Dota 2"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"ok": True})
