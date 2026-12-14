const API = {
  products: "/api/products",
  cart: "/api/cart",
  checkout: "/api/checkout",
};

const state = {
  products: [],
  cart: { items: [], total: null, item_count: 0 },
  busy: false,
};

const productGrid = document.querySelector("#product-grid");
const cartItems = document.querySelector("#cart-items");
const cartCount = document.querySelector("#cart-count");
const cartCountLabel = document.querySelector("#cart-count-label");
const cartTotal = document.querySelector("#cart-total");
const checkoutButton = document.querySelector("#checkout-button");
const catalogMessage = document.querySelector("#catalog-message");
const cartMessage = document.querySelector("#cart-message");

const money = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

function showMessage(element, message, success = false) {
  element.textContent = message;
  element.classList.toggle("success", success);
  element.hidden = !message;
}

async function requestJson(url, options = {}) {
  let response;
  try {
    response = await fetch(url, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error("Could not reach the store. Check that Flask is running and try again.");
    }
    throw error;
  }

  let payload = {};
  try {
    payload = await response.json();
  } catch {
    if (response.ok) {
      throw new Error("The server returned an unreadable response. Please try again.");
    }
  }

  if (!response.ok) {
    throw new Error(payload.message || payload.error || "The request could not be completed.");
  }
  return payload;
}

function productId(product) {
  return product.id ?? product.product_id;
}

function displayPrice(value) {
  const amount = Number(value);
  return Number.isFinite(amount) ? money.format(amount) : "Price unavailable";
}

function renderProducts() {
  productGrid.replaceChildren();

  if (state.products.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-message";
    empty.textContent = "No products are available right now.";
    productGrid.append(empty);
    return;
  }

  for (const product of state.products) {
    const stock = Number(product.stock ?? product.stock_quantity ?? 0);
    const card = document.createElement("article");
    card.className = "product-card";

    const imageBox = document.createElement("div");
    imageBox.className = "product-image";
    if (product.image_url) {
      const image = document.createElement("img");
      image.src = product.image_url;
      image.alt = product.name || "Product image";
      image.loading = "lazy";
      imageBox.append(image);
    } else {
      const fallback = document.createElement("span");
      fallback.className = "product-image-fallback";
      fallback.setAttribute("aria-hidden", "true");
      fallback.textContent = product.emoji || "📦";
      imageBox.append(fallback);
    }

    const name = document.createElement("h2");
    name.className = "product-name";
    name.textContent = product.name || "Unnamed product";

    const category = document.createElement("p");
    category.className = "product-category";
    category.textContent = product.category || "Everyday tech";

    const price = document.createElement("div");
    price.className = "product-price";
    price.textContent = displayPrice(product.price);

    const stockLabel = document.createElement("p");
    stockLabel.className = `product-stock${stock > 0 ? "" : " out-of-stock"}`;
    stockLabel.textContent = stock > 0 ? `${stock} in stock` : "Out of stock";

    const addButton = document.createElement("button");
    addButton.className = "add-button";
    addButton.type = "button";
    addButton.textContent = "Add to cart";
    addButton.disabled = stock <= 0 || state.busy;
    addButton.addEventListener("click", () => updateCart({
      method: "POST",
      url: API.cart,
      body: { product_id: productId(product), quantity: 1 },
      successMessage: `${product.name || "Product"} added to your cart.`,
    }));

    card.append(imageBox, category, name, price, stockLabel, addButton);
    productGrid.append(card);
  }
}

function lineProductId(item) {
  return item.product_id ?? item.id;
}

