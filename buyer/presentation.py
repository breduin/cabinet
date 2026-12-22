"""Подготовка данных для страницы заявки: статусная лента, действие покупателя, итоги.

Вынесено из views, чтобы логику статусов можно было отдельно покрыть тестами.
"""
from dataclasses import dataclass
from decimal import Decimal

from buyer.models import Application, SupplierOffer

ProcessingStatus = Application.ProcessingStatus
PaymentStatus = Application.PaymentStatus

STATUS_SEQUENCE = [
    ProcessingStatus.RECEIVED,
    ProcessingStatus.MATCHING,
    ProcessingStatus.INVOICED,
    ProcessingStatus.AWAITING_PAYMENT,
    ProcessingStatus.READY_FOR_SHIPPING,
]

STATUS_INFO: dict[str, dict[str, str]] = {
    ProcessingStatus.RECEIVED: {
        "short": "Заявка поступила и зарегистрирована.",
        "summary": "Мы получили вашу заявку и передали её менеджеру. Скоро начнём подбирать товары у поставщиков.",
        "next_step": "Дальше: менеджер проверит состав заявки и приступит к подбору товаров.",
    },
    ProcessingStatus.MATCHING: {
        "short": "Подбираем товары у поставщиков.",
        "summary": (
            "Идёт подбор товаров у поставщиков: проверяем наличие, цены и сроки отгрузки. "
            "Когда предложение будет готово, мы сформируем счёт."
        ),
        "next_step": "Дальше: после подбора всех позиций вы получите счёт на оплату.",
    },
    ProcessingStatus.INVOICED: {
        "short": "Счёт сформирован и готов к оплате.",
        "summary": (
            "Товары подобраны, счёт сформирован. Проверьте состав заявки и скачайте PDF-счёт — "
            "после оплаты заказ поступит на отгрузку."
        ),
        "next_step": "Дальше: оплатите счёт — мы подтвердим поступление средств и передадим заказ на отгрузку.",
    },
    ProcessingStatus.AWAITING_PAYMENT: {
        "short": "Счёт выставлен и ожидает оплаты.",
        "summary": (
            "Счёт сформирован и ожидает оплаты. После поступления средств заказ будет передан на отгрузку."
        ),
        "next_step": "Дальше: подтвердим оплату и сообщим сроки отгрузки.",
    },
    ProcessingStatus.READY_FOR_SHIPPING: {
        "short": "Оплата получена, заказ готов к отгрузке.",
        "summary": "Оплата получена. Заказ передан на склад и готовится к отгрузке по указанным срокам.",
        "next_step": "Дальше: отгрузим заказ и пришлём трек-номер / документы отгрузки.",
    },
}


@dataclass
class BuyerAction:
    required: bool
    title: str = ""
    text: str = ""
    cta: str = ""
    tone: str = "info"  # info | warning | success


def build_steps(current_status: str) -> list[dict[str, str]]:
    """Статусная лента: пройденные этапы, текущий и будущие."""
    try:
        current_index = STATUS_SEQUENCE.index(current_status)
    except ValueError:
        current_index = 0

    steps = []
    for index, code in enumerate(STATUS_SEQUENCE):
        if index < current_index:
            state = "done"
        elif index == current_index:
            state = "current"
        else:
            state = "upcoming"
        steps.append(
            {
                "code": code,
                "label": ProcessingStatus(code).label,
                "state": state,
                "short": STATUS_INFO[code]["short"],
            }
        )
    return steps


def build_buyer_action(
    application: Application,
    status: str,
    payment_status: str,
    pending_count: int,
) -> BuyerAction:
    """Что требуется от покупателя в текущем состоянии."""
    paid = payment_status == PaymentStatus.PAID

    if status == ProcessingStatus.READY_FOR_SHIPPING:
        if paid:
            return BuyerAction(
                required=False,
                title="Оплата получена",
                text="Спасибо! Мы получили оплату и обрабатываем заказ дальше.",
                tone="success",
            )
        return BuyerAction(
            required=False,
            title="Заказ готов к отгрузке",
            text="Действий с вашей стороны не требуется — мы сообщим об отгрузке.",
            tone="success",
        )

    if status in (ProcessingStatus.INVOICED, ProcessingStatus.AWAITING_PAYMENT):
        if paid:
            return BuyerAction(
                required=False,
                title="Действий с вашей стороны не требуется",
                text=(
                    "Оплата по счёту отражена в карточке заявки. "
                    "После подтверждения заказ перейдёт в «Готово к отгрузке»."
                ),
                tone="info",
            )
        invoice = getattr(application, "invoice", None)
        invoice_part = f" № {invoice.number}" if invoice is not None else ""
        return BuyerAction(
            required=True,
            title="Требуется действие: проверьте и оплатите счёт",
            text=(
                f"Счёт{invoice_part} сформирован. Проверьте состав заявки и скачайте счёт PDF, "
                "затем оплатите его по реквизитам."
            ),
            cta="Скачать счёт PDF",
            tone="warning",
        )

    if status == ProcessingStatus.MATCHING and pending_count:
        return BuyerAction(
            required=False,
            title="Действий с вашей стороны не требуется",
            text=(
                "Одна из позиций ещё подбирается у поставщиков. Мы сформируем счёт, "
                "как только подбор завершится."
            ),
            tone="info",
        )

    return BuyerAction(
        required=False,
        title="Действий с вашей стороны не требуется",
        text="Мы обрабатываем заявку и сообщим, когда потребуется ваше участие.",
        tone="info",
    )


def build_application_context(
    application: Application,
    *,
    status: str | None = None,
    payment_status: str | None = None,
) -> dict:
    """Контекст страницы заявки с учётом демо-переключения статусов."""
    effective_status = status or application.status
    if effective_status not in ProcessingStatus.values:
        effective_status = application.status

    effective_payment = payment_status or application.payment_status
    if effective_payment not in PaymentStatus.values:
        effective_payment = application.payment_status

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

    steps = build_steps(effective_status)
    # Для каждой ссылки демо-переключателя сохраняем второй параметр.
    status_links = [
        {
            "code": code,
            "label": label,
            "is_active": code == effective_status,
            "url": f"?status={code}&payment={effective_payment}",
        }
        for code, label in ProcessingStatus.choices
    ]
    payment_links = [
        {
            "code": code,
            "label": label,
            "is_active": code == effective_payment,
            "url": f"?status={effective_status}&payment={code}",
        }
        for code, label in PaymentStatus.choices
    ]

    invoice = getattr(application, "invoice", None)

    return {
        "application": application,
        "customer": application.customer,
        "items": items,
        "evaluated_items": evaluated_items,
        "pending_items": pending_items,
        "evaluated_count": len(evaluated_items),
        "pending_count": len(pending_items),
        "items_count": len(items),
        "total": total,
        "status": effective_status,
        "status_label": ProcessingStatus(effective_status).label,
        "status_info": STATUS_INFO[effective_status],
        "payment_status": effective_payment,
        "payment_label": PaymentStatus(effective_payment).label,
        "steps": steps,
        "action": build_buyer_action(
            application, effective_status, effective_payment, pending_count=len(pending_items)
        ),
        "invoice": invoice,
        "status_links": status_links,
        "payment_links": payment_links,
        "is_demo_override": (
            effective_status != application.status or effective_payment != application.payment_status
        ),
    }
