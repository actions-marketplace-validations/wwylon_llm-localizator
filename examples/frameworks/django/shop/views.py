from django.shortcuts import render
from django.utils.translation import gettext_lazy as _

TITLE = _("Welcome to your dashboard")


def dashboard(request):
    return render(request, "shop/dashboard.html", {"title": TITLE})
