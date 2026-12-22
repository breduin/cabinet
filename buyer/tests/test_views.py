from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from buyer.models import Application, Invoice


class ApplicationPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_demo", verbosity=0)
        cls.application = Application.objects.get(number="ЗК-1042")

    def test_root_renders_first_application(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Заявка ЗК-1042")
        self.assertContains(response, "131 786 ₽")
        self.assertContains(response, "ООО «Вектор-Строй»")
        self.assertContains(response, "Стеллаж металлический 4 полки")
        self.assertContains(response, "Подбор завершён")
        self.assertEqual(len(response.context["items"]), 10)
        self.assertEqual(response.context["status"], "invoiced")

    def test_detail_by_pk(self):
        url = reverse("buyer:application-detail", args=[self.application.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Заявка ЗК-1042")

    def test_unknown_application_returns_404(self):
        response = self.client.get(reverse("buyer:application-detail", args=[999999]))
        self.assertEqual(response.status_code, 404)

    def test_invoiced_shows_all_items_with_price_and_edit_controls(self):
        response = self.client.get("/")
        self.assertEqual(response.context["evaluated_count"], 10)
        self.assertEqual(response.context["pending_count"], 0)
        self.assertNotContains(response, "Подбираем товар")
        self.assertContains(response, 'data-testid="qty-input"', count=20)  # таблица + карточки
        self.assertContains(response, 'data-testid="delete-item"', count=20)
        self.assertNotContains(response, "qty-save")
        self.assertContains(response, "Сформировать и скачать счёт")
        self.assertContains(response, 'step="1"')
        self.assertContains(response, 'data-testid="payment-badge">Не оплачено')
        self.assertContains(response, 'data-testid="payment-pill">Не оплачено')

    def test_invoiced_invoice_button_is_active_download_link(self):
        response = self.client.get("/", {"status": "invoiced"})
        self.assertContains(response, 'data-testid="download-invoice"')
        self.assertContains(response, "invoice.pdf")

    def test_received_hides_prices_and_invoice(self):
        response = self.client.get("/", {"status": "received"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Заявка получена")
        self.assertContains(response, "После выбора поставщика")
        self.assertNotContains(response, "131 786 ₽")
        self.assertNotContains(response, "invoice-meta")
        self.assertNotContains(response, 'data-testid="qty-input"')
        self.assertNotContains(response, 'data-testid="payment-badge"')
        self.assertNotContains(response, 'data-testid="payment-pill"')
        self.assertFalse(response.context["show_total"])
        self.assertFalse(response.context["show_invoice"])
        self.assertFalse(response.context["show_payment"])

    def test_received_invoice_button_is_disabled(self):
        response = self.client.get("/", {"status": "received"})
        self.assertContains(response, "disabled")
        self.assertContains(response, "Сформировать и скачать счёт")
        self.assertEqual(response.context["invoice_button"]["mode"], "disabled")

    def test_matching_shows_pending_item_and_forming_note(self):
        response = self.client.get("/", {"status": "matching"})
        self.assertContains(response, "Подбираем товар")
        self.assertContains(response, "уточняется")
        self.assertContains(response, "Цена и счёт формируются")
        self.assertEqual(response.context["evaluated_count"], 9)
        self.assertEqual(response.context["pending_count"], 1)
        self.assertEqual(response.context["invoice_button"]["mode"], "disabled")
        self.assertNotContains(response, 'data-testid="payment-badge"')
        self.assertNotContains(response, 'data-testid="payment-pill"')
        self.assertFalse(response.context["show_payment"])

    def test_matching_editing_is_disabled(self):
        response = self.client.get("/", {"status": "matching"})
        self.assertNotContains(response, 'data-testid="qty-input"')
        self.assertNotContains(response, 'data-testid="delete-item"')

    def test_awaiting_payment_shows_price_and_pdf_label_without_editing(self):
        response = self.client.get("/", {"status": "awaiting_payment"})
        self.assertContains(response, "131 786 ₽")
        self.assertContains(response, "Скачать PDF")
        self.assertNotContains(response, 'data-testid="qty-input"')
        self.assertNotContains(response, 'data-testid="delete-item"')
        self.assertContains(response, 'data-testid="payment-badge">Ожидает подтверждения')
        self.assertContains(response, 'data-testid="payment-pill">Ожидает подтверждения')

    def test_assembling_shows_collected_and_waiting_items(self):
        response = self.client.get("/", {"status": "assembling"})
        self.assertContains(response, "Собрано")
        self.assertContains(response, "Ожидается в течение")
        self.assertContains(response, "Скачать PDF")
        self.assertContains(response, "№ СЧ-1042")
        self.assertNotContains(response, 'data-testid="qty-input"')
        self.assertContains(response, 'data-testid="payment-badge">Оплачено')
        self.assertContains(response, 'data-testid="payment-pill">Оплачено')

    def test_ready_for_shipping_mentions_tomorrow_date(self):
        response = self.client.get("/", {"status": "ready_for_shipping"})
        tomorrow = (timezone.localdate() + timedelta(days=1)).strftime("%d.%m.%Y")
        self.assertContains(response, "Готово к отгрузке")
        self.assertContains(response, f"Товары будут отгружены {tomorrow}")
        self.assertContains(response, "Скачать PDF")

    def test_shipped_shows_get_documents_button(self):
        response = self.client.get("/", {"status": "shipped"})
        self.assertContains(response, "Отгружено")
        self.assertContains(response, "Получить документы")
        self.assertContains(response, 'data-testid="get-documents"')
        self.assertNotContains(response, 'data-testid="download-invoice"')
        self.assertTrue(all(item.badge == "Отгружено" for item in response.context["items"]))

    def test_demo_status_override_changes_timeline(self):
        response = self.client.get("/", {"status": "awaiting_payment"})
        self.assertEqual(response.context["status"], "awaiting_payment")
        self.assertContains(response, 'data-active-status="awaiting_payment"')
        self.assertContains(response, "Ожидает оплаты")

    def test_invalid_status_override_falls_back_to_db_status(self):
        response = self.client.get("/", {"status": "nonsense"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], self.application.status)

    def test_demo_panel_has_no_payment_control(self):
        response = self.client.get("/")
        self.assertNotContains(response, "data-demo-payment")

    def test_payment_override_param_is_ignored(self):
        response = self.client.get("/", {"status": "invoiced", "payment": "paid"})
        self.assertEqual(response.context["payment_status"], "unpaid")
        self.assertContains(response, "Не оплачено")

    def test_payment_status_derived_from_stage(self):
        expected = {
            "invoiced": ("unpaid", "Не оплачено"),
            "awaiting_payment": ("awaiting_confirmation", "Ожидает подтверждения"),
            "assembling": ("paid", "Оплачено"),
            "ready_for_shipping": ("paid", "Оплачено"),
            "shipped": ("paid", "Оплачено"),
        }
        for status, (code, label) in expected.items():
            with self.subTest(status=status):
                response = self.client.get("/", {"status": status})
                self.assertEqual(response.context["payment_status"], code)
                self.assertContains(response, f'data-testid="payment-badge">{label}')
                self.assertContains(response, f'data-testid="payment-pill">{label}')

    def test_common_layout_has_favicon_and_test_prototype_pill(self):
        response = self.client.get("/")
        self.assertContains(response, 'rel="icon"')
        self.assertContains(response, "favicon.svg")
        self.assertContains(response, "Тестовый прототип")
        self.assertNotContains(response, "Учебный прототип")

    def test_awaiting_payment_asks_to_pay(self):
        response = self.client.get("/", {"status": "awaiting_payment"})
        action = response.context["action"]
        self.assertTrue(action.required)
        self.assertIn("оплатите", action.title.lower())
        self.assertNotIn("не требуется", action.title.lower())
        self.assertContains(response, "Ожидает оплаты")

    def test_buyer_action_required_when_invoice_unpaid(self):
        response = self.client.get("/")
        action = response.context["action"]
        self.assertTrue(action.required)
        self.assertIn("Подбор завершён", action.title)
        self.assertIn("счёт", action.text.lower())

    def test_no_action_required_at_received_status(self):
        response = self.client.get("/", {"status": "received"})
        self.assertFalse(response.context["action"].required)

    def test_healthz(self):
        response = self.client.get("/healthz/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_empty_database_returns_404_with_hint(self):
        Application.objects.all().delete()
        response = self.client.get("/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "load_demo", status_code=404)

    def test_admin_is_not_available_at_default_path(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 404)


class ItemEditingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_demo", verbosity=0)
        cls.application = Application.objects.get(number="ЗК-1042")

    def _item(self, position):
        return self.application.items.get(position=position)

    def test_update_quantity_recalculates_invoice_total(self):
        item = self._item(1)  # 40 × 325 = 13 000
        url = reverse("buyer:item-quantity", args=[self.application.pk, item.pk])
        response = self.client.post(
            url,
            {"quantity": "10", "status": "invoiced"},
        )
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 10)

        invoice = Invoice.objects.get(application=self.application)
        # 131 786 − 13 000 + 3 250 = 122 036
        self.assertEqual(invoice.total, Decimal("122036.00"))

    def test_ajax_quantity_update_returns_recalculated_totals(self):
        item = self._item(1)
        url = reverse("buyer:item-quantity", args=[self.application.pk, item.pk])
        response = self.client.post(
            url,
            {"quantity": "10", "status": "invoiced"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["item_id"], item.pk)
        self.assertEqual(data["quantity"], 10)
        self.assertEqual(data["subtotal"], "3 250 ₽")
        self.assertEqual(data["total"], "122 036 ₽")

        item.refresh_from_db()
        self.assertEqual(item.quantity, 10)
        invoice = Invoice.objects.get(application=self.application)
        self.assertEqual(invoice.total, Decimal("122036.00"))

    def test_update_quantity_rejects_negative_value(self):
        item = self._item(1)
        url = reverse("buyer:item-quantity", args=[self.application.pk, item.pk])
        response = self.client.post(url, {"quantity": "-5", "status": "invoiced"})
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 40)

    def test_ajax_quantity_update_rejects_fractional_value(self):
        item = self._item(1)
        url = reverse("buyer:item-quantity", args=[self.application.pk, item.pk])
        response = self.client.post(
            url,
            {"quantity": "10.5", "status": "invoiced"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertFalse(data["ok"])
        self.assertEqual(data["quantity"], 40)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 40)

    def test_update_quantity_forbidden_outside_invoiced_stage(self):
        item = self._item(1)
        url = reverse("buyer:item-quantity", args=[self.application.pk, item.pk])
        response = self.client.post(
            url,
            {"quantity": "10", "status": "awaiting_payment"},
        )
        self.assertEqual(response.status_code, 400)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 40)

    def test_update_quantity_requires_post(self):
        item = self._item(1)
        url = reverse("buyer:item-quantity", args=[self.application.pk, item.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 405)

    def test_delete_item_renumbers_positions_and_updates_invoice(self):
        item = self._item(10)  # 2 × 6 250 = 12 500
        url = reverse("buyer:item-delete", args=[self.application.pk, item.pk])
        response = self.client.post(url, {"status": "invoiced"})
        self.assertEqual(response.status_code, 302)

        self.assertEqual(self.application.items.count(), 9)
        self.assertEqual(
            list(self.application.items.order_by("position").values_list("position", flat=True)),
            list(range(1, 10)),
        )
        invoice = Invoice.objects.get(application=self.application)
        self.assertEqual(invoice.total, Decimal("119286.00"))

    def test_delete_item_forbidden_outside_invoiced_stage(self):
        item = self._item(10)
        url = reverse("buyer:item-delete", args=[self.application.pk, item.pk])
        response = self.client.post(url, {"status": "received"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.application.items.count(), 10)
