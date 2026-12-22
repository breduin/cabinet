from django.contrib import admin

from buyer.models import Application, ApplicationItem, Customer, Invoice, StatusLog, SupplierOffer


class ApplicationItemInline(admin.TabularInline):
    model = ApplicationItem
    extra = 0
    readonly_fields = ("subtotal_display",)

    @admin.display(description="Сумма")
    def subtotal_display(self, obj):
        if obj.pk is None:
            return "—"
        return obj.subtotal if obj.subtotal is not None else "ожидает подбора"


class StatusLogInline(admin.TabularInline):
    model = StatusLog
    extra = 0
    readonly_fields = ("changed_at", "status", "payment_status", "comment")
    can_delete = False


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "status", "payment_status", "created_at", "total_display")
    list_filter = ("status", "payment_status")
    search_fields = ("number", "customer__name", "customer__inn")
    inlines = [ApplicationItemInline, StatusLogInline]

    @admin.display(description="Предварительный итог, ₽")
    def total_display(self, obj):
        return obj.estimated_total


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "inn", "kpp", "contact_name", "contact_email")
    search_fields = ("name", "inn")


@admin.register(SupplierOffer)
class SupplierOfferAdmin(admin.ModelAdmin):
    list_display = (
        "product_name",
        "supplier_name",
        "unit_price",
        "unit",
        "shipment_term",
        "is_ready",
        "ready_days",
        "item",
    )
    search_fields = ("product_name", "supplier_name", "sku")
    list_filter = ("supplier_name", "is_ready")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "application", "issued_at", "total")
    search_fields = ("number", "application__number")


@admin.register(StatusLog)
class StatusLogAdmin(admin.ModelAdmin):
    list_display = ("application", "status", "payment_status", "changed_at", "comment")
    list_filter = ("status",)
