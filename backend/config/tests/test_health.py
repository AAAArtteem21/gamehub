from django.test import TestCase, override_settings
from django.test.utils import setup_test_environment, teardown_test_environment
from django.db import connection

from config.urls import urlpatterns


class HealthCheckTests(TestCase):
    def test_health_url_exists(self):
        health_paths = [p for p in urlpatterns if "health" in str(p)]
        self.assertGreaterEqual(len(health_paths), 1, "health URL не найден в config.urls")

    def test_health_endpoint_ok(self):
        from django.test import Client
        client = Client()
        r = client.get("/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertEqual(r.json()["db"], "ok")

    def test_urls_include_all_apps(self):
        url_module = __import__("config.urls", fromlist=["urlpatterns"])
        patterns = url_module.urlpatterns
        app_namespaces = []
        for p in patterns:
            pattern_str = str(p)
            for app in ["users", "lfg", "profiles", "clans", "friends", "match_analysis"]:
                if app in pattern_str:
                    app_namespaces.append(app)
        expected = {"users", "lfg", "profiles", "clans", "friends", "match_analysis"}
        found = set(app_namespaces)
        missing = expected - found
        self.assertEqual(
            missing,
            set(),
            f"Отсутствуют URL приложений: {missing}",
        )