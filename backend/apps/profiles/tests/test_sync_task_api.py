from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APITestCase
from unittest.mock import patch

from apps.profiles.models import GameAccount


class GameAccountSyncTaskTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(
            username="sync_user",
            password="pass12345",
        )
        self.account = GameAccount.objects.create(
            user=self.user,
            platform="faceit",
            external_id="sync-account",
        )
        self.client.force_authenticate(self.user)

    def tearDown(self):
        cache.clear()

    @patch("apps.profiles.views.sync_single_account.delay")
    def test_sync_endpoint_enqueues_celery_task(self, enqueue_task):
        response = self.client.post(
            reverse("gameaccount-sync", args=[self.account.pk])
        )

        self.assertEqual(response.status_code, 202)
        enqueue_task.assert_called_once_with(self.account.pk)