function renderCart() {
  const items = Array.isArray(state.cart.items) ? state.cart.items : [];
  cartItems.replaceChildren();

  if (items.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-message";
    empty.textContent = "Your cart is empty.";
    cartItems.append(empty);
  }

  for (const item of items) {
    const row = document.createElement("div");
    row.className = "cart-row";

    const description = document.createElement("div");
    description.className = "cart-product";
    description.textContent = `${item.name || "Product"} × ${item.quantity}`;

    const controls = document.createElement("div");
    controls.className = "cart-controls";

    const quantityControls = document.createElement("div");
    quantityControls.className = "quantity-controls";
    quantityControls.setAttribute("aria-label", `Quantity for ${item.name || "product"}`);

    const decrease = document.createElement("button");
    decrease.className = "quantity-button";
    decrease.type = "button";
    decrease.textContent = "−";
    decrease.setAttribute("aria-label", `Decrease ${item.name || "product"} quantity`);
    decrease.disabled = state.busy || Number(item.quantity) <= 1;
    decrease.addEventListener("click", () => updateCart({
      method: "PUT",
      url: API.cart,
      body: { product_id: lineProductId(item), quantity: Number(item.quantity) - 1 },
    }));

    const quantity = document.createElement("span");
    quantity.textContent = item.quantity;

    const increase = document.createElement("button");
    increase.className = "quantity-button";
    increase.type = "button";
    increase.textContent = "+";
    increase.setAttribute("aria-label", `Increase ${item.name || "product"} quantity`);
    increase.disabled = state.busy || (Number.isFinite(Number(item.stock)) && Number(item.quantity) >= Number(item.stock));
    increase.addEventListener("click", () => updateCart({
      method: "PUT",
      url: API.cart,
      body: { product_id: lineProductId(item), quantity: Number(item.quantity) + 1 },
    }));

    quantityControls.append(decrease, quantity, increase);

    const remove = document.createElement("button");
    remove.className = "remove-button";
    remove.type = "button";
    remove.textContent = "Remove";
    remove.disabled = state.busy;
    remove.addEventListener("click", () => updateCart({
      method: "DELETE",
      url: `${API.cart}/${encodeURIComponent(lineProductId(item))}`,
      successMessage: `${item.name || "Product"} removed from your cart.`,
    }));

    const subtotal = document.createElement("span");
    subtotal.className = "cart-subtotal";
    subtotal.textContent = displayPrice(item.subtotal);

    controls.append(quantityControls, remove);
    row.append(description, controls, subtotal);
    cartItems.append(row);
  }

  cartCount.textContent = String(state.cart.item_count ?? 0);
  if (cartCountLabel) {
    const itemCount = state.cart.item_count ?? 0;
    cartCountLabel.textContent = `${itemCount} ${itemCount === 1 ? "item" : "items"}`;
  }
  cartTotal.textContent = state.cart.total == null ? money.format(0) : displayPrice(state.cart.total);
  checkoutButton.disabled = state.busy || items.length === 0;
}

async function loadProducts() {
  const payload = await requestJson(API.products);
  state.products = Array.isArray(payload) ? payload : payload.products;
  if (!Array.isArray(state.products)) {
    throw new Error("The products response is missing its products list.");
  }
  renderProducts();
}

async function loadCart() {
  const payload = await requestJson(API.cart);
  if (!Array.isArray(payload.items) || payload.total == null || payload.item_count == null) {
    throw new Error("The cart response must include items, a server-calculated total, and item_count.");
  }
  state.cart = payload;
  renderCart();
}

async function refreshStore() {
  const results = await Promise.allSettled([loadProducts(), loadCart()]);
  const productFailure = results[0].status === "rejected" ? results[0].reason : null;
  const cartFailure = results[1].status === "rejected" ? results[1].reason : null;
  showMessage(catalogMessage, productFailure ? productFailure.message : "");
  showMessage(cartMessage, cartFailure ? cartFailure.message : "");
  if (cartFailure) {
    cartItems.replaceChildren();
    cartItems.append(Object.assign(document.createElement("p"), {
      className: "empty-message",
      textContent: "Cart information could not be loaded.",
    }));
    checkoutButton.disabled = true;
  }
}

async function updateCart({ method, url, body, successMessage }) {
  state.busy = true;
  renderProducts();
  renderCart();
  showMessage(cartMessage, "");

  try {
    await requestJson(url, {
      method,
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    await Promise.all([loadProducts(), loadCart()]);
    showMessage(cartMessage, successMessage || "");
  } catch (error) {
    showMessage(cartMessage, error.message);
  } finally {
    state.busy = false;
    renderProducts();
    renderCart();
  }
}

checkoutButton.addEventListener("click", async () => {
  state.busy = true;
  renderProducts();
  renderCart();
  showMessage(cartMessage, "");

  try {
    const result = await requestJson(API.checkout, { method: "POST", body: "{}" });
    await Promise.all([loadProducts(), loadCart()]);
    showMessage(cartMessage, result.message || "Order placed successfully.", true);
  } catch (error) {
    showMessage(cartMessage, error.message);
  } finally {
    state.busy = false;
    renderProducts();
    renderCart();
  }
});

refreshStore();
