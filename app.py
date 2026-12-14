"""SmartCart Flask API, served by a single multi-threaded Waitress process."""

import hmac
import json
import logging
import os
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from logging.config import dictConfig

from flask import Flask, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException
from waitress import serve


def configure_logging():
    """Configure one-line JSON logs for application and HTTP request events."""

    class JsonFormatter(logging.Formatter):
        """Format log records as structured JSON without exposing request secrets."""

        def format(self, record):
            """Serialize standard fields and explicitly supplied event attributes."""
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "message": record.getMessage(),
            }
            for field in ("event", "method", "path", "status_code", "duration_ms"):
                if hasattr(record, field):
                    entry[field] = getattr(record, field)
            return json.dumps(entry, ensure_ascii=True)

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"json": {"()": JsonFormatter}},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                }
            },
            "root": {"level": os.environ.get("LOG_LEVEL", "INFO"), "handlers": ["console"]},
        }
    )


configure_logging()
logger = logging.getLogger("smartcart")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "").lower()
    in ("1", "true", "yes"),
)

if not os.environ.get("FLASK_SECRET_KEY"):
    logger.warning(
        "FLASK_SECRET_KEY is unset; using a temporary key that changes on restart",
        extra={"event": "temporary_session_key"},
    )

APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
DEMO_TOKEN = os.environ.get("SMARTCART_DEMO_TOKEN")
DEMO_SLOW_CHECKOUT_SECONDS = float(os.environ.get("DEMO_SLOW_CHECKOUT_SECONDS", "3"))
if not 0 <= DEMO_SLOW_CHECKOUT_SECONDS <= 10:
    raise ValueError("DEMO_SLOW_CHECKOUT_SECONDS must be between 0 and 10")

PRODUCTS = {
    "headphones": {
        "id": "headphones",
        "name": "Wireless Headphones",
        "price": Decimal("2499.00"),
        "stock": 12,
        "category": "audio",
        "image_url": "/static/img/head%20phones.jpeg",
    },
    "keyboard": {
        "id": "keyboard",
        "name": "Mechanical Keyboard",
        "price": Decimal("3299.00"),
        "stock": 8,
        "category": "computer",
        "image_url": "/static/img/keyboard.jpeg",
    },
    "mouse": {
        "id": "mouse",
        "name": "Wireless Mouse",
        "price": Decimal("1199.00"),
        "stock": 20,
        "category": "computer",
        "image_url": "/static/img/mouse.jpeg",
    },
    "usb-cable": {
        "id": "usb-cable",
        "name": "USB-C Cable",
        "price": Decimal("399.00"),
        "stock": 30,
        "category": "accessories",
        "image_url": "/static/img/usbcable.jpeg",
    },
}

# Each cart maps product IDs to quantities; the lock protects carts and stock together.
CARTS = {}
STATE_LOCK = threading.RLock()


def _money(amount):
    """Convert a Decimal amount to a JSON-friendly, two-decimal numeric value."""
    return float(amount.quantize(Decimal("0.01")))


def _cart_id():
    """Return the browser session's cart key, creating one on its first request."""
    if "cart_id" not in session:
        session["cart_id"] = secrets.token_urlsafe(24)
    return session["cart_id"]


def _cart_snapshot(cart_id):
    """Build the public cart representation and calculate its bill server-side."""
    quantities = CARTS.setdefault(cart_id, {})
    items = []
    total = Decimal("0.00")
    item_count = 0

    for product_id, quantity in quantities.items():
        product = PRODUCTS[product_id]
        subtotal = product["price"] * quantity
        total += subtotal
        item_count += quantity
        items.append(
            {
                "id": product_id,
                "product_id": product_id,
                "name": product["name"],
                "price": _money(product["price"]),
                "quantity": quantity,
                "stock": product["stock"],
                "subtotal": _money(subtotal),
            }
        )

    return {"items": items, "total": _money(total), "item_count": item_count}


def _json_object():
    """Read a JSON object request body or return a descriptive 400 response."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, (jsonify(error="invalid_input", message="A JSON object is required."), 400)
    return payload, None


def _positive_quantity(value):
    """Check that a cart quantity is a positive integer, excluding booleans."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _validate_cart_stock(cart):
    """Return a conflict response if any cart line exceeds current inventory."""
    for product_id, quantity in cart.items():
        product = PRODUCTS[product_id]
        if quantity > product["stock"]:
            return (
                jsonify(
                    error="insufficient_stock",
                    message=f"Only {product['stock']} units of {product['name']} are available.",
                ),
                409,
            )
    return None


def _demo_simulation():
    """Validate optional lab simulation headers and return the selected mode."""
    simulation = request.headers.get("X-Demo-Simulation")
    if not simulation:
        return None, None
    supplied_token = request.headers.get("X-Demo-Token", "")
    if not DEMO_TOKEN or not hmac.compare_digest(supplied_token, DEMO_TOKEN):
        return None, (
            jsonify(error="forbidden", message="A valid configured demo token is required."),
            403,
        )
    if simulation not in ("slow-checkout", "payment-failure"):
        return None, (
            jsonify(error="invalid_input", message="Unknown demo simulation."),
            400,
        )
    return simulation, None


@app.before_request
def start_request_timer():
    """Record a monotonic start time for structured request duration logs."""
    request.environ["smartcart.request_started"] = time.perf_counter()


