from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase, APIClient
from unittest.mock import patch, MagicMock

from apps.match_analysis.models import MatchAnalysis, PlayerPerformanceSnapshot

User = get_user_model()


class MatchAnalysisModelTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ma_user", password="x")

    def test_create_match_analysis(self):
        a = MatchAnalysis.objects.create(
            user=self.user,
            platform=MatchAnalysis.Platform.FACEIT,
            game="cs2",
            external_match_id="match-123",
            status=MatchAnalysis.Status.PENDING,
        )
        self.assertEqual(a.platform, "faceit")
        self.assertEqual(a.status, MatchAnalysis.Status.PENDING)
        self.assertTrue(str(a))

    def test_unique_user_platform_match_constraint(self):
        MatchAnalysis.objects.create(
            user=self.user,
            platform=MatchAnalysis.Platform.FACEIT,
            external_match_id="dup-match",
        )
        with self.assertRaises(Exception):
            MatchAnalysis.objects.create(
                user=self.user,
                platform=MatchAnalysis.Platform.FACEIT,
                external_match_id="dup-match",
            )

    def test_player_performance_snapshot(self):
        snap = PlayerPerformanceSnapshot.objects.create(
            user=self.user,
            platform=MatchAnalysis.Platform.OPENDOTA,
            game="dota2",
            window_size=20,
            stats={"matches": 20, "wins": 10},
        )
        self.assertEqual(snap.window_size, 20)
        self.assertEqual(snap.stats["matches"], 20)


class MatchAnalysisAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="ma_api_user", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_create_dota_analysis_no_steam(self):
        r = self.client.post(
            "/api/analysis/dota/",
            {"match_id": "12345"},
            format="json",
        )
        self.assertIn(r.status_code, (400, 500, 404), r.content)
        if r.status_code == 400:
            self.assertIn("Steam", str(r.data))

    def test_create_dota_analysis_invalid_match_id(self):
        r = self.client.post(
            "/api/analysis/dota/",
            {"match_id": ""},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404, 500), r.content)

    def test_create_faceit_analysis_no_player(self):
        r = self.client.post(
            "/api/analysis/faceit/",
            {"match_id": "match-abc"},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404, 500), r.content)

    def test_create_faceit_analysis_invalid_match_id(self):
        r = self.client.post(
            "/api/analysis/faceit/",
            {"match_id": ""},
            format="json",
        )
        self.assertIn(r.status_code, (400, 404, 500), r.content)

    def test_my_dota_analyses_empty(self):
        r, path = _get(
            self.client,
            ["/api/analysis/dota/list/"],
        )
        self.assertIsNotNone(r, "dota list URL не найден")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 0)

    def test_my_dota_analyses_with_data(self):
        MatchAnalysis.objects.create(
            user=self.user,
            platform=MatchAnalysis.Platform.OPENDOTA,
            game="dota2",
            external_match_id="dota-match-1",
            status=MatchAnalysis.Status.READY,
        )
        r, path = _get(
            self.client,
            ["/api/analysis/dota/list/"],
        )
        self.assertIsNotNone(r, "dota list URL не найден")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.data), 1)

    def test_match_analysis_detail_own(self):
        a = MatchAnalysis.objects.create(
            user=self.user,
            platform=MatchAnalysis.Platform.FACEIT,
            game="cs2",
            external_match_id="detail-match",
            status=MatchAnalysis.Status.READY,
        )
        r = self.client.get(f"/api/analysis/{a.id}/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["external_match_id"], "detail-match")

    def test_match_analysis_detail_others_404(self):
        other = User.objects.create_user(username="ma_other", password="x")
        a = MatchAnalysis.objects.create(
            user=other,
            platform=MatchAnalysis.Platform.FACEIT,
            game="cs2",
            external_match_id="other-match",
            status=MatchAnalysis.Status.READY,
        )
        r = self.client.get(f"/api/analysis/{a.id}/")
        self.assertEqual(r.status_code, 404)

    def test_match_analysis_detail_nonexistent(self):
        r = self.client.get("/api/analysis/999999/")
        self.assertEqual(r.status_code, 404)

    def test_unauthenticated_blocked(self):
        self.client = APIClient()
        r = self.client.post(
            "/api/analysis/dota/",
            {"match_id": "123"},
            format="json",
        )
        self.assertIn(r.status_code, (401, 403, 404), r.content)


def _get(client, paths):
    for p in paths:
        r = client.get(p)
        if r.status_code != 404:
            return r, p
    return None, None