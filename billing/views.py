from decimal import Decimal, InvalidOperation
import json
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db import transaction
from django.utils import timezone
from django.db.models.functions import TruncDate
from .models import *
from .forms import *
from django.utils.dateparse import parse_date
from django.db.models import Sum, Count
from django.db.models.functions import Coalesce
from datetime import timedelta

def dashboard(request):
    today = timezone.localdate()

    today_sales = Sale.objects.filter(created_at__date=today)
    all_sales = Sale.objects.all()

    today_revenue = today_sales.aggregate(
        total=Coalesce(Sum('total'), Decimal('0.00'))
    )['total']

    today_sales_count = today_sales.count()

    total_revenue = all_sales.aggregate(
        total=Coalesce(Sum('total'), Decimal('0.00'))
    )['total']

    total_products = Product.objects.count()

    recent_sales = (
        Sale.objects
        .annotate(item_count=Coalesce(Sum('items__qty'), 0))
        .order_by('-created_at')[:5]
    )

    context = {
        'today_revenue': today_revenue,
        'today_sales_count': today_sales_count,
        'total_revenue': total_revenue,
        'total_products': total_products,
        'recent_sales': recent_sales,
    }

    return render(request, 'sidebar/dashboard.html', context)


def generate_invoice_number_from_id(sale_id):
    return f"INV-{sale_id:04d}"


def pos_billing(request):
    products = Product.objects.filter(is_active=True).select_related('category').prefetch_related('variants')
    cart = request.session.get("pos_cart", {})
    customer = request.session.get("pos_customer", {})
    open_checkout = request.session.get("open_checkout", False)

    if "open_checkout" in request.session:
        del request.session["open_checkout"]
        request.session.modified = True

    context = {
        "products": products,
        "cart_json": json.dumps(cart),
        "customer_json": json.dumps(customer),
        "open_checkout": open_checkout,
    }
    return render(request, "sidebar/pos_billing.html", context)


def products(request):
    products = Product.objects.select_related('category').prefetch_related('variants').all()
    form = ProductForm()
    context = {
        'products': products,
        'form': form,
    }
    return render(request, 'sidebar/products.html', context)


def sales_history(request):
    sales = Sale.objects.prefetch_related('items').all()

    total_revenue = sales.aggregate(
        total=Coalesce(Sum('total'), Decimal('0.00'))
    )['total']

    total_bills = sales.count()
    paid_bills_count = sales.filter(status='Paid').count()
    pending_bills_count = sales.filter(status='Pending').count()

    return render(request, 'sidebar/sales_history.html', {
        'sales': sales,
        'total_revenue': total_revenue,
        'total_bills': total_bills,
        'paid_bills_count': paid_bills_count,
        'pending_bills_count': pending_bills_count,
    })


def report(request):
    from_param = request.GET.get('from')
    to_param = request.GET.get('to')

    today = timezone.localdate()

    # ✅ Default = last 7 days
    from_date = parse_date(from_param) if from_param else today - timedelta(days=6)
    to_date = parse_date(to_param) if to_param else today

    # fallback safety
    if not from_date:
        from_date = today - timedelta(days=6)
    if not to_date:
        to_date = today

    # ✅ Correct filtering (IMPORTANT)
    sales = Sale.objects.filter(
        created_at__date__gte=from_date,
        created_at__date__lte=to_date
    )

    # ========================
    # SUMMARY
    # ========================
    total_revenue = sales.aggregate(
        total=Coalesce(Sum('total'), Decimal('0.00'))
    )['total']

    total_bills = sales.count()

    paid_bills_count = sales.filter(status='Paid').count()

    pending_balance = sales.aggregate(
        total=Coalesce(Sum('due'), Decimal('0.00'))
    )['total']

    # ========================
    # PAYMENT METHOD
    # ========================
    by_method = sales.values('payment_method').annotate(
        count=Count('id'),
        total=Coalesce(Sum('total'), Decimal('0.00'))
    ).order_by('-total')

    # ========================
    # TOP ITEMS
    # ========================
    top_items = (
        SaleItem.objects
        .filter(sale__in=sales)
        .values('product_name')
        .annotate(
            qty=Coalesce(Sum('qty'), 0),
            revenue=Coalesce(Sum('line_total'), Decimal('0.00'))
        )
        .order_by('-qty')[:10]
    )

    # ========================
    # DAILY SALES (CHART)
    # ========================
    daily_sales = (
        sales
        .annotate(date=TruncDate('created_at'))
        .values('date')
        .annotate(total=Coalesce(Sum('total'), Decimal('0.00')))
        .order_by('date')
    )

    # 🔥 DEBUG (remove later)
    print("FROM:", from_date)
    print("TO:", to_date)
    print("SALES:", sales.count())

    return render(request, 'sidebar/reports.html', {
        'total_revenue': total_revenue,
        'total_bills': total_bills,
        'paid_bills_count': paid_bills_count,
        'pending_balance': pending_balance,
        'by_method': by_method,
        'top_items': top_items,
        'daily_sales': daily_sales,

        # important for input fields
        'from': from_date,
        'to': to_date,
    })

