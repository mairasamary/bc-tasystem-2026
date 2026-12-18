from django.contrib.auth.backends import BaseBackend
from users.models import CustomUser
import requests
from django_gauth import constants

UserModel = CustomUser


class GoogleAuthBackend(BaseBackend):
    """Custom Backend Server for Google auth"""

    def _get_access_token(self, code):
        """
        Return access_toke from code
        :param code: google Code from callback
        :return: User Instance
        """

        response = requests.post('https://oauth2.googleapis.com/token', data={
            "code": code,
            "client_id": constants.GOOGLE_CLIENT_ID,
            'client_secret': constants.GOOGLE_CLIENT_SECRET,
            "redirect_uri": constants.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code"
        }, timeout=10)
        payload = response.json() if response.ok else None
        return payload.get('access_token') if isinstance(payload, dict) else None

    def get_user(self, pk):
        """Returns a user instance """
        try:
            return UserModel.objects.get(pk=pk, is_active=True)
        except UserModel.DoesNotExist:
            return None

    def authenticate(self, request, code=None, **kwargs):
        """
        Authentication function for Custom google token verification
        parms:
            code - Google code received form view
        """
        if not code:
            return None
        try:
            token = self._get_access_token(code)
            if not token:
                return None
            response = requests.get(
                'https://www.googleapis.com/oauth2/v2/userinfo',
                headers={'Authorization': f'Bearer {token}'}, timeout=10)
            profile = response.json() if response.ok else None
        except (requests.RequestException, ValueError):
            return None
        if not isinstance(profile, dict) or profile.get('verified_email') is not True:
            return None
        email = profile.get('email')
        if not isinstance(email, str) or not email.strip():
            return None
        email = email.strip()
        try:
            user = UserModel.objects.get(email__iexact=email)
        except UserModel.MultipleObjectsReturned:
            return None
        except UserModel.DoesNotExist:
            user = UserModel.objects.create_user(
                email=email, password=None, professor=False,
                first_name=profile.get('given_name') or '',
                last_name=profile.get('family_name') or '',
            )
        return user if user.is_active else None
