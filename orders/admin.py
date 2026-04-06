from django.contrib import admin

from .models import Category, Good, Order, OrderItem, PromoCode, PromoCodeUsage


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["id", "name"]
    search_fields = ["name"]


@admin.register(Good)
class GoodAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "price", "category", "is_promo_excluded"]
    list_filter = ["category", "is_promo_excluded"]
    search_fields = ["name"]


@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ["code", "discount", "expires_at", "max_usages", "usage_count", "category"]
    list_filter = ["category"]
    search_fields = ["code"]
    readonly_fields = ["usage_count"]


@admin.register(PromoCodeUsage)
class PromoCodeUsageAdmin(admin.ModelAdmin):
    list_display = ["user", "promo_code", "used_at"]
    list_filter = ["promo_code"]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["good", "quantity", "price", "discount", "total"]
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "promo_code", "price", "discount", "total", "created_at"]
    list_filter = ["promo_code"]
    search_fields = ["user__username"]
    readonly_fields = ["price", "discount", "total", "created_at"]
    inlines = [OrderItemInline]
