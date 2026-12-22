from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Стандартный /admin не подключён: путь берётся из ADMIN_URL в .env.
    path(settings.ADMIN_URL, admin.site.urls),
    path("", include("buyer.urls")),
]
