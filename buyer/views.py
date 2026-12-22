from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode

from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from buyer.models import Application, ApplicationItem, Invoice
from buyer.presentation import build_application_context
from buyer.services.invoice_pdf import render_invoice_pdf
from buyer.templatetags.formatting import rub

MAX_QUANTITY = 999_999


def _application_queryset():
    return Application.objects.select_related("customer", "invoice").prefetch_related("items__offer")


def _is_ajax(request) -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _json_error(message: str, *, quantity: int | None = None):
    payload = {"ok": False, "error": message}
    if quantity is not None:
        payload["quantity"] = quantity
    return JsonResponse(payload, status=400)


def application_detail(request, pk=None):
    """Страница заявки. Без pk — первая заявка из БД (демо-точка входа)."""
    queryset = _application_queryset()
    if pk is None:
        application = queryset.order_by("id").first()
        if application is None:
            return render(request, "buyer/no_data.html", status=404)
    else:
        application = get_object_or_404(queryset, pk=pk)

    context = build_application_context(application, status=request.GET.get("status"))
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


def _post_status(request, application) -> str:
    """Эффективный статус из POST (демо-переключатель сохраняется при правках)."""
    status = request.POST.get("status") or application.status
    if status not in Application.ProcessingStatus.values:
        status = application.status
    return status


def _items_are_editable(status: str) -> bool:
    return status == Application.ProcessingStatus.INVOICED


def _redirect_back(application, status: str):
    url = reverse("buyer:application-detail", args=[application.pk])
    return redirect(f"{url}?{urlencode({'status': status})}")


def _sync_invoice_total(application: Application) -> None:
    invoice = Invoice.objects.filter(application=application).first()
    if invoice is not None:
        invoice.total = application.estimated_total
        invoice.save(update_fields=["total"])


def _parse_quantity(raw_value: str) -> int | None:
    raw = (raw_value or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    if value != value.to_integral_value():
        return None
    quantity = int(value)
    if quantity <= 0 or quantity > MAX_QUANTITY:
        return None
    return quantity


@require_POST
def item_update_quantity(request, pk, item_id):
    """Меняет количество позиции — доступно только на этапе «Подбор завершён»."""
    application = get_object_or_404(Application, pk=pk)
    status = _post_status(request, application)
    ajax = _is_ajax(request)

    item = get_object_or_404(ApplicationItem, pk=item_id, application=application)
    if not _items_are_editable(status):
        error = "Изменять состав можно только на этапе «Подбор завершён»"
        if ajax:
            return _json_error(error, quantity=item.quantity)
        return HttpResponseBadRequest(error)

    quantity = _parse_quantity(request.POST.get("quantity", ""))
    if quantity is None:
        error = "Количество должно быть целым числом больше нуля"
        if ajax:
            return _json_error(error, quantity=item.quantity)
        messages.error(request, error)
        return _redirect_back(application, status)

    item.quantity = quantity
    item.save(update_fields=["quantity"])
    _sync_invoice_total(application)
    message = f"Количество по позиции № {item.position} обновлено"

    if ajax:
        return JsonResponse(
            {
                "ok": True,
                "item_id": item.pk,
                "quantity": item.quantity,
                "subtotal": rub(item.subtotal),
                "total": rub(application.estimated_total),
                "message": message,
            }
        )

    messages.success(request, message)
    return _redirect_back(application, status)


@require_POST
def item_delete(request, pk, item_id):
    """Удаляет позицию заявки — доступно только на этапе «Подбор завершён»."""
    application = get_object_or_404(Application, pk=pk)
    status = _post_status(request, application)
    if not _items_are_editable(status):
        return HttpResponseBadRequest("Изменять состав можно только на этапе «Подбор завершён»")

    item = get_object_or_404(ApplicationItem, pk=item_id, application=application)
    position = item.position
    item.delete()

    for index, remaining in enumerate(
        list(application.items.order_by("position", "id")),
        start=1,
    ):
        if remaining.position != index:
            remaining.position = index
            remaining.save(update_fields=["position"])

    _sync_invoice_total(application)
    messages.success(request, f"Позиция № {position} удалена из заявки")
    return _redirect_back(application, status)


def healthz(request):
    return JsonResponse({"status": "ok"})
