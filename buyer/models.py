from decimal import Decimal

from django.db import models
from django.utils import timezone


class Customer(models.Model):
    """Покупатель (плательщик) — реквизиты из учебных данных."""

    name = models.CharField("Наименование", max_length=255)
    inn = models.CharField("ИНН", max_length=12, unique=True)
    kpp = models.CharField("КПП", max_length=9, blank=True)
    ogrn = models.CharField("ОГРН", max_length=15, blank=True)
    legal_address = models.CharField("Юридический адрес", max_length=500)
    contact_name = models.CharField("Контактное лицо", max_length=255, blank=True)
    contact_email = models.EmailField("E-mail", blank=True)
    contact_phone = models.CharField("Телефон", max_length=50, blank=True)
    bank_name = models.CharField("Банк", max_length=255, blank=True)
    bik = models.CharField("БИК", max_length=9, blank=True)
    checking_account = models.CharField("Расчётный счёт", max_length=20, blank=True)
    correspondent_account = models.CharField("Корреспондентский счёт", max_length=20, blank=True)

    class Meta:
        verbose_name = "Покупатель"
        verbose_name_plural = "Покупатели"

    def __str__(self) -> str:
        return f"{self.name} (ИНН {self.inn})"


class Application(models.Model):
    """Заявка покупателя: процесс обработки и оплата — два независимых статуса."""

    class ProcessingStatus(models.TextChoices):
        RECEIVED = "received", "Заявка получена"
        MATCHING = "matching", "Подбор товаров"
        INVOICED = "invoiced", "Подбор завершён"
        AWAITING_PAYMENT = "awaiting_payment", "Ожидает оплаты"
        ASSEMBLING = "assembling", "Собирается"
        READY_FOR_SHIPPING = "ready_for_shipping", "Готово к отгрузке"
        SHIPPED = "shipped", "Отгружено"

    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Не оплачено"
        AWAITING_CONFIRMATION = "awaiting_confirmation", "Ожидает подтверждения"
        PAID = "paid", "Оплачено"

    number = models.CharField("Номер заявки", max_length=32, unique=True)
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="applications",
        verbose_name="Покупатель",
    )
    created_at = models.DateTimeField("Дата создания", default=timezone.now)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)
    status = models.CharField(
        "Статус обработки",
        max_length=32,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.RECEIVED,
    )
    payment_status = models.CharField(
        "Статус оплаты",
        max_length=24,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
    )
    manager_name = models.CharField("Менеджер", max_length=255, blank=True)
    manager_phone = models.CharField("Телефон менеджера", max_length=50, blank=True)
    manager_email = models.EmailField("E-mail менеджера", blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Заявка"
        verbose_name_plural = "Заявки"

    def __str__(self) -> str:
        return f"Заявка {self.number}"

    def get_absolute_url(self) -> str:
        from django.urls import reverse

        return reverse("buyer:application-detail", args=[self.pk])

    @property
    def items_count(self) -> int:
        return self.items.count()

    @property
    def evaluated_items_count(self) -> int:
        return self.items.filter(offer__isnull=False).count()

    @property
    def pending_items_count(self) -> int:
        return self.items.filter(offer__isnull=True).count()

    @property
    def has_pending_items(self) -> bool:
        return self.items.filter(offer__isnull=True).exists()

    @property
    def estimated_total(self) -> Decimal:
        """Итог только по позициям с подобранным предложением.

        Необработанные позиции не учитываются как нулевые — они просто не входят
        в предварительный итог, пока для них нет цены.
        """
        total = Decimal("0")
        for item in self.items.select_related("offer").all():
            subtotal = item.subtotal
            if subtotal is not None:
                total += subtotal
        return total.quantize(Decimal("0.01"))

    def set_status(self, status: str, comment: str = "") -> None:
        """Меняет статус обработки и фиксирует переход в журнале."""
        self.status = status
        self.save(update_fields=["status", "updated_at"])
        StatusLog.objects.create(
            application=self,
            status=status,
            payment_status=self.payment_status,
            comment=comment,
        )


class ApplicationItem(models.Model):
    """Исходная позиция заявки глазами покупателя."""

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Заявка",
    )
    position = models.PositiveIntegerField("Номер позиции")
    customer_name = models.CharField("Наименование в заявке", max_length=500)
    quantity = models.DecimalField("Количество", max_digits=12, decimal_places=2, default=1)
    unit = models.CharField("Единица измерения", max_length=20, default="шт")

    class Meta:
        ordering = ["position", "id"]
        verbose_name = "Позиция заявки"
        verbose_name_plural = "Позиции заявки"

    def __str__(self) -> str:
        return f"{self.position}. {self.customer_name}"

    @property
    def subtotal(self) -> Decimal | None:
        """Сумма по позиции. None — пока нет предложения поставщика."""
        try:
            offer = self.offer
        except SupplierOffer.DoesNotExist:
            return None
        return (offer.unit_price * self.quantity).quantize(Decimal("0.01"))


