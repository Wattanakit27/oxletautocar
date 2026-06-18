from django.contrib import admin
from django.utils.html import format_html

from .models import (
    Branch, Car, CarBrand, Cost, Customer, Debt, FinanceCompany, Giveaway,
    InsuranceCompany, LedgerEntry, Part, PartCategory, PartPhoto, Profile,
    RepairShop, Sale, ScanLog, ScanMedia, SiteSetting, StockMovement, SubletJob,
)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "phone", "address"]
    search_fields = ["user__username", "phone"]


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    list_display = ["site_name", "company_name", "phone", "updated_at"]


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "active", "created_at"]
    list_filter = ["active"]
    search_fields = ["code", "name"]


class ScanLogInline(admin.TabularInline):
    model = ScanLog
    extra = 0
    readonly_fields = ["created_at"]
    fields = ["stage", "worker_name", "worker_id", "note", "photo", "created_at"]


class CostInline(admin.TabularInline):
    model = Cost
    extra = 0
    fields = ["type", "detail", "amount", "vendor", "approved_by", "created_at"]
    readonly_fields = ["created_at"]


class SaleInline(admin.TabularInline):
    model = Sale
    extra = 0
    fields = ["customer_name", "customer_phone", "salesperson", "status",
              "deposit", "price_final", "created_at"]
    readonly_fields = ["created_at"]


class LedgerInline(admin.TabularInline):
    model = LedgerEntry
    extra = 0
    fields = ["kind", "category", "detail", "amount", "receipt", "created_by", "created_at"]
    readonly_fields = ["kind", "created_at"]


class DebtInline(admin.TabularInline):
    model = Debt
    extra = 0
    fields = ["topic", "total", "paid", "note", "created_by", "created_at"]
    readonly_fields = ["created_at"]


@admin.register(Car)
class CarAdmin(admin.ModelAdmin):
    list_display = ["code", "branch", "brand", "model", "plate", "stage_badge",
                    "flag_badge", "t2l_display", "profit_display", "status"]
    list_filter = ["branch", "stage", "status"]
    search_fields = ["code", "plate", "brand", "model"]
    readonly_fields = ["code", "stage_since", "frontline_at", "cost_recon",
                       "qr_preview", "created_at", "updated_at"]
    inlines = [ScanLogInline, CostInline, LedgerInline, DebtInline, SaleInline]
    fieldsets = (
        ("ข้อมูลรถ", {"fields": ("code", "branch", "plate", "brand", "model",
                                  "year", "color", "km")}),
        ("สเตป", {"fields": ("stage", "stage_since", "date_in", "frontline_at")}),
        ("การเงิน", {"fields": ("cost_buy", "cost_recon", "price_sell", "price_final")}),
        ("สถานะ", {"fields": ("status", "note")}),
        ("QR", {"fields": ("qr_preview",)}),
        ("เวลา", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    @admin.display(description="สเตป")
    def stage_badge(self, obj):
        return f"{obj.stage_icon} {obj.stage_name}"

    @admin.display(description="แฟลก")
    def flag_badge(self, obj):
        color = {"red": "#e53935", "amber": "#fb8c00", "ok": "#43a047"}[obj.flag]
        return format_html('<b style="color:{}">{}</b>', color, obj.flag.upper())

    @admin.display(description="T2L")
    def t2l_display(self, obj):
        return f"{obj.t2l} วัน" if obj.t2l_done else "—"

    @admin.display(description="กำไรประมาณ")
    def profit_display(self, obj):
        return f"{obj.profit_est:,.0f}"

    @admin.display(description="QR")
    def qr_preview(self, obj):
        if not obj.code:
            return "—"
        return format_html(
            '<div><img src="/qr/{}.png" width="160" height="160"/><br>'
            '<a href="{}" target="_blank">{}</a></div>',
            obj.code, obj.qr_url, obj.qr_url,
        )


class ScanMediaInline(admin.TabularInline):
    model = ScanMedia
    extra = 0
    readonly_fields = ["kind", "created_at"]


@admin.register(ScanLog)
class ScanLogAdmin(admin.ModelAdmin):
    list_display = ["car", "stage", "worker_name", "created_at"]
    list_filter = ["stage"]
    search_fields = ["car__code", "worker_name"]
    readonly_fields = ["created_at"]
    inlines = [ScanMediaInline]


@admin.register(Cost)
class CostAdmin(admin.ModelAdmin):
    list_display = ["car", "type", "detail", "amount", "vendor", "approved_by", "created_at"]
    list_filter = ["type"]
    search_fields = ["car__code", "detail", "vendor"]
    readonly_fields = ["created_at"]


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ["car", "customer_name", "customer_phone", "salesperson",
                    "status", "deposit", "price_final", "created_at"]
    list_filter = ["status"]
    search_fields = ["car__code", "customer_name", "customer_phone"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = ["car", "kind", "category", "detail", "amount", "created_by", "created_at"]
    list_filter = ["kind", "category"]
    search_fields = ["car__code", "detail"]
    readonly_fields = ["created_at"]


@admin.register(Debt)
class DebtAdmin(admin.ModelAdmin):
    list_display = ["car", "topic", "total", "paid", "outstanding", "created_at"]
    search_fields = ["car__code", "topic"]
    readonly_fields = ["created_at"]


class StockMovementInline(admin.TabularInline):
    model = StockMovement
    extra = 0
    fields = ["kind", "qty", "car", "note", "created_by", "created_at"]
    readonly_fields = ["created_at"]


class PartPhotoInline(admin.TabularInline):
    model = PartPhoto
    extra = 0
    fields = ["image", "created_at"]
    readonly_fields = ["created_at"]


@admin.register(Part)
class PartAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "category", "stock", "unit", "cost_price", "reorder_level", "active"]
    list_filter = ["active", "category"]
    search_fields = ["name", "code", "category"]
    readonly_fields = ["stock", "created_at"]
    inlines = [PartPhotoInline, StockMovementInline]


@admin.register(PartCategory)
class PartCategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "active", "created_at"]
    search_fields = ["name"]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ["part", "kind", "qty", "car", "created_by", "created_at"]
    list_filter = ["kind"]
    search_fields = ["part__name", "part__code"]
    readonly_fields = ["created_at"]


@admin.register(SubletJob)
class SubletJobAdmin(admin.ModelAdmin):
    list_display = ["car", "shop", "job_type", "status", "due_date", "cost", "created_at"]
    list_filter = ["status", "job_type"]
    search_fields = ["car__code", "shop"]
    readonly_fields = ["created_at"]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "address", "created_at"]
    search_fields = ["name", "phone"]
    readonly_fields = ["created_at"]


@admin.register(FinanceCompany)
@admin.register(InsuranceCompany)
@admin.register(RepairShop)
@admin.register(CarBrand)
@admin.register(Giveaway)
class MasterAdmin(admin.ModelAdmin):
    list_display = ["name", "phone", "active", "created_at"]
    list_filter = ["active"]
    search_fields = ["name", "phone"]
