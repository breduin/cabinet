"""Подготовка данных для страницы заявки: статусная лента, действие покупателя, итоги.

Вынесено из views, чтобы логику статусов можно было отдельно покрыть тестами.
"""
from dataclasses import dataclass
from decimal import Decimal

from buyer.models import Application, SupplierOffer

ProcessingStatus = Application.ProcessingStatus
PaymentStatus = Application.PaymentStatus


@dataclass(frozen=True)
class Banner:
    """Плашка над заявкой: что происходит и требуется ли действие покупателя."""

    required: bool
    title: str
    text: str
    tone: str = "info"  # info | warning | success
    cta: str = ""


@dataclass(frozen=True)
class State:
    """Этап обработки заявки — единый источник правды для ленты, текстов и плашки."""

    code: str
    short: str
    summary: str
    next_step: str
    banner: Banner
    # Варианты плашки для ситуаций, когда состояние оплаты/подбора меняет сообщение.
    banner_if_paid: Banner | None = None
    banner_if_pending: Banner | None = None

    @property
    def label(self) -> str:
        return ProcessingStatus(self.code).label


# Машина состояний заявки: порядок этапов и все связанные с ними тексты.
STATES: list[State] = [
    State(
        code=ProcessingStatus.RECEIVED,
        short="Заявка поступила и зарегистрирована.",
        summary=(
            "Мы получили вашу заявку и передали её менеджеру. "
            "Скоро начнём подбирать товары у поставщиков."
        ),
        next_step="Дальше: менеджер проверит состав заявки и приступит к подбору товаров.",
        banner=Banner(
            required=False,
            title="Действий с вашей стороны не требуется",
            text="Мы обрабатываем заявку и сообщим, когда потребуется ваше участие.",
            tone="info",
        ),
    ),
    State(
        code=ProcessingStatus.MATCHING,
        short="Подбираем товары у поставщиков.",
        summary=(
            "Идёт подбор товаров у поставщиков: проверяем наличие, цены и сроки отгрузки. "
            "Когда предложение будет готово, мы сформируем счёт."
        ),
        next_step="Дальше: после подбора всех позиций вы получите счёт на оплату.",
        banner=Banner(
            required=False,
            title="Действий с вашей стороны не требуется",
            text="Мы обрабатываем заявку и сообщим, когда потребуется ваше участие.",
            tone="info",
        ),
        banner_if_pending=Banner(
            required=False,
            title="Действий с вашей стороны не требуется",
            text=(
                "Одна из позиций ещё подбирается у поставщиков. Мы сформируем счёт, "
                "как только подбор завершится."
            ),
            tone="info",
        ),
    ),
    State(
        code=ProcessingStatus.INVOICED,
        short="Счёт сформирован и готов к оплате.",
        summary=(
            "Товары подобраны, счёт сформирован. Проверьте состав заявки и скачайте PDF-счёт — "
            "после оплаты заказ поступит на отгрузку."
        ),
        next_step="Дальше: оплатите счёт — мы подтвердим поступление средств и передадим заказ на отгрузку.",
        banner=Banner(
            required=True,
            title="Требуется действие: проверьте и оплатите счёт",
            text=(
                "Счёт{invoice_part} сформирован. Проверьте состав заявки и скачайте счёт PDF, "
                "затем оплатите его по реквизитам."
            ),
            tone="warning",
            cta="Скачать счёт PDF",
        ),
    ),
    State(
        code=ProcessingStatus.AWAITING_PAYMENT,
        short="Счёт выставлен и ожидает оплаты.",
        summary=(
            "Счёт сформирован и ожидает оплаты. После поступления средств заказ будет передан на отгрузку."
        ),
        next_step="Дальше: подтвердим оплату и сообщим сроки отгрузки.",
        banner=Banner(
            required=True,
            title="Требуется действие: оплатите счёт",
            text=(
                "Счёт{invoice_part} ожидает оплаты. Скачайте счёт PDF и оплатите его по реквизитам — "
                "после поступления средств заказ перейдёт в «Готово к отгрузке»."
            ),
            tone="warning",
            cta="Скачать счёт PDF",
        ),
    ),
    State(
        code=ProcessingStatus.READY_FOR_SHIPPING,
        short="Оплата получена, заказ готов к отгрузке.",
        summary="Оплата получена. Заказ передан на склад и готовится к отгрузке по указанным срокам.",
        next_step="Дальше: отгрузим заказ и пришлём трек-номер / документы отгрузки.",
        banner=Banner(
            required=False,
            title="Заказ готов к отгрузке",
            text="Действий с вашей стороны не требуется — мы сообщим об отгрузке.",
            tone="success",
        ),
        banner_if_paid=Banner(
            required=False,
            title="Оплата получена",
            text="Спасибо! Мы получили оплату и обрабатываем заказ дальше.",
            tone="success",
        ),
    ),
]

STATES_BY_CODE: dict[str, State] = {state.code: state for state in STATES}


@dataclass
class BuyerAction:
    required: bool
    title: str = ""
    text: str = ""
    cta: str = ""
    tone: str = "info"  # info | warning | success


def get_state(status: str) -> State:
    """Этап по коду статуса; неизвестный код трактуется как первый этап."""
    return STATES_BY_CODE.get(status, STATES[0])


def resolve_banner(state: State, *, paid: bool, pending_count: int) -> Banner:
    """Плашка для состояния с учётом незавершённого подбора и факта оплаты."""
    if pending_count and state.banner_if_pending is not None:
        return state.banner_if_pending
    if paid and state.banner_if_paid is not None:
        return state.banner_if_paid
    return state.banner


def build_steps(current_status: str) -> list[dict[str, str]]:
    """Статусная лента: пройденные этапы, текущий и будущие."""
    current_code = get_state(current_status).code
    current_index = next(index for index, state in enumerate(STATES) if state.code == current_code)

    steps = []
    for index, state in enumerate(STATES):
        if index < current_index:
            step_state = "done"
        elif index == current_index:
            step_state = "current"
        else:
            step_state = "upcoming"
        steps.append(
            {
                "code": state.code,
                "label": state.label,
                "state": step_state,
                "short": state.short,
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
    state = get_state(status)
    banner = resolve_banner(
        state,
        paid=payment_status == PaymentStatus.PAID,
        pending_count=pending_count,
    )
    invoice = getattr(application, "invoice", None)
    invoice_part = f" № {invoice.number}" if invoice is not None else ""
    return BuyerAction(
        required=banner.required,
        title=banner.title,
        text=banner.text.format(invoice_part=invoice_part),
        cta=banner.cta,
        tone=banner.tone,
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

    state = get_state(effective_status)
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
        "status_label": state.label,
        "status_info": state,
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
