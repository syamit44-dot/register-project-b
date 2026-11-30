from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from .models import AccessKey, ProfileUser


@patch("app.views.verify_captcha", return_value=(True, None))
class WebAccountIdentityTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def signup(self, username, email):
        return self.api.post("/api/signup", dict(username=username, email=email, password="Strong123456",
                             country="Thailand", accessKey=AccessKey.objects.create().key,
                             captcha_token="test"), format="json")

    def test_signup_length_and_identity(self, _):
        for username in ["ABC", "A" * 21, "Farm_1"]:
            self.assertEqual(self.signup(username, "test@example.com").data["code"], "invalid_username")
        for username in ["Abc1", "A" * 20]:
            email = username.lower() + "@example.com"
            self.assertEqual(self.signup(username, email).status_code, 201)
            user = ProfileUser.objects.get(username__username=username).username
            self.assertEqual((user.username, user.email), (username, email))

    def test_conflicts_include_native_admins(self, _):
        User.objects.create_user(username="Staff1", email="staff@example.com", is_staff=True)
        self.assertEqual(self.signup("staff1", "new@example.com").data["code"], "username_taken")
        self.assertEqual(self.signup("Other1", "STAFF@example.com").data["code"], "email_taken")
        for name, email in [("staff1", ""), ("Other1", "STAFF@example.com")]:
            with self.assertRaises(IntegrityError), transaction.atomic():
                User.objects.create(username=name, email=email)

    @patch("app.views.create_refresh_token", return_value="refresh")
    @patch("app.views.create_access_token", return_value="access")
    def test_login_with_exact_username_or_email(self, *_):
        self.assertEqual(self.signup("Farm123", "farm@example.com").status_code, 201)
        for identifier, expected in [("Farm123", 200), ("farm123", 401), ("FARM@example.com", 200)]:
            response = self.api.post("/api/signin", dict(username=identifier, password="Strong123456",
                                     captcha_token="test"), format="json")
            self.assertEqual(response.status_code, expected)
            if expected == 200:
                self.assertEqual(response.data["username"], "Farm123")
                self.assertEqual(response.data["email"], "farm@example.com")
