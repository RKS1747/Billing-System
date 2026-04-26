from django.urls import path
from billing.views import *

urlpatterns = [
    path('',  dashboard, name='dashboard'),
    path('pos-billing/',  pos_billing, name='pos_billing'),
    path('products/',  products, name='products'),
    path('sales-history/',  sales_history, name='sales_history'),
    path("invoice/<int:sale_id>/", invoice_view, name="invoice_view"),
    path('pending-bills/',  pending, name='pending'),
    path('reports/',  report, name='report'),
    path('products/add/',  add_product, name='add_product'),
    path('products/edit/<int:product_id>/', edit_product, name='edit_product'),
    path('products/delete/<int:product_id>/', delete_product, name='delete_product'),
    path("pos/", pos_billing, name="pos_billing"),
    path("pos/save-cart/", save_pos_cart, name="save_pos_cart"),
    path("pos/clear-cart/", clear_pos_cart, name="clear_pos_cart"),
    path("complete-pos-sale/", complete_pos_sale, name="complete_pos_sale"),
    path("resume/<int:sale_id>/", resume_pending_bill, name="resume_pending_bill"),
    
]