def invoice_view(request, sale_id):
    sale = get_object_or_404(
        Sale.objects.prefetch_related("items"),
        id=sale_id
    )
    return render(request, "sidebar/invoice.html", {
        "sale": sale
    })


def pending(request):
    month = request.GET.get("month")

    pending_bills = Sale.objects.filter(status="Pending")

    # ✅ MONTH FILTER (backend fix)
    if month:
 
        pending_bills = pending_bills.filter(created_at__month=int(month))

    pending_bills = pending_bills.annotate(
        items_count=Count("items")
    ).order_by("-created_at")

    pending_bills_count = pending_bills.count()

    on_hold_amount = pending_bills.aggregate(
        total_amount=Coalesce(Sum("due"), Decimal("0.00"))
    )["total_amount"]

    collected_amount = pending_bills.aggregate(
        total_paid=Coalesce(Sum("amount_paid"), Decimal("0.00"))
    )["total_paid"]

    return render(request, "sidebar/pending_bills.html", {
        "pending_bills": pending_bills,
        "pending_bills_count": pending_bills_count,
        "on_hold_amount": on_hold_amount,
        "collected_amount": collected_amount,
        "selected_month": month,
    })

def add_product(request):
    if request.method == "POST":
        form = ProductForm(request.POST)

        if form.is_valid():
            product = form.save()

            labels = request.POST.getlist("variant_label[]")
            prices = request.POST.getlist("variant_price[]")

            for label, price in zip(labels, prices):
                if label.strip() and price.strip():
                    ProductVariant.objects.create(
                        product=product,
                        label=label.strip(),
                        price=price,
                    )

            return redirect("products")

        products = Product.objects.select_related('category').prefetch_related('variants').all()
        return render(request, 'sidebar/products.html', {
            'products': products,
            'form': form,
            'open_modal': True,
        })

    return redirect("products")


