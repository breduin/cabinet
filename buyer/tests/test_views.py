from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from buyer.models import Application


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
        self.assertEqual(len(response.context["items"]), 10)

    def test_detail_by_pk(self):
        url = reverse("buyer:application-detail", args=[self.application.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Заявка ЗК-1042")

    def test_unknown_application_returns_404(self):
        response = self.client.get(reverse("buyer:application-detail", args=[999999]))
        self.assertEqual(response.status_code, 404)

    def test_pending_item_is_not_shown_as_free(self):
        response = self.client.get("/")
        self.assertContains(response, "Подбираем товар")
        self.assertContains(response, "уточняется")
        pending = response.context["pending_items"]
        self.assertEqual(len(pending), 1)
        self.assertIsNone(pending[0].subtotal)
        self.assertEqual(response.context["evaluated_count"], 9)
        self.assertEqual(response.context["pending_count"], 1)

    def test_demo_status_override_changes_timeline(self):
        response = self.client.get("/", {"status": "awaiting_payment"})
        self.assertEqual(response.context["status"], "awaiting_payment")
        self.assertContains(response, 'data-active-status="awaiting_payment"')
        self.assertContains(response, "Ожидает оплаты")

    def test_invalid_status_override_falls_back_to_db_status(self):
        response = self.client.get("/", {"status": "nonsense"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["status"], self.application.status)

    def test_demo_payment_override(self):
        response = self.client.get("/", {"payment": "paid"})
        self.assertEqual(response.context["payment_status"], "paid")
        self.assertContains(response, "Оплачено")
        # Статус обработки «Счёт сформирован» всё равно требует оплаты,
        # даже если в демо-режиме выставлен бейдж «Оплачено».
        self.assertTrue(response.context["action"].required)

    def test_awaiting_payment_asks_to_pay_with_any_payment_badge(self):
        response = self.client.get("/", {"status": "awaiting_payment", "payment": "paid"})
        action = response.context["action"]
        self.assertTrue(action.required)
        self.assertIn("оплатите", action.title.lower())
        self.assertContains(response, "Ожидает оплаты")

    def test_buyer_action_required_when_invoice_is_unpaid(self):
        response = self.client.get("/")
        action = response.context["action"]
        self.assertTrue(action.required)
        self.assertIn("счёт", action.title.lower())
        self.assertContains(response, "Требуется действие")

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