@app.after_request
def log_request(response):
    """Log the method, path, status, and duration for every HTTP response."""
    started = request.environ.get("smartcart.request_started", time.perf_counter())
    logger.info(
        "http_request",
        extra={
            "event": "http_request",
            "method": request.method,
            "path": request.path,
            "status_code": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    )
    return response


@app.errorhandler(HTTPException)
def handle_http_error(error):
    """Return framework HTTP errors as JSON instead of Flask's HTML pages."""
    return (
        jsonify(
            error=error.name.lower().replace(" ", "_"),
            message=error.description,
        ),
        error.code,
    )


@app.get("/")
def home():
    """Serve the existing SmartCart storefront."""
    return render_template("index.html")


@app.get("/api/products")
def list_products():
    """List catalogue products, prices, and current inventory."""
    with STATE_LOCK:
        products = [
            {
                **product,
                "price": _money(product["price"]),
            }
            for product in PRODUCTS.values()
        ]
    return jsonify(products)


@app.route("/api/cart", methods=["GET", "POST", "PUT"])
def manage_cart():
    """Read the session cart, add a quantity, or set a product quantity."""
    cart_id = _cart_id()
    if request.method == "GET":
        with STATE_LOCK:
            return jsonify(_cart_snapshot(cart_id))

    payload, error_response = _json_object()
    if error_response:
        return error_response
    product_id = payload.get("product_id")
    quantity = payload.get("quantity")
    if not isinstance(product_id, str) or not product_id.strip():
        return jsonify(error="invalid_input", message="product_id must be a non-empty string."), 400
    if not _positive_quantity(quantity):
        return jsonify(error="invalid_input", message="quantity must be a positive integer."), 400
    if product_id not in PRODUCTS:
        return jsonify(error="not_found", message="Product not found."), 404

    with STATE_LOCK:
        cart = CARTS.setdefault(cart_id, {})
        product = PRODUCTS[product_id]
        new_quantity = cart.get(product_id, 0) + quantity if request.method == "POST" else quantity
        if new_quantity > product["stock"]:
            return (
                jsonify(
                    error="insufficient_stock",
                    message=f"Only {product['stock']} units of {product['name']} are available.",
                ),
                409,
            )
        cart[product_id] = new_quantity
        return jsonify(_cart_snapshot(cart_id))


@app.delete("/api/cart/<product_id>")
def remove_cart_item(product_id):
    """Remove one product from the current session cart."""
    if product_id not in PRODUCTS:
        return jsonify(error="not_found", message="Product not found."), 404
    with STATE_LOCK:
        cart = CARTS.setdefault(_cart_id(), {})
        if product_id not in cart:
            return jsonify(error="not_found", message="Product is not in this cart."), 404
        del cart[product_id]
        return jsonify(_cart_snapshot(_cart_id()))


@app.post("/api/checkout")
def checkout():
    """Validate and atomically deduct stock, confirm the order, and clear the cart."""
    simulation, error_response = _demo_simulation()
    if error_response:
        return error_response

    cart_id = _cart_id()
    with STATE_LOCK:
        cart = CARTS.setdefault(cart_id, {})
        if not cart:
            return jsonify(error="invalid_input", message="Your cart is empty."), 400
        stock_error = _validate_cart_stock(cart)
        if stock_error:
            return stock_error

    if simulation == "slow-checkout":
        time.sleep(DEMO_SLOW_CHECKOUT_SECONDS)
    if simulation == "payment-failure":
        return jsonify(error="payment_failed", message="The simulated payment was declined."), 400

    with STATE_LOCK:
        cart = CARTS.setdefault(cart_id, {})
        if not cart:
            return jsonify(error="invalid_input", message="Your cart is empty."), 400
        stock_error = _validate_cart_stock(cart)
        if stock_error:
            return stock_error

        order_items = _cart_snapshot(cart_id)["items"]
        total = _cart_snapshot(cart_id)["total"]
        for product_id, quantity in cart.items():
            PRODUCTS[product_id]["stock"] -= quantity
        cart.clear()

    order_id = str(uuid.uuid4())
    logger.info("order_confirmed", extra={"event": "order_confirmed"})
    return jsonify(
        message="Order placed successfully.",
        order_id=order_id,
        total=total,
        items=order_items,
    )


@app.get("/health")
def health():
    """Report that the in-process API is ready to receive requests."""
    return jsonify(status="ok", version=APP_VERSION)


@app.get("/version")
def version():
    """Return the deployed application version from APP_VERSION."""
    return jsonify(version=APP_VERSION)


@app.get("/api/recommendations")
def recommendations():
    """Recommend up to three in-stock products related to the current cart."""
    cart_id = _cart_id()
    with STATE_LOCK:
        cart = CARTS.setdefault(cart_id, {})
        categories = {
            PRODUCTS[product_id]["category"]
            for product_id, quantity in cart.items()
            if quantity > 0
        }
        candidates = [
            product
            for product_id, product in PRODUCTS.items()
            if product_id not in cart and product["stock"] > 0
        ]
        candidates.sort(
            key=lambda product: (
                product["category"] not in categories,
                -product["stock"],
                product["id"],
            )
        )
        result = [
            {**product, "price": _money(product["price"])}
            for product in candidates[:3]
        ]
    return jsonify(recommendations=result)


if __name__ == "__main__":
    """Start one Waitress process with multiple request-handling threads."""
    serve(
        app,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8080")),
        threads=int(os.environ.get("WAITRESS_THREADS", "8")),
    )
