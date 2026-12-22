from django.test import TestCase

from buyer.models import Application, Customer
from buyer.presentation import build_buyer_action, build_steps


class StepsTests(TestCase):
    def test_steps_states_follow_sequence(self):
        steps = build_steps(Application.ProcessingStatus.INVOICED)
        states = {step["code"]: step["state"] for step in steps}

        self.assertEqual(states["received"], "done")
        self.assertEqual(states["matching"], "done")
        self.assertEqual(states["invoiced"], "current")
        self.assertEqual(states["awaiting_payment"], "upcoming")
        self.assertEqual(states["ready_for_shipping"], "upcoming")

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

    def test_matching_with_pending_items_is_informational(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.MATCHING,
            Application.PaymentStatus.UNPAID,
            pending_count=1,
        )
        self.assertFalse(action.required)
        self.assertIn("подбирается", action.text)

    def test_invoiced_unpaid_requires_action(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.INVOICED,
            Application.PaymentStatus.UNPAID,
            pending_count=0,
        )
        self.assertTrue(action.required)
        self.assertEqual(action.tone, "warning")

    def test_paid_in_invoiced_status_does_not_require_action(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.INVOICED,
            Application.PaymentStatus.PAID,
            pending_count=1,
        )
        self.assertFalse(action.required)
        self.assertNotEqual(action.title, "Оплата получена")
        self.assertEqual(action.tone, "info")

    def test_ready_for_shipping_paid_shows_payment_received(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.READY_FOR_SHIPPING,
            Application.PaymentStatus.PAID,
            pending_count=0,
        )
        self.assertFalse(action.required)
        self.assertEqual(action.title, "Оплата получена")
        self.assertEqual(action.tone, "success")

    def test_paid_in_early_statuses_does_not_show_payment_received_banner(self):
        for status in (
            Application.ProcessingStatus.RECEIVED,
            Application.ProcessingStatus.MATCHING,
            Application.ProcessingStatus.INVOICED,
            Application.ProcessingStatus.AWAITING_PAYMENT,
        ):
            action = build_buyer_action(
                self.application,
                status,
                Application.PaymentStatus.PAID,
                pending_count=1,
            )
            self.assertFalse(action.required)
            self.assertNotEqual(action.title, "Оплата получена")

    def test_ready_for_shipping_unpaid_is_informational(self):
        action = build_buyer_action(
            self.application,
            Application.ProcessingStatus.READY_FOR_SHIPPING,
            Application.PaymentStatus.UNPAID,
            pending_count=0,
        )
        self.assertFalse(action.required)
        self.assertIn("отгрузке", action.title)
