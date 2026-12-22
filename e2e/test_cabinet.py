import re

from playwright.sync_api import expect

from conftest import BASE_URL


def test_application_page_shows_key_data(page):
    page.goto(f"{BASE_URL}/")

    expect(page).to_have_title(re.compile("Заявка ЗК-1042"))
    expect(page.get_by_test_id("application-number")).to_have_text("Заявка ЗК-1042")
    expect(page.get_by_test_id("total")).to_contain_text("131 786 ₽")
    expect(page.get_by_test_id("download-invoice")).to_be_visible()
    expect(page.get_by_test_id("payment-badge")).to_have_text("Не оплачено")

    expect(page.locator("[data-item-row]")).to_have_count(10)
    pending_row = page.locator("[data-item-row][data-position='10']")
    expect(pending_row).to_contain_text("Подбираем товар")
    expect(pending_row).to_contain_text("уточняется")
    expect(pending_row).to_contain_text("Стеллаж металлический 4 полки")


def test_demo_status_switch_updates_timeline(page):
    page.goto(f"{BASE_URL}/")
    expect(page.locator("[data-active-status]")).to_have_attribute("data-active-status", "invoiced")

    page.locator("[data-demo-status='awaiting_payment']").click()

    expect(page).to_have_url(re.compile(r"status=awaiting_payment"))
    expect(page.locator("[data-active-status]")).to_have_attribute(
        "data-active-status", "awaiting_payment"
    )
    expect(page.get_by_test_id("status-pill")).to_have_text("Ожидает оплаты")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Требуется действие")
    expect(page.locator("[data-step='invoiced']")).to_have_attribute("data-state", "done")


def test_demo_status_and_payment_via_url(page):
    page.goto(f"{BASE_URL}/?status=ready_for_shipping&payment=paid")

    expect(page.locator("[data-active-status]")).to_have_attribute(
        "data-active-status", "ready_for_shipping"
    )
    expect(page.get_by_test_id("payment-badge")).to_have_text("Оплачено")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Оплата получена")


def test_payment_received_banner_only_for_ready_for_shipping(page):
    page.goto(f"{BASE_URL}/?status=invoiced&payment=paid")

    expect(page.get_by_test_id("payment-badge")).to_have_text("Оплачено")
    expect(page.get_by_test_id("buyer-action")).not_to_contain_text("Оплата получена")

    page.goto(f"{BASE_URL}/?status=matching&payment=paid")
    expect(page.get_by_test_id("buyer-action")).not_to_contain_text("Оплата получена")

    page.goto(f"{BASE_URL}/?status=ready_for_shipping&payment=paid")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Оплата получена")


def test_awaiting_payment_asks_to_pay_even_with_paid_badge(page):
    page.goto(f"{BASE_URL}/?status=awaiting_payment&payment=paid")

    expect(page.get_by_test_id("payment-badge")).to_have_text("Оплачено")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("оплатите счёт")
    expect(page.get_by_test_id("buyer-action")).not_to_contain_text("не требуется")


def test_alpine_toggle_bank_details(page):
    page.goto(f"{BASE_URL}/")
    details = page.get_by_test_id("bank-details")

    expect(details).to_be_hidden()
    page.get_by_test_id("toggle-bank").click()
    expect(details).to_be_visible()
    expect(details).to_contain_text("БИК")
    expect(details).to_contain_text("044525225")
    page.get_by_test_id("toggle-bank").click()
    expect(details).to_be_hidden()


def test_pdf_invoice_downloads(page):
    page.goto(f"{BASE_URL}/")

    with page.expect_download() as download_info:
        page.get_by_test_id("download-invoice").click()

    download = download_info.value
    assert download.suggested_filename.lower().endswith(".pdf")
    with open(download.path(), "rb") as file_handle:
        assert file_handle.read(5) == b"%PDF-"


def test_mobile_layout_has_no_horizontal_scroll(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE_URL}/")

    expect(page.locator("[data-item-card]")).to_have_count(10)
    expect(page.locator(".items-table")).to_be_hidden()
    expect(page.get_by_test_id("download-invoice")).to_be_visible()

    overflow = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert overflow <= 1


def test_mobile_demo_panel_is_collapsed_and_opens(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{BASE_URL}/")

    demo_body = page.get_by_test_id("demo-body")
    expect(demo_body).to_be_hidden()

    page.get_by_test_id("demo-toggle").click()
    expect(demo_body).to_be_visible()

    page.locator("[data-demo-status='matching']").click()
    expect(page).to_have_url(re.compile(r"status=matching"))
    expect(page.locator("[data-active-status]")).to_have_attribute(
        "data-active-status", "matching"
    )
