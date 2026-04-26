from django.contrib import admin
from .models import *


# ---------------- CATEGORY ----------------
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'created_at']
    search_fields = ['name']
    ordering = ['name']


# ---------------- PRODUCT VARIANT INLINE ----------------
class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1


# ---------------- PRODUCT ----------------
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = [
        'id',
        'name',
        'category',
        'price',
        'stock',
        'unit',
        'is_active',
        'created_at',
        'updated_at'
    ]

    list_filter = ['category', 'is_active', 'unit']
    search_fields = ['name', 'category__name']
    ordering = ['name']

    list_editable = ['price', 'stock', 'is_active']  # quick edit in list view
    inlines = [ProductVariantInline]  # show variants inside product


# ---------------- PRODUCT VARIANT ----------------
@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ['id', 'product', 'label', 'price']
    search_fields = ['product__name', 'label']
    ordering = ['product__name']


# ---------------- SALE ITEMS INLINE ----------------
class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = [
        'product',
        'variant',
        'product_name',
        'variant_label',
        'price',
        'qty',
        'line_total'
    ]
    can_delete = False


# ---------------- SALES ----------------
@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = [
        'invoice_number',
        'customer_name',
        'customer_phone',
        'payment_method',
        'subtotal',
        'discount',
        'tax',
        'total',
        'created_at'
    ]

    list_filter = ['payment_method', 'created_at']
    search_fields = [
        'invoice_number',
        'customer_name',
        'customer_phone'
    ]

    ordering = ['-created_at']
    inlines = [SaleItemInline]  # show items inside sale

    readonly_fields = [
        'invoice_number',
        'subtotal',
        'discount',
        'tax',
        'total',
        'created_at'
    ]

    