"""Подготовка данных для страницы заявки: статусная лента, действие покупателя, итоги.

Вынесено из views, чтобы логику статусов можно было отдельно покрыть тестами.
"""
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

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
class InvoiceButton:
    """Кнопка счёта в карточке «Итог и счёт»."""

    label: str
    mode: str  # disabled | download | noop


@dataclass(frozen=True)
class State:
    """Этап обработки заявки — единый источник правды для ленты, текстов и плашки."""

    code: str
    short: str
    summary: str
    next_step: str
    banner: Banner
    show_total: bool
    show_invoice: bool
    invoice_button: InvoiceButton
    total_note: str
    items_note: str
    editable_items: bool = False
    # Варианты плашки для ситуаций, когда состояние оплаты/подбора меняет сообщение.
    banner_if_paid: Banner | None = None
    banner_if_pending: Banner | None = None

    @property
    def label(self) -> str:
        return ProcessingStatus(self.code).label


# Машина состояний заявки: порядок этапов и все связанные с ними тексты и элементы.
STATES: list[State] = [
    State(
        code=ProcessingStatus.RECEIVED,
        short="Заявка поступила и зарегистрирована.",
        summary=(
            "Мы получили вашу заявку и передали её менеджеру. "
            "Подбор товаров у поставщиков ещё не начат."
        ),
        next_step="Дальше: менеджер проверит состав заявки и начнёт подбор товаров.",
        banner=Banner(
            required=False,
            title="Заявка получена",
            text=(
                "Мы получили вашу заявку. Подбор товаров у поставщиков начнётся в ближайшее время — "
                "цены и счёт появятся после подбора."
            ),
            tone="info",
        ),
        show_total=False,
        show_invoice=False,
        invoice_button=InvoiceButton("Сформировать и скачать счёт", "disabled"),
        total_note="Цена и счёт формируются: появятся после выбора поставщиков.",
        items_note="Цены и предложения поставщиков появятся после завершения подбора.",
    ),
    State(
        code=ProcessingStatus.MATCHING,
        short="Подбираем товары у поставщиков.",
        summary=(
            "Идёт подбор товаров у поставщиков: проверяем наличие, цены и сроки отгрузки. "
            "Когда подбор завершится, сформируем счёт."
        ),
        next_step="Дальше: после подбора всех позиций вы получите счёт на оплату.",
        banner=Banner(
            required=False,
            title="Идёт подбор товаров",
            text=(
                "Подбираем товары у поставщиков и проверяем цены. Цена и счёт формируются — "
                "они появятся, когда подбор завершится."
            ),
            tone="info",
        ),
        banner_if_pending=Banner(
            required=False,
            title="Идёт подбор товаров",
            text=(
                "Одна из позиций ещё подбирается у поставщиков. Цена и счёт формируются — "
                "сформируем счёт, как только подбор завершится."
            ),
            tone="info",
        ),
        show_total=False,
        show_invoice=False,
        invoice_button=InvoiceButton("Сформировать и скачать счёт", "disabled"),
        total_note="Цена и счёт формируются.",
        items_note="В итог войдут только позиции с предложением; после подбора сумма будет пересчитана.",
    ),
    State(
        code=ProcessingStatus.INVOICED,
        short="Подбор завершён, все товары подобраны.",
        summary=(
            "Все товары подобраны. Проверьте состав заявки и количество, "
            "затем сформируйте счёт."
        ),
        next_step=(
            "Дальше: сформируйте и скачайте счёт, оплатите его — "
            "после оплаты заказ передадим на сборку."
        ),
        banner=Banner(
            required=True,
            title="Подбор завершён",
            text=(
                "Подтвердите выбор товаров и сформируйте счёт — после этого его можно будет оплатить."
            ),
            tone="warning",
            cta="Сформировать и скачать счёт",
        ),
        show_total=True,
        show_invoice=True,
        invoice_button=InvoiceButton("Сформировать и скачать счёт", "download"),
        total_note="Проверьте состав заявки и сформируйте счёт.",
        items_note=(
            "Вы можете изменить количество или удалить позицию — итог и счёт пересчитаются автоматически."
        ),
        editable_items=True,
    ),
    State(
        code=ProcessingStatus.AWAITING_PAYMENT,
        short="Счёт выставлен и ожидает оплаты.",
        summary=(
            "Счёт сформирован и ожидает оплаты. После поступления средств заказ будет передан на сборку."
        ),
        next_step="Дальше: подтвердим оплату, соберём заказ и сообщим дату отгрузки.",
        banner=Banner(
            required=True,
            title="Требуется действие: оплатите счёт",
            text=(
                "Счёт{invoice_part} ожидает оплаты. Скачайте счёт PDF и оплатите его по реквизитам — "
                "после поступления средств заказ перейдёт в «Собирается»."
            ),
            tone="warning",
            cta="Скачать PDF",
        ),
        show_total=True,
        show_invoice=True,
        invoice_button=InvoiceButton("Скачать PDF", "download"),
        total_note="Счёт сформирован и ожидает оплаты.",
        items_note="Состав заявки зафиксирован и не может быть изменён.",
    ),
    State(
        code=ProcessingStatus.ASSEMBLING,
        short="Собираем заказ на складе.",
        summary=(
            "Оплата получена, заказ собирается на складе: часть товаров уже собрана, "
            "остальные ожидаются в течение 1–3 дней."
        ),
        next_step="Дальше: когда все товары будут собраны, сообщим дату отгрузки.",
        banner=Banner(
            required=False,
            title="Заказ собирается",
            text=(
                "Часть товаров уже собрана, остальные ожидаются в течение 1–3 дней. "
                "Мы сообщим, когда заказ будет готов к отгрузке."
            ),
            tone="info",
        ),
        show_total=True,
        show_invoice=True,
        invoice_button=InvoiceButton("Скачать PDF", "download"),
        total_note="Счёт сформирован и оплачен.",
        items_note="Напротив каждой позиции указано, собрана она уже или сколько дней ещё ожидается.",
    ),
    State(
        code=ProcessingStatus.READY_FOR_SHIPPING,
        short="Заказ собран и готов к отгрузке.",
        summary="Все товары собраны. Заказ готов к отгрузке.",
        next_step="Дальше: отгрузим заказ и сообщим об отгрузке.",
        banner=Banner(
            required=False,
            title="Готово к отгрузке",
            text="Товары будут отгружены {ship_date}.",
            tone="success",
        ),
        banner_if_paid=Banner(
            required=False,
            title="Готово к отгрузке",
            text="Оплата получена. Товары будут отгружены {ship_date}.",
            tone="success",
        ),
        show_total=True,
        show_invoice=True,
        invoice_button=InvoiceButton("Скачать PDF", "download"),
        total_note="Счёт сформирован и оплачен.",
        items_note="Все позиции собраны и готовы к отгрузке.",
    ),
    State(
        code=ProcessingStatus.SHIPPED,
        short="Заказ отгружен.",
        summary="Заказ отгружен и передан в доставку.",
        next_step="Дальше: документы по отгрузке будут доступны в личном кабинете.",
        banner=Banner(
            required=False,
            title="Отгружено",
            text="Заказ отгружен. Документы по отгрузке будут доступны в личном кабинете.",
            tone="success",
        ),
        show_total=True,
        show_invoice=True,
        invoice_button=InvoiceButton("Получить документы", "noop"),
        total_note="Счёт сформирован и оплачен.",
        items_note="Все позиции отгружены.",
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


@dataclass(frozen=True)
class ItemView:
    """Позиция заявки в том виде, в каком её нужно показать на текущем этапе."""

    item_id: int
    position: int
    customer_name: str
    quantity: Decimal
    unit: str
    offer: SupplierOffer | None
    show_offer: bool
    show_prices: bool
    unit_price: Decimal | None
    subtotal: Decimal | None
    shipment_term: str
    badge: str
    badge_tone: str
    note: str
    empty_sum_label: str = "уточняется"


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


def tomorrow_ship_date() -> str:
    """Дата отгрузки «на завтра» в формате ДД.ММ.ГГГГ (часовой пояс проекта)."""
    return (timezone.localdate() + timedelta(days=1)).strftime("%d.%m.%Y")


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
    *,
    ship_date: str | None = None,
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
        text=banner.text.format(
            invoice_part=invoice_part,
            ship_date=ship_date or tomorrow_ship_date(),
        ),
        cta=banner.cta,
        tone=banner.tone,
    )


def _get_offer(item) -> SupplierOffer | None:
    try:
        return item.offer
    except SupplierOffer.DoesNotExist:
        return None


def _days_word(days: int) -> str:
    return "дня" if days % 10 == 1 and days % 100 != 11 else "дней"


def _build_item_view(item, offer: SupplierOffer | None, status: str) -> ItemView:
    base = {
        "item_id": item.pk,
        "position": item.position,
        "customer_name": item.customer_name,
        "quantity": item.quantity,
        "unit": item.unit,
        "offer": offer,
        "shipment_term": offer.shipment_term if offer is not None else "",
    }

    if status == ProcessingStatus.RECEIVED:
        # До выбора поставщика никаких цен и предложений не показываем.
        return ItemView(
            **base,
            show_offer=False,
            show_prices=False,
            unit_price=None,
            subtotal=None,
            badge="Заявка",
            badge_tone="gray",
            note="После выбора поставщика",
            empty_sum_label="—",
        )

    if status == ProcessingStatus.MATCHING:
        if offer is not None and offer.is_ready:
            return ItemView(
                **base,
                show_offer=True,
                show_prices=True,
                unit_price=offer.unit_price,
                subtotal=item.subtotal,
                badge="",
                badge_tone="blue",
                note="",
            )
        return ItemView(
            **base,
            show_offer=False,
            show_prices=False,
            unit_price=None,
            subtotal=None,
            badge="Подбираем товар",
            badge_tone="amber",
            note="Поставщик ещё не выбран — цена появится после подбора",
        )

    # Начиная с «Подбор завершён» все позиции должны иметь предложение и цену.
    if offer is None:
        return ItemView(
            **base,
            show_offer=False,
            show_prices=False,
            unit_price=None,
            subtotal=None,
            badge="Уточняется",
            badge_tone="amber",
            note="Предложение поставщика уточняется",
        )

    priced = {
        **base,
        "show_offer": True,
        "show_prices": True,
        "unit_price": offer.unit_price,
        "subtotal": item.subtotal,
    }

    if status == ProcessingStatus.ASSEMBLING:
        if offer.ready_days <= 0:
            badge, tone, note = "Собрано", "green", "Товар собран на складе"
        else:
            badge = f"Ожидается в течение {offer.ready_days} {_days_word(offer.ready_days)}"
            tone, note = "amber", "Товар ещё не собран на складе"
        return ItemView(**priced, badge=badge, badge_tone=tone, note=note)

    if status == ProcessingStatus.READY_FOR_SHIPPING:
        return ItemView(
            **priced,
            badge="Готово к отгрузке",
            badge_tone="green",
            note="Товар собран и готов к отгрузке",
        )

    if status == ProcessingStatus.SHIPPED:
        return ItemView(
            **priced,
            badge="Отгружено",
            badge_tone="green",
            note="Товар отгружен",
        )

    # «Подбор завершён» и «Ожидает оплаты» — показываем предложение с ценой.
    return ItemView(**priced, badge="", badge_tone="blue", note="")


def build_item_views(application: Application, status: str) -> list[ItemView]:
    """Позиции заявки, отображение которых зависит от статуса обработки."""
    items = list(application.items.select_related("offer").order_by("position", "id"))
    return [_build_item_view(item, _get_offer(item), status) for item in items]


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

    state = get_state(effective_status)
    item_views = build_item_views(application, effective_status)

    evaluated_count = sum(1 for item in item_views if item.show_prices)
    pending_count = len(item_views) - evaluated_count
    total = sum(
        (item.subtotal for item in item_views if item.subtotal is not None),
        Decimal("0"),
    ).quantize(Decimal("0.01"))

    if effective_status == ProcessingStatus.RECEIVED:
        items_summary = f"{len(item_views)} позиций · ожидают выбора поставщика"
    elif pending_count:
        items_summary = (
            f"{len(item_views)} позиций · {evaluated_count} подобрано · {pending_count} в подборе"
        )
    else:
        items_summary = f"{len(item_views)} позиций · все подобраны"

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
    ship_date = tomorrow_ship_date()

    return {
        "application": application,
        "customer": application.customer,
        "items": item_views,
        "evaluated_count": evaluated_count,
        "pending_count": pending_count,
        "items_count": len(item_views),
        "items_summary": items_summary,
        "total": total,
        "show_total": state.show_total,
        "show_invoice": state.show_invoice and invoice is not None,
        "is_editable": state.editable_items,
        "items_note": state.items_note,
        "status": effective_status,
        "status_label": state.label,
        "status_info": state,
        "payment_status": effective_payment,
        "payment_label": PaymentStatus(effective_payment).label,
        "steps": steps,
        "action": build_buyer_action(
            application,
            effective_status,
            effective_payment,
            pending_count=pending_count,
            ship_date=ship_date,
        ),
        "invoice": invoice,
        "invoice_button": {
            "label": state.invoice_button.label,
            "mode": state.invoice_button.mode,
        },
        "status_links": status_links,
        "payment_links": payment_links,
        "is_demo_override": (
            effective_status != application.status or effective_payment != application.payment_status
        ),
    }
