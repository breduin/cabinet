from django.core.management import call_command
from django.test import TestCase

from buyer.models import Application, Customer
from buyer.presentation import (
    STATES,
    build_application_context,
    build_buyer_action,
    build_item_views,
    build_steps,
    get_state,
)


class StatesRegistryTests(TestCase):
    def test_states_cover_every_processing_status_in_order(self):
        self.assertEqual(
            [state.code for state in STATES],
            list(Application.ProcessingStatus.values),
        )

    def test_every_state_has_texts_and_banner(self):
        for state in STATES:
            with self.subTest(state=state.code):
                self.assertTrue(state.short)
                self.assertTrue(state.summary)
                self.assertTrue(state.next_step)
                self.assertTrue(state.banner.title)
                self.assertTrue(state.banner.text)
                self.assertTrue(state.total_note)
                self.assertTrue(state.items_note)
                self.assertTrue(state.invoice_button.label)

    def test_unknown_status_uses_first_state(self):
        self.assertEqual(get_state("unknown").code, Application.ProcessingStatus.RECEIVED)


class StepsTests(TestCase):
    def test_steps_states_follow_sequence(self):
        steps = build_steps(Application.ProcessingStatus.INVOICED)
        states = {step["code"]: step["state"] for step in steps}

        self.assertEqual(states["received"], "done")
        self.assertEqual(states["matching"], "done")
        self.assertEqual(states["invoiced"], "current")
        self.assertEqual(states["awaiting_payment"], "upcoming")
        self.assertEqual(states["assembling"], "upcoming")
        self.assertEqual(states["ready_for_shipping"], "upcoming")
        self.assertEqual(states["shipped"], "upcoming")

    def test_unknown_status_falls_back_to_first_step(self):
        steps = build_steps("unknown")
        self.assertEqual(steps[0]["state"], "current")
        self.assertTrue(all(step["state"] == "upcoming" for step in steps[1:]))


class BuyerActionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        customer = Customer.objects.create(
            name="ООО Тест", inn="TEST-INN-2", legal_address="Москва"
        )
        cls.application = Application.objects.create(number="T-2", customer=customer)

    def test_received_shows_no_action(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.RECEIVED,
            Application.PaymentStatus.UNPAID,
            pending_count=0,
        )
        self.assertFalse(action.required)
        self.assertEqual(action.title, "Заявка получена")

    def test_matching_with_pending_items_is_informational(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.MATCHING,
            Application.PaymentStatus.UNPAID,
            pending_count=1,
        )
        self.assertFalse(action.required)
        self.assertIn("подбирается", action.text)
        self.assertIn("формируются", action.text)

    def test_invoiced_requires_confirmation_action(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.INVOICED,
            Application.PaymentStatus.UNPAID,
            pending_count=0,
        )
        self.assertTrue(action.required)
        self.assertEqual(action.tone, "warning")
        self.assertEqual(action.title, "Подбор завершён")
        self.assertEqual(action.cta, "Сформировать и скачать счёт")

    def test_awaiting_payment_always_requires_payment_action(self):
        for payment_status in (
            Application.PaymentStatus.UNPAID,
            Application.PaymentStatus.AWAITING_CONFIRMATION,
            Application.PaymentStatus.PAID,
        ):
            action = build_buyer_action(
                self.application,
                Application.ProcessingStatus.AWAITING_PAYMENT,
                payment_status,
                pending_count=0,
            )
            self.assertTrue(action.required)
            self.assertIn("оплатите", action.title.lower())
            self.assertNotIn("не требуется", action.title.lower())
            self.assertEqual(action.tone, "warning")
            self.assertEqual(action.cta, "Скачать PDF")

    def test_assembling_is_informational(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.ASSEMBLING,
            Application.PaymentStatus.PAID,
            pending_count=0,
        )
        self.assertFalse(action.required)
        self.assertEqual(action.title, "Заказ собирается")

    def test_ready_for_shipping_mentions_tomorrow_ship_date(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.READY_FOR_SHIPPING,
            Application.PaymentStatus.PAID,
            pending_count=0,
            ship_date="23.12.2026",
        )
        self.assertFalse(action.required)
        self.assertIn("Оплата получена", action.text)
        self.assertIn("Товары будут отгружены 23.12.2026", action.text)

    def test_ready_for_shipping_unpaid_mentions_ship_date(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.READY_FOR_SHIPPING,
            Application.PaymentStatus.UNPAID,
            pending_count=0,
            ship_date="23.12.2026",
        )
        self.assertEqual(action.text, "Товары будут отгружены 23.12.2026.")

    def test_shipped_banner_is_informational(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.SHIPPED,
            Application.PaymentStatus.PAID,
            pending_count=0,
        )
        self.assertFalse(action.required)
        self.assertEqual(action.title, "Отгружено")

    def test_paid_in_early_statuses_does_not_show_payment_received_banner(self):
        for status in (
            Application.ProcessingStatus.RECEIVED,
            Application.ProcessingStatus.MATCHING,
            Application.ProcessingStatus.INVOICED,
            Application.ProcessingStatus.AWAITING_PAYMENT,
            Application.ProcessingStatus.ASSEMBLING,
        ):
            action = build_buyer_action(
                self.application,
                status,
                Application.PaymentStatus.PAID,
                pending_count=0,
            )
            self.assertNotIn("Оплата получена", action.text)


class ItemViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_demo", verbosity=0)
        cls.application = Application.objects.get(number="ЗК-1042")

    def test_received_hides_offers_and_prices(self):
        views = build_item_views(self.application, Application.ProcessingStatus.RECEIVED)
        self.assertEqual(len(views), 10)
        for view in views:
            self.assertFalse(view.show_offer)
            self.assertFalse(view.show_prices)
            self.assertIsNone(view.subtotal)
            self.assertEqual(view.badge, "Заявка")
            self.assertEqual(view.note, "После выбора поставщика")

    def test_matching_shows_matched_offers_and_one_pending(self):
        views = build_item_views(self.application, Application.ProcessingStatus.MATCHING)
        shown = [view for view in views if view.show_offer]
        pending = [view for view in views if not view.show_offer]
        self.assertEqual(len(shown), 9)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].position, 10)
        self.assertEqual(pending[0].badge, "Подбираем товар")
        self.assertIsNone(pending[0].subtotal)

    def test_invoiced_shows_all_items_with_price(self):
        views = build_item_views(self.application, Application.ProcessingStatus.INVOICED)
        self.assertEqual(len(views), 10)
        for view in views:
            self.assertTrue(view.show_offer)
            self.assertTrue(view.show_prices)
            self.assertGreater(view.subtotal, 0)

    def test_awaiting_payment_shows_same_priced_items(self):
        views = build_item_views(self.application, Application.ProcessingStatus.AWAITING_PAYMENT)
        self.assertTrue(all(view.show_offer and view.show_prices for view in views))

    def test_assembling_marks_some_collected_and_some_waiting(self):
        views = build_item_views(self.application, Application.ProcessingStatus.ASSEMBLING)
        badges = [view.badge for view in views]
        self.assertIn("Собрано", badges)
        self.assertTrue(any(badge.startswith("Ожидается в течение") for badge in badges))
        self.assertFalse(any("Подбираем" in badge for badge in badges))

    def test_ready_for_shipping_marks_every_item_ready(self):
        views = build_item_views(self.application, Application.ProcessingStatus.READY_FOR_SHIPPING)
        self.assertTrue(all(view.badge == "Готово к отгрузке" for view in views))

    def test_shipped_marks_every_item_shipped(self):
        views = build_item_views(self.application, Application.ProcessingStatus.SHIPPED)
        self.assertTrue(all(view.badge == "Отгружено" for view in views))


class ContextStateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_demo", verbosity=0)
        cls.application = Application.objects.get(number="ЗК-1042")

    def test_received_hides_total_and_invoice(self):
        context = build_application_context(self.application, status="received")
        self.assertFalse(context["show_total"])
        self.assertFalse(context["show_invoice"])
        self.assertFalse(context["is_editable"])
        self.assertEqual(context["invoice_button"]["mode"], "disabled")

    def test_matching_hides_total_and_disables_invoice_button(self):
        context = build_application_context(self.application, status="matching")
        self.assertFalse(context["show_total"])
        self.assertFalse(context["show_invoice"])
        self.assertEqual(context["invoice_button"]["mode"], "disabled")
        self.assertIn("формируются", context["status_info"].total_note)

    def test_invoiced_enables_editing_and_invoice_button(self):
        context = build_application_context(self.application, status="invoiced")
        self.assertTrue(context["show_total"])
        self.assertTrue(context["show_invoice"])
        self.assertTrue(context["is_editable"])
        self.assertEqual(context["invoice_button"]["mode"], "download")
        self.assertEqual(context["invoice_button"]["label"], "Сформировать и скачать счёт")

    def test_awaiting_payment_hides_editing_and_renames_button(self):
        context = build_application_context(self.application, status="awaiting_payment")
        self.assertFalse(context["is_editable"])
        self.assertEqual(context["invoice_button"]["label"], "Скачать PDF")

    def test_assembling_keeps_pdf_button(self):
        context = build_application_context(self.application, status="assembling")
        self.assertFalse(context["is_editable"])
        self.assertEqual(context["invoice_button"]["label"], "Скачать PDF")

    def test_shipped_shows_get_documents_button(self):
        context = build_application_context(self.application, status="shipped")
        self.assertEqual(context["invoice_button"]["label"], "Получить документы")
        self.assertEqual(context["invoice_button"]["mode"], "noop")

    def test_received_and_matching_hide_payment(self):
        for status in ("received", "matching"):
            with self.subTest(status=status):
                context = build_application_context(self.application, status=status)
                self.assertFalse(context["show_payment"])
                self.assertEqual(context["payment_status"], "")

    def test_payment_status_follows_processing_stage(self):
        expected = {
            "invoiced": Application.PaymentStatus.UNPAID,
            "awaiting_payment": Application.PaymentStatus.AWAITING_CONFIRMATION,
            "assembling": Application.PaymentStatus.PAID,
            "ready_for_shipping": Application.PaymentStatus.PAID,
            "shipped": Application.PaymentStatus.PAID,
        }
        for status, payment in expected.items():
            with self.subTest(status=status):
                context = build_application_context(self.application, status=status)
                self.assertTrue(context["show_payment"])
                self.assertEqual(context["payment_status"], payment)
