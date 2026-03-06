from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User, Group
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.core.mail import send_mail
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal
from .models import Order, OrderItem, Review, Store, Product, PasswordResetToken
import secrets


def home(request):
    """
    Displays the home page of the app.
    Renders the main page users see after logging in
    or visiting the site normally.
    """
    return render(request, "ecommerce/home.html")


def register(request):
    """
    Handles user registration.
    Allows a enw user to register by providing a username, email,
    password, amd selecting vendor or buyer, then added to Django group
    """
    error = ""

    if request.method == "POST":
        username = request.POST["username"].strip()
        password1 = request.POST["password1"]
        password2 = request.POST["password2"]
        email = request.POST["email"].strip()
        account_type = request.POST.get("account_type", "Buyers")

        if User.objects.filter(username=username).exists():
            error = "Username already exists. Please choose another one."
        elif password1 != password2:
            error = "Passwords do not match."
        else:
            user = User.objects.create_user(
                username=username, password=password1, email=email
            )

            buyers_group, _ = Group.objects.get_or_create(name="Buyers")
            vendors_group, _ = Group.objects.get_or_create(name="Vendors")

            if account_type.strip().lower().startswith("vendor"):
                user.groups.add(vendors_group)
            else:
                user.groups.add(buyers_group)

            return redirect("home")

    return render(request, "ecommerce/register.html", {"error": error})


def login_user(request):
    """
    Handles user login.
    Authenticates a user using their username and password.
    If successful, session is created and is redirected to homepage.
    """
    error = ""

    if request.method == "POST":
        username = request.POST["username"].strip()
        password = request.POST["password"]

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect("home")
        else:
            error = "Invalid username or password."

    return render(request, "ecommerce/login.html", {"error": error})


def logout_user(request):
    """
    Logs the user out
    """
    logout(request)
    return redirect("home")


def forgot_password(request):
    if request.method == "POST":
        email = request.POST.get("email", "").strip()

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return render(
                request,
                "ecommerce/forgot_password.html",
                {"message": "If that email exists, a reset link was sent."},
            )

        token = secrets.token_urlsafe(16)
        PasswordResetToken.objects.filter(user=user).delete()
        PasswordResetToken.objects.create(user=user, token=token)

        reset_url = request.build_absolute_uri(f"/reset-password/{token}/")

        send_mail(
            subject="Password Reset",
            message=f"Hi {user.username},\n\nUse this link to reset your password:\n{reset_url}\n\nThis link expires in 10 minutes.",
            from_email=None,
            recipient_list=[user.email],
        )

        return render(
            request,
            "ecommerce/forgot_password.html",
            {"message": "If that email exists, a reset link was sent."},
        )

    return render(request, "ecommerce/forgot_password.html")


def reset_password(request, token):
    try:
        prt = PasswordResetToken.objects.get(token=token)
    except PasswordResetToken.DoesNotExist:
        return render(
            request,
            "ecommerce/reset_password.html",
            {"error": "Invalid or expired link."},
        )

    if timezone.now() > prt.created_at + timedelta(minutes=10):
        prt.delete()
        return render(
            request,
            "ecommerce/reset_password.html",
            {"error": "Invalid or expired link."},
        )

    if request.method == "POST":
        password = request.POST.get("password", "")
        password2 = request.POST.get("password2", "")

        if not password or password != password2:
            return render(
                request,
                "ecommerce/reset_password.html",
                {"token": token, "error": "Passwords must match."},
            )

        user = prt.user
        user.set_password(password)
        user.save()
        prt.delete()

        return redirect("login")

    return render(request, "ecommerce/reset_password.html", {"token": token})


@login_required(login_url="/login/")
def dashboard(request):
    """
    Displays the user dashboard.
    Only shown to authenticated users.
    """
    return render(request, "ecommerce/dashboard.html")


@login_required(login_url="/login/")
def vendor_dashboard(request):
    """
    Displays the vendor dashboard.
    Checks if authenticated users belong to the vendors page.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    return render(request, "ecommerce/vendor_dashboard.html")


@login_required(login_url="/login/")
def vendor_stores(request):
    """
    Displays vendor stores.
    Only vendors can view their own stores.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    stores = Store.objects.filter(vendor=request.user)
    return render(request, "ecommerce/vendor_stores.html", {"stores": stores})


