import secrets
from django.http import HttpResponseBadRequest
from django.http.response import HttpResponseRedirect
from django.shortcuts import redirect
from . import constants
from django.contrib.auth import authenticate, login
from .backends import GoogleAuthBackend
from django.contrib import messages


def google_login(request):
    state = secrets.token_urlsafe(32)
    request.session["google_state"] = state
    return HttpResponseRedirect(f"{constants.GOOGLE_LOGIN_REDIRECT_URI}&state={state}")


def google_callback(request):
    expected = request.session.pop("google_state", None)
    supplied = request.GET.get("state", "")
    if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
        return HttpResponseBadRequest("Sign-in expired. Please start again.")
    if 'error' in request.GET or not request.GET.get('code'):
        return redirect('dashboard')

    if 'code' in request.GET:
        user = authenticate(request, code=request.GET.get(
            'code'), backend=GoogleAuthBackend)
        if user:
            login(request, user=user)
            if user.student_needs_profile_welcome():
                return redirect("profile_welcome")
        else:
            messages.error(request, "You are not Authorized to Login ")
        return redirect("dashboard")