class SupplierOffer(models.Model):
    """Подобранный товар поставщика для позиции заявки."""

    item = models.OneToOneField(
        ApplicationItem,
        on_delete=models.CASCADE,
        related_name="offer",
        verbose_name="Позиция заявки",
    )
    supplier_name = models.CharField("Поставщик", max_length=255)
    product_name = models.CharField("Наименование у поставщика", max_length=500)
    sku = models.CharField("Артикул", max_length=64, blank=True)
    unit_price = models.DecimalField("Цена за единицу", max_digits=12, decimal_places=2)
    unit = models.CharField("Единица измерения", max_length=20, default="шт")
    shipment_term = models.CharField("Срок отгрузки", max_length=100, blank=True)
    shipment_date = models.DateField("Дата отгрузки", null=True, blank=True)
    in_stock = models.BooleanField("В наличии", default=True)
    is_ready = models.BooleanField(
        "Предложение готово",
        default=True,
        help_text="False — позиция ещё подбирается и в подборе показывается как ожидающая",
    )
    ready_days = models.PositiveSmallIntegerField(
        "Дней до готовности к сборке",
        default=0,
        help_text="0 — товар уже собран, N — ожидается в течение N дней",
    )

    class Meta:
        verbose_name = "Предложение поставщика"
        verbose_name_plural = "Предложения поставщиков"

    def __str__(self) -> str:
        return f"{self.product_name} — {self.supplier_name} ({self.unit_price} ₽)"


class Invoice(models.Model):
    """Счёт по заявке. PDF генерируется программно по данным счёта и заявки."""

    application = models.OneToOneField(
        Application,
        on_delete=models.CASCADE,
        related_name="invoice",
        verbose_name="Заявка",
    )
    number = models.CharField("Номер счёта", max_length=32, unique=True)
    issued_at = models.DateField("Дата счёта")
    total = models.DecimalField("Итог счёта", max_digits=14, decimal_places=2)

    class Meta:
        verbose_name = "Счёт"
        verbose_name_plural = "Счета"

    def __str__(self) -> str:
        return f"Счёт {self.number}"


class StatusLog(models.Model):
    """Журнал переходов статусов заявки."""

    application = models.ForeignKey(
        Application,
        on_delete=models.CASCADE,
        related_name="status_log",
        verbose_name="Заявка",
    )
    status = models.CharField(
        "Статус обработки",
        max_length=32,
        choices=Application.ProcessingStatus.choices,
    )
    payment_status = models.CharField(
        "Статус оплаты",
        max_length=24,
        choices=Application.PaymentStatus.choices,
        blank=True,
    )
    changed_at = models.DateTimeField("Когда", default=timezone.now)
    comment = models.CharField("Комментарий", max_length=255, blank=True)

    class Meta:
        ordering = ["changed_at", "id"]
        verbose_name = "Запись журнала статусов"
        verbose_name_plural = "Журнал статусов"

    def __str__(self) -> str:
        return f"{self.application.number}: {self.get_status_display()} ({self.changed_at:%d.%m.%Y %H:%M})"
