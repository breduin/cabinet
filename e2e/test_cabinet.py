import re

from playwright.sync_api import expect

from conftest import BASE_URL


def test_application_page_shows_key_data(page):
    page.goto(f"{BASE_URL}/")

    expect(page).to_have_title(re.compile("Заявка ЗК-1042"))
    expect(page.get_by_test_id("application-number")).to_have_text("Заявка ЗК-1042")
    expect(page.get_by_test_id("status-pill")).to_have_text("Подбор завершён")
    expect(page.get_by_test_id("total")).to_contain_text("131 786 ₽")
    expect(page.get_by_test_id("download-invoice")).to_have_text("Сформировать и скачать счёт")
    expect(page.get_by_test_id("payment-badge")).to_have_text("Не оплачено")
    expect(page.get_by_test_id("payment-pill")).to_have_text("Не оплачено")
    expect(page.get_by_test_id("invoice-meta")).to_contain_text("СЧ-1042")
    expect(page.locator(".header-pill")).to_have_text("Тестовый прототип")
    expect(page.locator('link[rel="icon"]')).to_have_count(1)
    assert page.locator('link[rel="icon"]').get_attribute("href").endswith("favicon.svg")
    favicon_response = page.request.get(f"{BASE_URL}/static/favicon.svg")
    assert favicon_response.ok

    expect(page.locator("[data-item-row]")).to_have_count(10)
    tenth = page.locator("[data-item-row][data-position='10']")
    expect(tenth).to_contain_text("Стеллаж металлический 4 полки")
    expect(tenth).to_contain_text("Предложение")
    expect(tenth).to_contain_text("6 250 ₽")


def test_received_stage_hides_prices_and_shows_application_badge(page):
    page.goto(f"{BASE_URL}/?status=received")

    expect(page.get_by_test_id("status-pill")).to_have_text("Заявка получена")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Заявка получена")
    expect(page.get_by_test_id("total")).to_have_text("Формируется")
    expect(page.get_by_test_id("invoice-meta")).to_have_count(0)
    expect(page.get_by_test_id("payment-badge")).to_have_count(0)
    expect(page.get_by_test_id("payment-pill")).to_have_count(0)
    expect(page.get_by_test_id("download-invoice")).to_be_disabled()

    statuses = page.locator("[data-item-row] [data-item-status]")
    expect(statuses).to_have_count(10)
    assert set(statuses.all_inner_texts()) == {"Заявка"}
    expect(page.locator("[data-item-row][data-position='10']")).to_contain_text(
        "После выбора поставщика"
    )


def test_matching_stage_shows_pending_item_and_forming_note(page):
    page.goto(f"{BASE_URL}/?status=matching")

    expect(page.get_by_test_id("status-pill")).to_have_text("Подбор товаров")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Идёт подбор товаров")
    expect(page.get_by_test_id("payment-badge")).to_have_count(0)
    expect(page.get_by_test_id("payment-pill")).to_have_count(0)
    pending = page.locator("[data-item-row][data-position='10']")
    expect(pending).to_contain_text("Подбираем товар")
    expect(pending).to_contain_text("уточняется")
    expect(page.locator(".total-card")).to_contain_text("Цена и счёт формируются")
    expect(page.get_by_test_id("invoice-meta")).to_have_count(0)
    expect(page.get_by_test_id("download-invoice")).to_be_disabled()


def test_invoiced_stage_saves_quantity_via_ajax(page):
    page.goto(f"{BASE_URL}/?status=invoiced")

    row = page.locator("[data-item-row][data-position='1']")
    qty_input = row.get_by_test_id("qty-input")
    expect(qty_input).to_have_value("40")
    expect(qty_input).to_be_visible()
    expect(qty_input).to_have_attribute("step", "1")
    expect(row.locator(".qty-save")).to_have_count(0)

    url_before = page.url
    try:
        qty_input.fill("10")
        qty_input.press("Tab")

        expect(page.get_by_test_id("total")).to_contain_text("122 036 ₽")
        expect(
            page.locator("[data-item-row][data-position='1']").get_by_test_id("qty-input")
        ).to_have_value("10")
        expect(
            page.locator("[data-item-row][data-position='1'] [data-item-subtotal]")
        ).to_contain_text("3 250 ₽")
        expect(page.get_by_test_id("messages")).to_contain_text("обновлено")
        assert page.url == url_before
    finally:
        restore_row = page.locator("[data-item-row][data-position='1']")
        restore_row.get_by_test_id("qty-input").fill("40")
        restore_row.get_by_test_id("qty-input").press("Tab")
        expect(page.get_by_test_id("total")).to_contain_text("131 786 ₽")


