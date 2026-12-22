from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from buyer.models import Application, Customer, Invoice, StatusLog, SupplierOffer


class LoadDemoCommandTests(TestCase):
    def test_load_demo_creates_expected_application(self):
        call_command("load_demo", verbosity=0)

        application = Application.objects.get(number="ЗК-1042")
        self.assertEqual(application.items_count, 10)
        self.assertEqual(application.evaluated_items_count, 10)
        self.assertEqual(application.pending_items_count, 0)
        self.assertFalse(application.has_pending_items)
        self.assertEqual(application.estimated_total, Decimal("131786.00"))
        self.assertEqual(application.status, Application.ProcessingStatus.INVOICED)
        self.assertEqual(application.payment_status, Application.PaymentStatus.UNPAID)

        invoice = Invoice.objects.get(application=application)
        self.assertEqual(invoice.number, "СЧ-1042")
        self.assertEqual(invoice.total, Decimal("131786.00"))

        self.assertEqual(SupplierOffer.objects.filter(item__application=application).count(), 10)
        self.assertEqual(StatusLog.objects.filter(application=application).count(), 3)

        tenth = application.items.get(position=10)
        self.assertEqual(tenth.subtotal, Decimal("12500.00"))
        self.assertEqual(tenth.customer_name, "Стеллаж металлический 4 полки, 1800×900×400 мм")
        self.assertFalse(tenth.offer.is_ready)
        self.assertEqual(tenth.offer.ready_days, 2)

    def test_load_demo_is_idempotent(self):
        call_command("load_demo", verbosity=0)
        out = StringIO()
        call_command("load_demo", stdout=out)

        self.assertIn("уже загружена", out.getvalue())
        self.assertEqual(Application.objects.filter(number="ЗК-1042").count(), 1)
        self.assertEqual(SupplierOffer.objects.count(), 10)
        self.assertEqual(Customer.objects.count(), 1)

    def test_load_demo_reset_recreates_application(self):
        call_command("load_demo", verbosity=0)
        first_pk = Application.objects.get(number="ЗК-1042").pk

        call_command("load_demo", "--reset", verbosity=0)

        self.assertEqual(Application.objects.filter(number="ЗК-1042").count(), 1)
        new_application = Application.objects.get(number="ЗК-1042")
        self.assertNotEqual(new_application.pk, first_pk)
        self.assertEqual(new_application.items_count, 10)
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(StatusLog.objects.filter(application=new_application).count(), 3)