def edit_product(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if request.method == "POST":
        form = ProductForm(request.POST, instance=product)

        if form.is_valid():
            product = form.save()

            product.variants.all().delete()

            labels = request.POST.getlist("edit_variant_label[]")
            prices = request.POST.getlist("edit_variant_price[]")

            for label, price in zip(labels, prices):
                if label.strip() and price.strip():
                    ProductVariant.objects.create(
                        product=product,
                        label=label.strip(),
                        price=price,
                    )

            return redirect("products")

        products_list = Product.objects.select_related('category').prefetch_related('variants').all()
        return render(request, 'sidebar/products.html', {
            'products': products_list,
            'form': ProductForm(),
            'edit_form_errors': form.errors,
            'open_edit_modal': True,
            'edit_product_id': product.id,
        })

    return redirect("products")


def delete_product(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    if request.method == 'POST':
        product.delete()
    return redirect('products')


@require_POST
def save_pos_cart(request):
    try:
        data = json.loads(request.body)
        request.session["pos_cart"] = data.get("cart", {})
        request.session.modified = True
        return JsonResponse({"success": True})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=400)


@require_POST
def clear_pos_cart(request):
    request.session["pos_cart"] = {}
    request.session.modified = True
    return JsonResponse({"success": True})


@require_POST
def complete_pos_sale(request):
    try:
        data = json.loads(request.body)

        customer_name = data.get("customer_name", "").strip()
        customer_phone = data.get("customer_phone", "").strip()
        customer_address = data.get("customer_address", "").strip()
        payment_method = data.get("payment_method", "").strip() or "Cash"
        cart = data.get("cart", {})

        errors = {}

        if not customer_name:
            errors["customer_name"] = "Customer name is required."
        if not customer_phone:
            errors["customer_phone"] = "Phone number is required."
        if not customer_address:
            errors["customer_address"] = "Address is required."
        if not cart:
            errors["cart"] = "Cart is empty."

        try:
            subtotal = Decimal(str(data.get("subtotal", 0)))
            discount = Decimal(str(data.get("discount", 0)))
            tax = Decimal(str(data.get("tax", 0)))
            total = Decimal(str(data.get("total", 0)))
            amount_paid = Decimal(str(data.get("amount_paid", 0)))
            due = Decimal(str(data.get("due", 0)))
        except (InvalidOperation, TypeError, ValueError):
            return JsonResponse({
                "success": False,
                "error_type": "validation",
                "errors": {"amount": "Invalid amount values."}
            }, status=400)

        status = data.get("status", "").strip() or ("Pending" if due > 0 else "Paid")

        if discount > subtotal:
            errors["discount"] = "Discount cannot be greater than subtotal."

        if payment_method != "Pending":
            amount_paid = total
            due = Decimal("0.00")
            status = "Paid"
        else:
            due = total - amount_paid
            if due < 0:
                due = Decimal("0.00")
            status = "Pending" if due > 0 else "Paid"

        if errors:
            return JsonResponse({
                "success": False,
                "error_type": "validation",
                "errors": errors
            }, status=400)

        editing_sale_id = request.session.get("editing_sale_id")

        with transaction.atomic():
            if editing_sale_id:
                sale = get_object_or_404(Sale, id=editing_sale_id)

                # restore old stock first before replacing items
                for old_item in sale.items.select_related("product").all():
                    if old_item.product:
                        old_item.product.stock += old_item.qty
                        old_item.product.save(update_fields=["stock"])

                # remove old items
                sale.items.all().delete()

                # update existing sale
                sale.customer_name = customer_name
                sale.customer_phone = customer_phone
                sale.customer_address = customer_address
                sale.payment_method = payment_method
                sale.subtotal = subtotal
                sale.discount = discount
                sale.tax = tax
                sale.total = total
                sale.amount_paid = amount_paid.quantize(Decimal("0.01"))
                sale.due = due.quantize(Decimal("0.01"))
                sale.status = status
                sale.save()
            else:
                sale = Sale.objects.create(
                    invoice_number=f"TEMP-{int(timezone.now().timestamp())}",
                    customer_name=customer_name,
                    customer_phone=customer_phone,
                    customer_address=customer_address,
                    payment_method=payment_method,
                    subtotal=subtotal,
                    discount=discount,
                    tax=tax,
                    total=total,
                    amount_paid=amount_paid.quantize(Decimal("0.01")),
                    due=due.quantize(Decimal("0.01")),
                    status=status,
                )
                sale.invoice_number = generate_invoice_number_from_id(sale.id)
                sale.save(update_fields=["invoice_number"])

            calculated_subtotal = Decimal("0.00")

            for item_key, item in cart.items():
                item_id = str(item_key)
                item_name = item.get("name", "").strip()
                item_qty = int(item.get("qty", 0))
                item_price = Decimal(str(item.get("price", 0)))
                line_total = item_price * item_qty

                if item_qty <= 0:
                    raise ValueError(f"Invalid quantity for item: {item_name}")

                product = None
                variant = None
                variant_label = ""

                if "-" in item_id:
                    product_id, variant_id = item_id.split("-", 1)
                    product = Product.objects.filter(id=product_id).first()
                    variant = ProductVariant.objects.filter(id=variant_id, product_id=product_id).first()

                    if not product or not variant:
                        raise ValueError(f"Invalid variant item: {item_name}")

                    variant_label = variant.label

                    if product.stock < item_qty:
                        raise ValueError(f"Not enough stock for {item_name}")

                    product.stock -= item_qty
                    product.save(update_fields=["stock"])
                else:
                    product = Product.objects.filter(id=item_id).first()

                    if not product:
                        raise ValueError(f"Invalid product: {item_name}")

                    if product.stock < item_qty:
                        raise ValueError(f"Not enough stock for {item_name}")

                    product.stock -= item_qty
                    product.save(update_fields=["stock"])

                SaleItem.objects.create(
                    sale=sale,
                    product=product,
                    variant=variant,
                    product_name=product.name if product else item_name,
                    variant_label=variant_label,
                    price=item_price,
                    qty=item_qty,
                    line_total=line_total,
                )

                calculated_subtotal += line_total

            taxable_amount = calculated_subtotal - discount
            if taxable_amount < 0:
                taxable_amount = Decimal("0.00")

            calculated_tax = taxable_amount * Decimal("0.13")
            calculated_total = taxable_amount + calculated_tax

            if payment_method != "Pending":
                calculated_amount_paid = calculated_total
                calculated_due = Decimal("0.00")
                calculated_status = "Paid"
            else:
                calculated_amount_paid = amount_paid
                calculated_due = calculated_total - calculated_amount_paid
                if calculated_due < 0:
                    calculated_due = Decimal("0.00")
                calculated_status = "Pending" if calculated_due > 0 else "Paid"

            sale.subtotal = calculated_subtotal.quantize(Decimal("0.01"))
            sale.discount = discount.quantize(Decimal("0.01"))
            sale.tax = calculated_tax.quantize(Decimal("0.01"))
            sale.total = calculated_total.quantize(Decimal("0.01"))
            sale.amount_paid = calculated_amount_paid.quantize(Decimal("0.01"))
            sale.due = calculated_due.quantize(Decimal("0.01"))
            sale.status = calculated_status
            sale.save(update_fields=[
                "subtotal", "discount", "tax", "total",
                "amount_paid", "due", "status", "payment_method",
                "customer_name", "customer_phone", "customer_address"
            ])

            request.session["pos_cart"] = {}
            request.session["pos_customer"] = {}
            request.session.pop("editing_sale_id", None)
            request.session.modified = True

        return JsonResponse({
            "success": True,
            "message": "Sale completed successfully.",
            "invoice_number": sale.invoice_number
        })

    except json.JSONDecodeError:
        return JsonResponse({
            "success": False,
            "error_type": "json",
            "errors": {"json": "Invalid JSON data."}
        }, status=400)

    except ValueError as e:
        return JsonResponse({
            "success": False,
            "error_type": "validation",
            "errors": {"value": str(e)}
        }, status=400)

    except Exception as e:
        return JsonResponse({
            "success": False,
            "error_type": "server",
            "errors": {"server": str(e)}
        }, status=500)


def resume_pending_bill(request, sale_id):
    sale = get_object_or_404(Sale.objects.prefetch_related("items"), id=sale_id)

    if sale.status != "Pending":
        return redirect("sales_history")

    cart = {}

    for item in sale.items.all():
        if item.variant:
            key = f"{item.product.id}-{item.variant.id}"
        else:
            key = str(item.product.id)

        cart[key] = {
            "id": key,
            "name": item.product_name if not item.variant_label else f"{item.product_name} ({item.variant_label})",
            "price": float(item.price),
            "qty": item.qty,
        }

    request.session["pos_cart"] = cart
    request.session["pos_customer"] = {
        "name": sale.customer_name,
        "phone": sale.customer_phone,
        "address": sale.customer_address,
        "payment_method": sale.payment_method,
        "amount_paid": float(getattr(sale, "amount_paid", 0)),
    }
    request.session["open_checkout"] = True

    # important: remember which sale is being edited
    request.session["editing_sale_id"] = sale.id

    request.session.modified = True
    return redirect("pos_billing")


