from decimal import Decimal

from django.test import TestCase

from buyer.models import Application, ApplicationItem, Customer, StatusLog, SupplierOffer


def make_customer() -> Customer:
    return Customer.objects.create(
        name="ООО «Тест»",
        inn="7700000001",
        legal_address="Москва, ул. Тестовая, д. 1",
    )


class ApplicationTotalTests(TestCase):
    def setUp(self):
        self.customer = make_customer()
        self.application = Application.objects.create(number="T-1", customer=self.customer)

    def _add_item(self, position, name, quantity, price=None, unit="шт"):
        item = ApplicationItem.objects.create(
            application=self.application,
            position=position,
            customer_name=name,
            quantity=Decimal(str(quantity)),
            unit=unit,
        )
        if price is not None:
            SupplierOffer.objects.create(
                item=item,
                supplier_name="Поставщик",
                product_name=f"Товар {position}",
                unit_price=Decimal(str(price)),
                unit=unit,
            )
        return item

    def test_unmatched_item_has_no_subtotal_and_is_not_zero(self):
        pending = self._add_item(1, "Стеллаж", 2)
        self.assertIsNone(pending.subtotal)
        self.assertTrue(self.application.has_pending_items)
        self.assertEqual(self.application.pending_items_count, 1)
        self.assertEqual(self.application.evaluated_items_count, 0)

    def test_total_sums_only_matched_items(self):
        self._add_item(1, "Бумага", 3, price="100.50")
        self._add_item(2, "Скотч", 2, price="50.00")
        self._add_item(3, "Ожидает подбора", 5)
        self.assertEqual(self.application.estimated_total, Decimal("401.50"))
        self.assertEqual(self.application.items_count, 3)
        self.assertEqual(self.application.evaluated_items_count, 2)
        self.assertEqual(self.application.pending_items_count, 1)

    def test_empty_application_total_is_zero(self):
        self.assertEqual(self.application.estimated_total, Decimal("0.00"))

    def test_set_status_updates_status_and_writes_log(self):
        self.application.set_status(Application.ProcessingStatus.MATCHING, "Начали подбор")
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.ProcessingStatus.MATCHING)
        log = StatusLog.objects.get(application=self.application)
        self.assertEqual(log.status, Application.ProcessingStatus.MATCHING)
        self.assertEqual(log.comment, "Начали подбор")
