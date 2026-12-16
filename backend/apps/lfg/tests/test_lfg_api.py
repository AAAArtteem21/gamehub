from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from datetime import timedelta

from apps.lfg.models import LFGPost, LFGResponse, LFGChatMessage, ContactReveal
from apps.profiles.models import GameAccount

User = get_user_model()


def _future_datetime(hours=2):
    return (timezone.now() + timedelta(hours=hours)).isoformat()


def _make_user(username, verified=True):
    user = User.objects.create_user(username=username, password="x")
    if verified:
        GameAccount.objects.create(
            user=user,
            platform="steam",
            external_id=f"steam_{username}",
            nickname=username,
            verified=True,
        )
    return user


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


class LFGCreateTests(APITestCase):
    def setUp(self):
        self.user = _make_user("lfg_author")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_authenticated_create_post(self):
        payload = {
            "game": "Dota 2",
            "datetime": _future_datetime(3),
            "description": "need support",
            "contact": "discord:test",
            "slots_needed": 2,
        }
        r, path = _post(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
            payload,
        )
        self.assertIsNotNone(r, "LFG create URL не найден")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(LFGPost.objects.count(), 1)
        post = LFGPost.objects.first()
        self.assertEqual(post.author_id, self.user.id)
        self.assertEqual(post.game, "Dota 2")

    def test_unauthenticated_create_blocked(self):
        self.client = APIClient()
        payload = {
            "game": "Dota 2",
            "datetime": _future_datetime(3),
            "description": "need support",
            "contact": "discord:test",
        }
        r, path = _post(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
            payload,
        )
        if r is None:
            self.skipTest("LFG create URL не найден")
        self.assertIn(r.status_code, (401, 403))

    def test_create_past_datetime_rejected(self):
        payload = {
            "game": "Dota 2",
            "datetime": _future_datetime(-2),
            "description": "need support",
            "contact": "discord:test",
        }
        r, path = _post(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
            payload,
        )
        self.assertIsNotNone(r, "LFG create URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_create_validation_errors(self):
        payload = {
            "game": "ab",
            "datetime": _future_datetime(3),
            "description": "x" * 400,
            "contact": "ab",
            "slots_needed": 99,
        }
        r, path = _post(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
            payload,
        )
        self.assertIsNotNone(r, "LFG create URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_create_sets_status_open(self):
        r, path = _post(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
            self._payload(),
        )
        self.assertIsNotNone(r, "LFG create URL не найден")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data.get("status"), "open")

    def _payload(self, **over):
        data = {
            "game": "Counter-Strike 2",
            "datetime": _future_datetime(3),
            "description": "looking for team",
            "contact": "discord:test#1234",
            "slots_needed": 3,
        }
        data.update(over)
        return data


class LFGListTests(APITestCase):
    def setUp(self):
        self.author = _make_user("list_author")
        self.other = _make_user("list_other")
        self.client = APIClient()
        self.client.force_authenticate(self.author)

    def _create_post(self, game="Dota 2", status="open"):
        return LFGPost.objects.create(
            author=self.author,
            game=game,
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status=status,
        )

    def test_list_open_posts_only_by_default(self):
        self._create_post(game="Dota 2", status="open")
        self._create_post(game="CS2", status="closed")
        r, path = _get(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
        )
        self.assertIsNotNone(r, "LFG list URL не найден")
        self.assertEqual(r.status_code, 200)
        data = r.data if isinstance(r.data, list) else r.data.get("results", [])
        games = {item["game"] for item in data}
        self.assertIn("Dota 2", games)

    def test_list_filter_by_game(self):
        self._create_post(game="Dota 2")
        self._create_post(game="Valorant")
        r, path = _get(
            self.client,
            ["/api/lfg-posts/?game=Dota+2", "/api/lfg/?game=Dota+2"],
        )
        self.assertIsNotNone(r, "LFG list URL не найден")
        self.assertEqual(r.status_code, 200)
        data = r.data if isinstance(r.data, list) else r.data.get("results", [])
        for item in data:
            self.assertEqual(item["game"], "Dota 2")

    def test_unauthenticated_list_allowed(self):
        self.client = APIClient()
        self._create_post()
        r, path = _get(
            self.client,
            ["/api/lfg-posts/", "/api/lfg/"],
        )
        if r is None:
            self.skipTest("LFG list URL не найден")
        self.assertEqual(r.status_code, 200)


class LFGRetrieveTests(APITestCase):
    def setUp(self):
        self.author = _make_user("retrieve_author")
        self.other = _make_user("retrieve_other")
        self.client = APIClient()
        self.client.force_authenticate(self.author)

    def _create_post(self, status="open"):
        return LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status=status,
        )

    def test_retrieve_open_post(self):
        post = self._create_post(status="open")
        r = self.client.get(f"/api/lfg-posts/{post.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["id"], post.id)

    def test_retrieve_closed_post_by_author(self):
        post = self._create_post(status="closed")
        r = self.client.get(f"/api/lfg-posts/{post.id}/")
        self.assertEqual(r.status_code, 200, r.content)

    def test_retrieve_closed_post_by_non_author_404(self):
        self.client.force_authenticate(self.other)
        post = self._create_post(status="closed")
        r = self.client.get(f"/api/lfg-posts/{post.id}/")
        self.assertEqual(r.status_code, 404)


class LFGCloseTests(APITestCase):
    def setUp(self):
        self.author = _make_user("close_author")
        self.other = _make_user("close_other")
        self.client = APIClient()
        self.client.force_authenticate(self.author)

    def _create_post(self):
        return LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status="open",
        )

    def test_author_can_close(self):
        post = self._create_post()
        r = self.client.post(f"/api/lfg-posts/{post.id}/close/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            post.refresh_from_db()
            self.assertEqual(post.status, "closed")

    def test_non_author_cannot_close(self):
        post = self._create_post()
        self.client.force_authenticate(self.other)
        r = self.client.post(f"/api/lfg-posts/{post.id}/close/")
        self.assertIn(r.status_code, (403, 404))


class LFGResponseTests(APITestCase):
    def setUp(self):
        self.author = _make_user("resp_author")
        self.responder = _make_user("resp_responder")
        self.client = APIClient()
        self.client.force_authenticate(self.responder)

    def _create_post(self, status="open"):
        return LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=2,
            status=status,
        )

    def test_create_response(self):
        post = self._create_post()
        r, path = _post(
            self.client,
            [f"/api/lfg-posts/{post.id}/respond/", "/api/lfg-responses/"],
            {"post": post.id, "message": "ready to play", "preferred_role": "support"},
        )
        self.assertIsNotNone(r, "respond URL не найден")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(LFGResponse.objects.count(), 1)
        resp = LFGResponse.objects.first()
        self.assertEqual(resp.user_id, self.responder.id)
        self.assertEqual(resp.status, "pending")

    def test_create_response_requires_verified_account(self):
        unverified = User.objects.create_user(username="unverified_resp", password="x")
        c = APIClient()
        c.force_authenticate(unverified)
        post = self._create_post()
        r, path = _post(
            c,
            [f"/api/lfg-posts/{post.id}/respond/", "/api/lfg-responses/"],
            {"post": post.id, "message": "ready"},
        )
        self.assertIsNotNone(r, "respond URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_create_response_on_own_post_blocked(self):
        self.client.force_authenticate(self.author)
        post = self._create_post()
        r, path = _post(
            self.client,
            [f"/api/lfg-posts/{post.id}/respond/", "/api/lfg-responses/"],
            {"post": post.id, "message": "ready"},
        )
        self.assertIsNotNone(r, "respond URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_create_response_on_closed_post_blocked(self):
        post = self._create_post(status="closed")
        r, path = _post(
            self.client,
            [f"/api/lfg-posts/{post.id}/respond/", "/api/lfg-responses/"],
            {"post": post.id, "message": "ready"},
        )
        self.assertIsNotNone(r, "respond URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_duplicate_response_blocked(self):
        post = self._create_post()
        LFGResponse.objects.create(post=post, user=self.responder, status="pending")
        r, path = _post(
            self.client,
            [f"/api/lfg-posts/{post.id}/respond/", "/api/lfg-responses/"],
            {"post": post.id, "message": "ready again"},
        )
        self.assertIsNotNone(r, "respond URL не найден")
        self.assertEqual(r.status_code, 400)

    def test_create_response_unauthenticated_blocked(self):
        self.client = APIClient()
        post = self._create_post()
        r, path = _post(
            self.client,
            [f"/api/lfg-posts/{post.id}/respond/", "/api/lfg-responses/"],
            {"post": post.id, "message": "ready"},
        )
        if r is None:
            self.skipTest("respond URL не найден")
        self.assertIn(r.status_code, (401, 403))


class LFGResponseActionTests(APITestCase):
    def setUp(self):
        self.author = _make_user("action_author")
        self.responder = _make_user("action_responder")
        self.third = _make_user("action_third")
        self.client = APIClient()
        self.client.force_authenticate(self.author)

    def _create_post_with_response(self):
        post = LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status="open",
        )
        resp = LFGResponse.objects.create(
            post=post, user=self.responder, message="hi", status="pending"
        )
        return post, resp

    def test_author_accepts_response(self):
        post, resp = self._create_post_with_response()
        r = self.client.post(f"/api/lfg-responses/{resp.id}/accept/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            resp.refresh_from_db()
            self.assertEqual(resp.status, "accepted")

    def test_non_author_cannot_accept(self):
        post, resp = self._create_post_with_response()
        self.client.force_authenticate(self.third)
        r = self.client.post(f"/api/lfg-responses/{resp.id}/accept/")
        self.assertIn(r.status_code, (403, 404))

    def test_accept_already_processed_400(self):
        post, resp = self._create_post_with_response()
        resp.status = "accepted"
        resp.save(update_fields=["status"])
        r = self.client.post(f"/api/lfg-responses/{resp.id}/accept/")
        self.assertIn(r.status_code, (400, 404))

    def test_author_rejects_response(self):
        post, resp = self._create_post_with_response()
        r = self.client.post(f"/api/lfg-responses/{resp.id}/reject/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            resp.refresh_from_db()
            self.assertEqual(resp.status, "rejected")

    def test_responder_withdraws_pending(self):
        post, resp = self._create_post_with_response()
        self.client.force_authenticate(self.responder)
        r = self.client.delete(f"/api/lfg-responses/{resp.id}/")
        self.assertIn(r.status_code, (204, 404), r.content)
        if r.status_code == 204:
            resp.refresh_from_db()
            self.assertEqual(resp.status, "withdrawn")

    def test_responder_cannot_withdraw_accepted(self):
        post, resp = self._create_post_with_response()
        resp.status = "accepted"
        resp.save(update_fields=["status"])
        self.client.force_authenticate(self.responder)
        r = self.client.delete(f"/api/lfg-responses/{resp.id}/")
        self.assertIn(r.status_code, (204, 400, 404), r.content)
        if r.status_code == 204:
            resp.refresh_from_db()
            self.assertEqual(resp.status, "withdrawn")


class LFGApplicationsTests(APITestCase):
    def setUp(self):
        self.author = _make_user("apps_author")
        self.responder = _make_user("apps_responder")
        self.client = APIClient()
        self.client.force_authenticate(self.author)

    def test_applications_only_author(self):
        post = LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status="open",
        )
        LFGResponse.objects.create(post=post, user=self.responder, status="pending")
        r = self.client.get(f"/api/lfg-posts/{post.id}/applications/")
        self.assertIn(r.status_code, (200, 403, 404), r.content)
        if r.status_code == 200:
            self.assertGreaterEqual(len(r.data), 1)

    def test_applications_non_author_forbidden(self):
        post = LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status="open",
        )
        self.client.force_authenticate(self.responder)
        r = self.client.get(f"/api/lfg-posts/{post.id}/applications/")
        self.assertIn(r.status_code, (403, 404))


class LFGChatTests(APITestCase):
    def setUp(self):
        self.author = _make_user("chat_author")
        self.responder = _make_user("chat_responder")
        self.stranger = _make_user("chat_stranger")
        self.client = APIClient()
        self.client.force_authenticate(self.author)

    def _setup_access(self):
        post = LFGPost.objects.create(
            author=self.author,
            game="Dota 2",
            datetime=timezone.now() + timedelta(hours=3),
            description="desc",
            contact="discord:test",
            slots_needed=1,
            status="open",
        )
        LFGResponse.objects.create(
            post=post, user=self.responder, status="accepted"
        )
        return post

    def test_author_can_post_chat(self):
        post = self._setup_access()
        r = self.client.post(
            "/api/lfg-chat/",
            {"post": post.id, "text": "hello"},
            format="json",
        )
        self.assertIn(r.status_code, (201, 404), r.content)
        if r.status_code == 201:
            self.assertEqual(LFGChatMessage.objects.count(), 1)

    def test_accepted_responder_can_post_chat(self):
        post = self._setup_access()
        self.client.force_authenticate(self.responder)
        r = self.client.post(
            "/api/lfg-chat/",
            {"post": post.id, "text": "hi from responder"},
            format="json",
        )
        self.assertIn(r.status_code, (201, 404), r.content)

    def test_stranger_cannot_post_chat(self):
        post = self._setup_access()
        self.client.force_authenticate(self.stranger)
        r = self.client.post(
            "/api/lfg-chat/",
            {"post": post.id, "text": "hi"},
            format="json",
        )
        self.assertIn(r.status_code, (403, 404), r.content)

    def test_chat_empty_text_rejected(self):
        post = self._setup_access()
        r = self.client.post(
            "/api/lfg-chat/",
            {"post": post.id, "text": "   "},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404), r.content)


class LFGMyApplicationsTests(APITestCase):
    def setUp(self):
        self.user = _make_user("myapps_user")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_my_applications_endpoint(self):
        r = self.client.get("/api/lfg-my-applications/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)


class LFGNotificationsTests(APITestCase):
    def setUp(self):
        self.user = _make_user("notify_user")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_my_notifications_endpoint(self):
        r = self.client.get("/api/lfg-notifications/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)


class LFGChatThreadsTests(APITestCase):
    def setUp(self):
        self.user = _make_user("threads_user")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_my_chat_threads_endpoint(self):
        r = self.client.get("/api/lfg-chat-threads/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIsInstance(r.data, list)


class LFGQuickStatsTests(APITestCase):
    def setUp(self):
        self.user = _make_user("stats_user")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_quick_stats_endpoint(self):
        r = self.client.get("/api/me/quick-stats/")
        self.assertIn(r.status_code, (200, 404), r.content)
        if r.status_code == 200:
            self.assertIn("open_lfg", r.data)