@login_required(login_url="/login/")
def create_store(request):
    """
    Allows vendors to create a store.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    message = ""

    if request.method == "POST":
        name = request.POST["name"].strip()
        description = request.POST["description"].strip()

        if name == "":
            message = "Store name is required."
        else:
            Store.objects.create(
                vendor=request.user, name=name, description=description
            )
            return redirect("vendor_stores")

    return render(request, "ecommerce/create_store.html", {"message": message})


@login_required(login_url="/login/")
def create_product(request, store_id):
    """
    Allows vendors to add a product to their store.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    store = get_object_or_404(Store, id=store_id, vendor=request.user)
    message = ""

    if request.method == "POST":
        name = request.POST["name"].strip()
        description = request.POST["description"].strip()
        price = request.POST["price"].strip()

        if name == "" or price == "":
            message = "Product name and price are required."
        else:
            try:
                Product.objects.create(
                    store=store,
                    name=name,
                    description=description,
                    price=Decimal(price),
                )
                return redirect("vendor_store_detail", store_id=store.id)
            except:
                message = "Please enter a valid price."

    return render(
        request, "ecommerce/create_product.html", {"store": store, "message": message}
    )


@login_required(login_url="/login/")
def vendor_store_detail(request, store_id):
    """
    Displays a vendor store and its products.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    store = get_object_or_404(Store, id=store_id, vendor=request.user)
    products_qs = Product.objects.filter(store=store)
    return render(
        request,
        "ecommerce/vendor_store_detail.html",
        {"store": store, "products": products_qs},
    )


@login_required(login_url="/login/")
def edit_store(request, store_id):
    """
    Allows vendors to edit their store.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    store = get_object_or_404(Store, id=store_id, vendor=request.user)
    message = ""

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()

        if name == "":
            message = "Store name is required."
        else:
            store.name = name
            store.description = description
            store.save()
            return redirect("vendor_stores")

    return render(
        request,
        "ecommerce/edit_store.html",
        {"store": store, "message": message},
    )


@login_required(login_url="/login/")
def delete_store(request, store_id):
    """
    Allows vendors to delete their store.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    store = get_object_or_404(Store, id=store_id, vendor=request.user)

    if request.method == "POST":
        store.delete()
        return redirect("vendor_stores")

    return render(request, "ecommerce/delete_store.html", {"store": store})


@login_required(login_url="/login/")
def edit_product(request, product_id):
    """
    Allows vendors to edit a product in their store.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    product = get_object_or_404(
        Product, id=product_id, store__vendor=request.user
    )
    message = ""

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        price = request.POST.get("price", "").strip()

        if name == "" or price == "":
            message = "Product name and price are required."
        else:
            try:
                product.name = name
                product.description = description
                product.price = Decimal(price)
                product.save()
                return redirect("vendor_store_detail", store_id=product.store.id)
            except:
                message = "Please enter a valid price."

    return render(
        request,
        "ecommerce/edit_product.html",
        {"product": product, "message": message},
    )


@login_required(login_url="/login/")
def delete_product(request, product_id):
    """
    Allows vendors to delete a product in their store.
    """
    if not request.user.groups.filter(name="Vendors").exists():
        return redirect("home")

    product = get_object_or_404(
        Product, id=product_id, store__vendor=request.user
    )

    if request.method == "POST":
        store_id = product.store.id
        product.delete()
        return redirect("vendor_store_detail", store_id=store_id)

    return render(
        request,
        "ecommerce/delete_product.html",
        {"product": product},
    )


def products(request):
    """
    Choose vendor,
    choose store,
    view products for that store
    """
    vendors = User.objects.filter(groups__name="Vendors").distinct()

    vendor_id = request.GET.get("vendor")
    store_id = request.GET.get("store")

    selected_vendor = None
    selected_store = None
    stores = Store.objects.none()
    products_qs = Product.objects.none()

    if vendor_id:
        selected_vendor = get_object_or_404(User, id=vendor_id)
        stores = Store.objects.filter(vendor=selected_vendor)

        if store_id:
            selected_store = get_object_or_404(
                Store, id=store_id, vendor=selected_vendor
            )
            products_qs = Product.objects.filter(store=selected_store)

    context = {
        "vendors": vendors,
        "selected_vendor": selected_vendor,
        "stores": stores,
        "selected_store": selected_store,
        "products": products_qs,
        "is_buyer": is_buyer(request.user),
    }
    return render(request, "ecommerce/products.html", context)


