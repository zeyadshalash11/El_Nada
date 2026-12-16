from django.contrib.auth import logout
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views import View

from .forms import LoginForm


class UserLoginView(LoginView):
    template_name = 'auth/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self) -> str:
        redirect_to = self.get_redirect_url()
        return redirect_to or str(reverse_lazy('core:dashboard'))


class UserLogoutView(View):
    """
    Handles both GET and POST logout requests seamlessly and redirects to login.
    """
    def get(self, request, *args, **kwargs):
        logout(request)
        return redirect(reverse_lazy('accounts:login'))

    def post(self, request, *args, **kwargs):
        logout(request)
        return redirect(reverse_lazy('accounts:login'))