def test_awaiting_payment_has_no_editing_controls(page):
    page.goto(f"{BASE_URL}/?status=awaiting_payment")

    expect(page.get_by_test_id("status-pill")).to_have_text("Ожидает оплаты")
    expect(page.get_by_test_id("payment-pill")).to_have_text("Ожидает подтверждения")
    expect(page.get_by_test_id("download-invoice")).to_have_text("Скачать PDF")
    expect(page.get_by_test_id("invoice-meta")).to_be_visible()
    expect(page.get_by_test_id("total")).to_contain_text("131 786 ₽")
    expect(page.locator("[data-item-row] [data-testid='qty-input']")).to_have_count(0)
    expect(page.locator("[data-item-row] [data-testid='delete-item']")).to_have_count(0)


def test_assembling_stage_shows_item_readiness(page):
    page.goto(f"{BASE_URL}/?status=assembling")

    expect(page.get_by_test_id("status-pill")).to_have_text("Собирается")
    expect(page.get_by_test_id("payment-pill")).to_have_text("Оплачено")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Заказ собирается")
    statuses = page.locator("[data-item-row] [data-item-status]")
    expect(statuses).to_have_count(10)
    texts = statuses.all_inner_texts()
    assert "Собрано" in texts
    assert any(text.startswith("Ожидается в течение") for text in texts)
    expect(page.get_by_test_id("download-invoice")).to_have_text("Скачать PDF")
    expect(page.get_by_test_id("invoice-meta")).to_be_visible()


def test_ready_for_shipping_shows_tomorrow_ship_date(page):
    page.goto(f"{BASE_URL}/?status=ready_for_shipping")

    expect(page.get_by_test_id("status-pill")).to_have_text("Готово к отгрузке")
    expect(page.get_by_test_id("payment-pill")).to_have_text("Оплачено")
    action = page.get_by_test_id("buyer-action")
    expect(action).to_contain_text("Товары будут отгружены")
    expect(action).to_contain_text(re.compile(r"\d{2}\.\d{2}\.\d{4}"))
    statuses = page.locator("[data-item-row] [data-item-status]")
    expect(statuses).to_have_count(10)
    assert set(statuses.all_inner_texts()) == {"Готово к отгрузке"}
    expect(page.get_by_test_id("download-invoice")).to_have_text("Скачать PDF")


def test_shipped_stage_shows_shipped_status_and_documents_button(page):
    page.goto(f"{BASE_URL}/?status=shipped")

    expect(page.get_by_test_id("status-pill")).to_have_text("Отгружено")
    expect(page.get_by_test_id("payment-pill")).to_have_text("Оплачено")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Отгружено")
    statuses = page.locator("[data-item-row] [data-item-status]")
    expect(statuses).to_have_count(10)
    assert set(statuses.all_inner_texts()) == {"Отгружено"}
    expect(page.get_by_test_id("get-documents")).to_have_text("Получить документы")
    expect(page.get_by_test_id("download-invoice")).to_have_count(0)
    expect(page.get_by_test_id("invoice-meta")).to_be_visible()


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


def test_demo_panel_has_no_payment_control(page):
    page.goto(f"{BASE_URL}/")
    expect(page.locator("[data-demo-payment]")).to_have_count(0)
    expect(page.locator(".demo-panel")).not_to_contain_text("Оплата:")


def test_payment_status_follows_processing_stage(page):
    page.goto(f"{BASE_URL}/?status=invoiced")
    expect(page.get_by_test_id("payment-badge")).to_have_text("Не оплачено")

    page.goto(f"{BASE_URL}/?status=awaiting_payment")
    expect(page.get_by_test_id("payment-badge")).to_have_text("Ожидает подтверждения")

    page.goto(f"{BASE_URL}/?status=assembling")
    expect(page.get_by_test_id("payment-badge")).to_have_text("Оплачено")

    page.goto(f"{BASE_URL}/?status=shipped")
    expect(page.get_by_test_id("payment-badge")).to_have_text("Оплачено")


def test_ready_for_shipping_is_paid_and_mentions_tomorrow(page):
    page.goto(f"{BASE_URL}/?status=ready_for_shipping")

    expect(page.locator("[data-active-status]")).to_have_attribute(
        "data-active-status", "ready_for_shipping"
    )
    expect(page.get_by_test_id("payment-badge")).to_have_text("Оплачено")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Оплата получена")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Товары будут отгружены")


def test_payment_received_banner_only_for_paid_stages(page):
    page.goto(f"{BASE_URL}/?status=invoiced")
    expect(page.get_by_test_id("buyer-action")).not_to_contain_text("Оплата получена")

    page.goto(f"{BASE_URL}/?status=awaiting_payment")
    expect(page.get_by_test_id("buyer-action")).not_to_contain_text("Оплата получена")

    page.goto(f"{BASE_URL}/?status=ready_for_shipping")
    expect(page.get_by_test_id("buyer-action")).to_contain_text("Оплата получена")


def test_awaiting_payment_asks_to_pay(page):
    page.goto(f"{BASE_URL}/?status=awaiting_payment")

    expect(page.get_by_test_id("payment-badge")).to_have_text("Ожидает подтверждения")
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
