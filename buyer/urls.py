from django.urls import path

from buyer import views

app_name = "buyer"

urlpatterns = [
    path("", views.application_detail, name="application-current"),
    path("applications/<int:pk>/", views.application_detail, name="application-detail"),
    path("applications/<int:pk>/invoice.pdf", views.invoice_pdf, name="application-invoice"),
    path(
        "applications/<int:pk>/items/<int:item_id>/quantity/",
        views.item_update_quantity,
        name="item-quantity",
    ),
    path(
        "applications/<int:pk>/items/<int:item_id>/delete/",
        views.item_delete,
        name="item-delete",
    ),
    path("healthz/", views.healthz, name="healthz"),
]
