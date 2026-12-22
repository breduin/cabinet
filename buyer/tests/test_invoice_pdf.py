from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from buyer.models import Application
from buyer.services.invoice_pdf import build_invoice_context, render_invoice_pdf


class InvoicePdfTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_demo", verbosity=0)
        cls.application = Application.objects.get(number="ЗК-1042")

    def test_invoice_context_includes_all_matched_items(self):
        context = build_invoice_context(self.application)
        self.assertEqual(context["evaluated_count"], 10)
        self.assertEqual(context["items_count"], 10)
        self.assertEqual(len(context["pending_items"]), 0)
        self.assertEqual(len(context["items"]), 10)

    def test_render_invoice_pdf_returns_pdf_bytes(self):
        pdf = render_invoice_pdf(self.application)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 2000)

    def test_invoice_view_returns_pdf_attachment(self):
        url = reverse("buyer:application-invoice", args=[self.application.pk])
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn(".pdf", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_invoice_view_returns_404_when_invoice_not_formed(self):
        self.application.invoice.delete()
        url = reverse("buyer:application-invoice", args=[self.application.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)
