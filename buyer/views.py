from urllib.parse import quote

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render

from buyer.models import Application
from buyer.presentation import build_application_context
from buyer.services.invoice_pdf import render_invoice_pdf


def _application_queryset():
    return Application.objects.select_related("customer", "invoice").prefetch_related("items__offer")


def application_detail(request, pk=None):
    """Страница заявки. Без pk — первая заявка из БД (демо-точка входа)."""
    queryset = _application_queryset()
    if pk is None:
        application = queryset.order_by("id").first()
        if application is None:
            return render(request, "buyer/no_data.html", status=404)
    else:
        application = get_object_or_404(queryset, pk=pk)

    context = build_application_context(
        application,
        status=request.GET.get("status"),
        payment_status=request.GET.get("payment"),
    )
    context["seller"] = settings.SELLER
    return render(request, "buyer/application_detail.html", context)


def invoice_pdf(request, pk):
    """Отдаёт PDF-счёт, сгенерированный по данным заявки."""
    application = get_object_or_404(_application_queryset(), pk=pk)
    if getattr(application, "invoice", None) is None:
        raise Http404("Счёт по этой заявке ещё не сформирован")

    pdf_bytes = render_invoice_pdf(application)

    invoice = application.invoice
    ascii_name = f"invoice-{application.pk}.pdf"
    utf8_name = f"Счёт-{invoice.number}.pdf"
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(utf8_name)}'
    )
    return response


def healthz(request):
    return JsonResponse({"status": "ok"})
