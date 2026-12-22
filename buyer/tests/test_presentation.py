from django.test import TestCase

from buyer.models import Application, Customer
from buyer.presentation import STATES, build_buyer_action, build_steps, get_state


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

    def test_invoiced_always_requires_payment_action(self):
        for payment_status in (
            Application.PaymentStatus.UNPAID,
            Application.PaymentStatus.AWAITING_CONFIRMATION,
            Application.PaymentStatus.PAID,
        ):
            action = build_buyer_action(
                self.application,
                Application.ProcessingStatus.INVOICED,
                payment_status,
                pending_count=1,
            )
            self.assertTrue(action.required)
            self.assertIn("оплатите", action.title.lower())
            self.assertEqual(action.tone, "warning")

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
