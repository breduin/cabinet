"""Генерация PDF-счёта по данным заявки через WeasyPrint (HTML → PDF)."""
from decimal import Decimal

from django.conf import settings
from django.template.loader import render_to_string

from buyer.models import Application, SupplierOffer


def build_invoice_context(application: Application) -> dict:
    items = list(application.items.select_related("offer").order_by("position", "id"))
    evaluated_items = []
    pending_items = []
    for item in items:
        try:
            item.offer
        except SupplierOffer.DoesNotExist:
            pending_items.append(item)
        else:
            evaluated_items.append(item)
    total = sum((item.subtotal for item in evaluated_items), Decimal("0")).quantize(Decimal("0.01"))
    invoice = getattr(application, "invoice", None)

    return {
        "application": application,
        "customer": application.customer,
        "seller": settings.SELLER,
        "invoice": invoice,
        "items": evaluated_items,
        "pending_items": pending_items,
        "evaluated_count": len(evaluated_items),
        "items_count": len(items),
        "total": invoice.total if invoice is not None else total,
    }


def render_invoice_pdf(application: Application) -> bytes:
    """Рендерит HTML-шаблон счёта и возвращает байты PDF."""
    from weasyprint import HTML

    context = build_invoice_context(application)
    html = render_to_string("buyer/invoice_pdf.html", context)
    return HTML(string=html).write_pdf()