@require_POST
@login_required(login_url="/login/")
def add_to_cart(request):
    """
    Adds item to the cart.
    """
    if not is_buyer(request.user):
        return redirect("home")

    product_id = request.POST.get("product_id")
    quantity = request.POST.get("quantity", "1")

    if not product_id:
        return redirect("products")

    try:
        qty_int = int(quantity)
        if qty_int < 1:
            qty_int = 1
    except ValueError:
        qty_int = 1

    cart = request.session.get("cart", {})
    existing_qty = int(cart.get(str(product_id), 0))
    cart[str(product_id)] = existing_qty + qty_int

    request.session["cart"] = cart
    request.session.modified = True

    return redirect("cart")


def cart(request):
    """
    Displays the cart with items and quantities.
    """
    if not is_buyer(request.user):
        return redirect("home")

    cart_dict = request.session.get("cart", {})
    cart_items = []
    to_remove = []

    for product_id, qty in cart_dict.items():
        try:
            product = Product.objects.get(id=product_id)
            cart_items.append((product, int(qty)))
        except Product.DoesNotExist:
            to_remove.append(product_id)

    for product_id in to_remove:
        cart_dict.pop(product_id, None)

    request.session["cart"] = cart_dict
    return render(request, "ecommerce/cart.html", {"cart_items": cart_items})


@require_POST
@login_required(login_url="/login/")
def clear_cart(request):
    """
    Clears the cart.
    """
    if not is_buyer(request.user):
        return redirect("home")

    request.session["cart"] = {}
    request.session.modified = True
    return redirect("cart")


PRICE_LIST = {
    "Item A": 10,
    "Item B": 20,
}


@login_required(login_url="/login/")
def checkout(request):
    """
    Create an invoice
    send it by email
    and save the order.
    """
    if not is_buyer(request.user):
        return redirect("home")

    cart_dict = request.session.get("cart", {})
    cart_items = []
    total = Decimal("0.00")

    for product_id, qty in cart_dict.items():
        product = get_object_or_404(Product, id=product_id)
        qty_int = int(qty)
        price = product.price
        line_total = Decimal(qty_int) * price

        total += line_total
        cart_items.append((product, qty_int, price, line_total))

    if request.method == "POST":
        invoice_lines = [f"Invoice for {request.user.username}", ""]

        for product, qty_int, price, line_total in cart_items:
            invoice_lines.append(
                f"{product.name} x{qty_int} @ ${price} = ${line_total:.2f}"
            )

        invoice_lines.append("")
        invoice_lines.append(f"TOTAL: ${total:.2f}")
        invoice_text = "\n".join(invoice_lines)
        recipient = request.user.email if request.user.email else "test@example.com"

        send_mail(
            subject="Your Invoice",
            message=invoice_text,
            from_email=None,
            recipient_list=[recipient],
        )

        order = Order.objects.create(user=request.user)

        for product, qty_int, price, line_total in cart_items:
            OrderItem.objects.create(
                order=order, item_name=product.name, quantity=qty_int, price=price
            )

        request.session["cart"] = {}
        return render(request, "ecommerce/checkout_success.html")

    return render(
        request, "ecommerce/checkout.html", {"cart_items": cart_items, "total": total}
    )


@login_required(login_url="/login/")
def leave_review(request):
    """
    Choose a product and mark review verified if the
    buyer previously purchased it.
    """
    if not is_buyer(request.user):
        return redirect("home")

    message = ""
    products = Product.objects.all()

    if request.method == "POST":
        product_id = request.POST.get("product_id")
        rating = request.POST.get("rating")
        comment = request.POST.get("comment", "").strip()

        if not product_id or not rating:
            message = "Please select a product and rating."
        else:
            product = get_object_or_404(Product, id=product_id)

            verified = OrderItem.objects.filter(
                order__user=request.user, item_name=product.name
            ).exists()

            Review.objects.create(
                user=request.user,
                item_name=product.name,
                rating=int(rating),
                comment=comment,
                is_verified=verified,
            )

            status = "Verified" if verified else "Unverified"
            message = f"Review submitted ({status})."

    reviews = Review.objects.all()
    return render(
        request,
        "ecommerce/review.html",
        {"message": message, "reviews": reviews, "products": products},
    )


def is_vendor(user):
    return user.is_authenticated and user.groups.filter(name="Vendors").exists()


def is_buyer(user):
    return user.is_authenticated and user.groups.filter(name="Buyers").exists()