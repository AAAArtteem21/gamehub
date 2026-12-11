from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient


class CookieAuthenticationCsrfTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="csrf_user",
            password="pass12345",
        )
        self.token = Token.objects.create(user=self.user)
        self.client = APIClient(enforce_csrf_checks=True)
        self.client.cookies["gh_auth_token"] = self.token.key

    def test_cookie_auth_requires_csrf_token_for_unsafe_request(self):
        response = self.client.post(
            "/api/notifications/read/",
            {"ids": []},
            format="json",
        )
        assert response.status_code == 403

    def test_csrf_endpoint_returns_token_and_cookie_auth_uses_it(self):
        csrf_response = self.client.get("/api/csrf/")
        csrf_token = csrf_response.json()["csrfToken"]

        response = self.client.post(
            "/api/notifications/read/",
            {"ids": []},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        assert response.status_code == 200

    def test_authorization_token_does_not_require_csrf(self):
        self.client.cookies.pop("gh_auth_token", None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

        response = self.client.post(
            "/api/notifications/read/",
            {"ids": []},
            format="json",
        )

        assert response.status_code == 200

    @patch("apps.users.views.get_user")
    def test_steam_redirect_does_not_expose_token_in_url(self, get_user):
        get_user.return_value = self.user

        response = self.client.get("/api/auth/steam/complete/")

        assert response.status_code == 302
        assert "token=" not in response["Location"]
        assert response.cookies["gh_auth_token"].value == self.token.key
