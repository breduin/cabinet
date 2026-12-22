import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from buyer.models import Application, ApplicationItem, Customer, Invoice, StatusLog, SupplierOffer


def _parse_datetime(value: str | None) -> datetime:
    if not value:
        return timezone.now()
    parsed = datetime.fromisoformat(value)
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


class Command(BaseCommand):
    help = "Загружает демонстрационную заявку из JSON-файла. Повторный запуск безопасен (идемпотентность)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default=str(settings.BASE_DIR / "data" / "demo.json"),
            help="Путь к JSON-файлу с демо-данными",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Удалить ранее загруженную заявку и загрузить её заново",
        )

    def handle(self, *args, **options):
        path = Path(options["file"])
        if not path.exists():
            raise CommandError(f"Файл демо-данных не найден: {path}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CommandError(f"Некорректный JSON в {path}: {exc}") from exc

        application_data = payload.get("application")
        customer_data = payload.get("customer")
        if not application_data or not customer_data:
            raise CommandError("JSON должен содержать секции 'customer' и 'application'")

        number = application_data["number"]
        existing = Application.objects.filter(number=number).first()
        if existing and not options["reset"]:
            self.stdout.write(
                self.style.WARNING(
                    f"Демо-заявка {number} уже загружена — пропускаю. "
                    "Для пересоздания запустите команду с флагом --reset."
                )
            )
            return

        with transaction.atomic():
            if existing:
                existing.delete()

            customer, _ = Customer.objects.update_or_create(
                inn=customer_data["inn"],
                defaults={
                    "name": customer_data["name"],
                    "kpp": customer_data.get("kpp", ""),
                    "ogrn": customer_data.get("ogrn", ""),
                    "legal_address": customer_data["legal_address"],
                    "contact_name": customer_data.get("contact_name", ""),
                    "contact_email": customer_data.get("contact_email", ""),
                    "contact_phone": customer_data.get("contact_phone", ""),
                    "bank_name": customer_data.get("bank_name", ""),
                    "bik": customer_data.get("bik", ""),
                    "checking_account": customer_data.get("checking_account", ""),
                    "correspondent_account": customer_data.get("correspondent_account", ""),
                },
            )

            application = Application.objects.create(
                number=number,
                customer=customer,
                created_at=_parse_datetime(application_data.get("created_at")),
                status=application_data["status"],
                payment_status=application_data.get(
                    "payment_status", Application.PaymentStatus.UNPAID
                ),
                manager_name=application_data.get("manager_name", ""),
                manager_phone=application_data.get("manager_phone", ""),
                manager_email=application_data.get("manager_email", ""),
            )

            for item_data in application_data["items"]:
                item = ApplicationItem.objects.create(
                    application=application,
                    position=item_data["position"],
                    customer_name=item_data["customer_name"],
                    quantity=Decimal(str(item_data["quantity"])),
                    unit=item_data["unit"],
                )
                offer_data = item_data.get("offer")
                if offer_data:
                    SupplierOffer.objects.create(
                        item=item,
                        supplier_name=offer_data["supplier_name"],
                        product_name=offer_data["product_name"],
                        sku=offer_data.get("sku", ""),
                        unit_price=Decimal(str(offer_data["unit_price"])),
                        unit=offer_data.get("unit", item.unit),
                        shipment_term=offer_data.get("shipment_term", ""),
                        shipment_date=(
                            date.fromisoformat(offer_data["shipment_date"])
                            if offer_data.get("shipment_date")
                            else None
                        ),
                        in_stock=offer_data.get("in_stock", True),
                        is_ready=offer_data.get("is_ready", True),
                        ready_days=offer_data.get("ready_days", 0),
                    )

            invoice_data = application_data.get("invoice")
            if invoice_data:
                Invoice.objects.create(
                    application=application,
                    number=invoice_data["number"],
                    issued_at=date.fromisoformat(invoice_data["issued_at"]),
                    total=Decimal(str(invoice_data["total"])),
                )

            for entry in application_data.get("status_history", []):
                StatusLog.objects.create(
                    application=application,
                    status=entry["status"],
                    payment_status=entry.get("payment_status", ""),
                    changed_at=_parse_datetime(entry.get("at")),
                    comment=entry.get("comment", ""),
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Загружена заявка {number}: позиций {application.items_count}, "
                f"подобрано {application.evaluated_items_count}, "
                f"предварительный итог {application.estimated_total} ₽."
            )
        )
