from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .models import LoginRateLimit, ProfileUser
from .views import SignInRateThrottle


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'], FRONTEND_ORIGINS=['http://localhost:5173'])
class SignInRateLimitTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        user = User.objects.create_user(username='First', email='first@example.com', password='correct')
        ProfileUser.objects.create(username=user)
        for target, result in [('verify_captcha', (True, None)), ('create_access_token', 'test-access'), ('create_refresh_token', 'test-refresh')]:
            patcher = patch('app.views.' + target, return_value=result)
            patcher.start()
            self.addCleanup(patcher.stop)

    def login(self, username='First', password='wrong', ip='192.0.2.1', admin=False, client=None):
        return (client or self.client).post('/api/signin/admin' if admin else '/api/signin',
            dict(username=username, password=password, captcha_token='test'), format='json', REMOTE_ADDR=ip)

    def test_browser_combines_accounts_ips_and_entry_points(self):
        for index in range(5):
            self.assertEqual(self.login(username=f'Unknown{index}', ip=f'192.0.2.{index}', admin=bool(index % 2)).status_code, 401)
        response = self.login(password='correct')
        self.assertEqual(response.status_code, 429)
        self.assertTrue(0 < int(response['Retry-After']) <= 300)
        self.assertEqual(response.data, {'message': 'Please try again later.'})
        self.assertEqual(LoginRateLimit.objects.get().attempts, 5)

    def test_other_browser_on_same_ip_has_own_limit(self):
        for _ in range(5):
            self.login()
        self.assertEqual(self.login().status_code, 429)
        self.assertEqual(self.login(password='correct', client=APIClient()).status_code, 200)
        self.assertEqual(LoginRateLimit.objects.count(), 2)

    def test_success_and_logout_do_not_reset_browser_limit(self):
        for _ in range(5):
            self.assertEqual(self.login(password='correct').status_code, 200)
        self.assertEqual(self.client.post('/api/logout').status_code, 200)
        self.assertEqual(self.login(password='correct').status_code, 429)

    def test_cookie_survives_new_client_and_ip_change(self):
        self.login()
        next_client = APIClient()
        next_client.cookies[SignInRateThrottle.cookie_name] = self.client.cookies[SignInRateThrottle.cookie_name].value
        self.assertEqual(self.login(client=next_client, ip='198.51.100.1').status_code, 401)
        self.assertEqual(LoginRateLimit.objects.get().attempts, 2)

    def test_window_expires_without_blocked_requests_extending_it(self):
        for _ in range(5):
            self.login()
        started = timezone.now() - timedelta(seconds=181)
        LoginRateLimit.objects.update(window_started_at=started)
        response = self.login()
        self.assertEqual(response.status_code, 429)
        self.assertTrue(0 < int(response['Retry-After']) <= 120)
        self.assertEqual(LoginRateLimit.objects.get().window_started_at, started)
        LoginRateLimit.objects.update(window_started_at=timezone.now() - timedelta(seconds=301))
        self.assertEqual(self.login().status_code, 401)
        self.assertEqual(LoginRateLimit.objects.get().attempts, 1)

    def test_captcha_failures_and_invalid_payload_count(self):
        with patch('app.views.verify_captcha', return_value=(False, 'Invalid CAPTCHA')):
            self.assertEqual(self.login().status_code, 403)
        self.assertEqual(self.client.post('/api/signin', [], format='json').status_code, 400)
        self.assertEqual(LoginRateLimit.objects.get().attempts, 2)

    def test_signed_cookie_is_http_only(self):
        cookie = self.login().cookies[SignInRateThrottle.cookie_name]
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')
        self.assertEqual(cookie['max-age'], 30 * 24 * 60 * 60)

    def test_tampered_cookie_is_replaced(self):
        self.login()
        original = self.client.cookies[SignInRateThrottle.cookie_name].value
        self.client.cookies[SignInRateThrottle.cookie_name] = original + 'tampered'
        self.assertEqual(self.login().status_code, 401)
        self.assertNotEqual(self.client.cookies[SignInRateThrottle.cookie_name].value, original + 'tampered')
        self.assertEqual(LoginRateLimit.objects.count(), 2)

    @override_settings(FRONTEND_ORIGINS=['https://frontend.example.org'])
    def test_cross_site_cookie_uses_secure_flags(self):
        cookie = self.login().cookies[SignInRateThrottle.cookie_name]
        self.assertTrue(cookie['secure'])
        self.assertEqual(cookie['samesite'], 'None')

    def test_credential_failures_share_one_message(self):
        for username, password, admin in [
            ('First', 'wrong', False), ('Missing', 'correct', False),
            ('', 'correct', False), ('First', '', False), ('First', 'correct', True),
        ]:
            with self.subTest(username=username, admin=admin):
                response = self.login(username=username, password=password, admin=admin)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.data['code'], 'invalid_credentials')
                self.assertEqual(response.data['message'], 'Incorrect username or password.')

    def test_configured_limit(self):
        limit = SignInRateThrottle()
        self.assertEqual((limit.num_requests, limit.duration), (5, 300))


class AuthPayloadTests(TestCase):
    def test_public_auth_endpoints_reject_non_objects(self):
        for path in ['/api/signin', '/api/signup', '/api/check-key']:
            for body in [[], 'invalid', 123, False]:
                with self.subTest(path=path, body=body):
                    response = APIClient().post(path, body, format='json')
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.data['code'], 'invalid_request')
