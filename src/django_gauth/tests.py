from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.urls import reverse


class SignInTests(TestCase):
    @patch('django_gauth.views.authenticate', return_value=None)
    def test_login_state_is_session_bound_and_single_use(self, authenticate):
        callback = reverse('django_gauth:login_callback')
        response = self.client.get(reverse('django_gauth:login'))
        state = parse_qs(urlsplit(response.url).query)['state'][0]
        params = {'state': state, 'code': 'test'}
        self.assertEqual(self.client_class().get(callback, params).status_code, 400)
        authenticate.assert_not_called()
        self.assertEqual(self.client.get(callback, params).status_code, 302)
        self.assertEqual(self.client.get(callback, params).status_code, 400)
        authenticate.assert_called_once()

    @patch('django_gauth.views.authenticate')
    def test_callback_rejects_missing_state(self, authenticate):
        self.assertEqual(self.client.get(reverse('django_gauth:login_callback'),
                                         {'code': 'test'}).status_code, 400)
        authenticate.assert_not_called()

    def test_logout_requires_post(self):
        self.assertEqual(self.client.get(reverse('users:logout')).status_code, 405)
        self.assertEqual(self.client.post(reverse('users:logout')).status_code, 302)
