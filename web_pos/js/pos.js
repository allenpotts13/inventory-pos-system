WebPOS.prototype.loadProducts = async function () {
  try {
    document.getElementById("products-loading").style.display = "block";
    document.getElementById("products-grid").innerHTML = "";

    this.products = await this.apiRequest("/products?active_only=true");

    // Mark gift card products as virtual for special handling
    this.products = this.products.map((product) => {
      if (product.category === "cards") {
        return { ...product, is_virtual: true };
      }
      return product;
    });
    this.filteredProducts = [...this.products];

    // Load stock levels for all products in one request
    await this.loadBulkStock();

    document.getElementById("products-loading").style.display = "none";
    this.renderProducts();

    const cardCount = this.products.filter(
      (p) => p.category === "cards",
    ).length;
    this.showAlert(
      "pos-alerts",
      `Loaded ${this.products.length} products successfully${cardCount > 0 ? ` (including ${cardCount} punch cards)` : ""}`,
      "success",
    );
  } catch (error) {
    console.error("Failed to load products:", error);
    document.getElementById("products-loading").style.display = "none";
    this.showAlert(
      "pos-alerts",
      `Failed to load products: ${error.message}`,
      "error",
    );
  }
};

WebPOS.prototype.loadBulkStock = async function () {
  try {
    this.stockCache.clear();

    const stockLevels = await this.apiRequest("/stock/bulk");

    // Cache stock levels by product ID
    stockLevels.forEach((stock) => {
      this.stockCache.set(stock.product_id, stock);
    });

    console.log(
      `Loaded stock levels for ${stockLevels.length} products in one request`,
    );
  } catch (error) {
    console.error("Failed to load bulk stock:", error);
    // Don't throw error - products can still be displayed without stock info
  }
};

WebPOS.prototype.filterProducts = function () {
  this.filteredProducts = this.products.filter((product) => {
    const matchesCategory =
      this.currentCategory === "all" ||
      product.category?.toLowerCase() === this.currentCategory?.toLowerCase();
    const matchesSearch = product.name.toLowerCase().includes(this.searchTerm);
    return matchesCategory && matchesSearch;
  });

  this.renderProducts();
};

// Performance optimized product rendering
WebPOS.prototype.renderProducts = async function () {
  const grid = document.getElementById("products-grid");

  if (this.filteredProducts.length === 0) {
    grid.innerHTML = '<div class="loading">No products found</div>';
    return;
  }

  // Use document fragment for better performance
  const fragment = document.createDocumentFragment();

  // Separate virtual products (cards) from regular inventory products
  const regularProducts = this.filteredProducts.filter((p) => !p.is_virtual);
  const virtualProducts = this.filteredProducts.filter((p) => p.is_virtual);

  // Render regular products using cached stock levels
  regularProducts.forEach((product) => {
    const stock = this.stockCache.get(product.id);
    const stockLevel = stock ? stock.on_hand : 0;
    const stockClass =
      stockLevel > 10
        ? "stock-good"
        : stockLevel > 0
          ? "stock-low"
          : "stock-out";
    const stockText =
      stockLevel > 0 ? `${stockLevel} in stock` : "Out of stock";

    const productCard = document.createElement("div");
    productCard.className = `product-card ${stockLevel <= 0 ? "out-of-stock" : ""}`;
    if (stockLevel <= 0) {
      productCard.style.opacity = "0.6";
      productCard.style.cursor = "not-allowed";
    }

    productCard.innerHTML = `
                <div class="product-name">${this.escapeHtml(product.name)}</div>
                <div class="product-details">
                    ${product.size_ml ? `${product.size_ml}${product.unit}` : product.unit}
                    ${product.category ? ` • ${product.category}` : ""}
                </div>
                <div class="product-price">$${product.price_per_unit.toFixed(2)}</div>
                <div class="product-stock ${stockClass}">${stockText}</div>
            `;

    productCard.addEventListener("click", () => this.addToCart(product.id));
    fragment.appendChild(productCard);
  });

  // Render virtual products (always available)
  virtualProducts.forEach((product) => {
    const productCard = document.createElement("div");
    productCard.className = "product-card virtual-product";

    productCard.innerHTML = `
                <div class="product-name">${this.escapeHtml(product.name)} 🎫</div>
                <div class="product-details">
                    ${product.unit}
                    ${product.category ? ` • ${product.category}` : ""}
                </div>
                <div class="product-price">$${product.price_per_unit.toFixed(2)}</div>
                <div class="product-stock stock-good">Always Available</div>
            `;

    productCard.addEventListener("click", () => this.addToCart(product.id));
    fragment.appendChild(productCard);
  });

  grid.innerHTML = "";
  grid.appendChild(fragment);
};

WebPOS.prototype.addToCart = async function (productId) {
  const product = this.products.find((p) => p.id === productId);
  if (!product) return;

  // Virtual products (like gift cards) skip stock checking
  if (!product.is_virtual) {
    // Check stock for regular products using cached data
    const stock = this.stockCache.get(productId);
    if (!stock || stock.on_hand <= 0) {
      this.showAlert("pos-alerts", `${product.name} is out of stock`, "error");
      return;
    }

    // Check if item already in cart against stock levels
    const existingItem = this.cart.find(
      (item) => item.product_id === productId,
    );
    if (existingItem && existingItem.quantity >= stock.on_hand) {
      this.showAlert(
        "pos-alerts",
        `Cannot add more ${product.name} - insufficient stock`,
        "error",
      );
      return;
    }
  }

  // Check if item already in cart
  const existingItem = this.cart.find((item) => item.product_id === productId);

  if (existingItem) {
    existingItem.quantity += 1;
  } else {
    this.cart.push({
      product_id: productId,
      product_name: product.name,
      quantity: 1,
      price_per_unit: product.price_per_unit,
      size_info: product.size_ml
        ? `${product.size_ml}${product.unit}`
        : product.unit,
      is_virtual: product.is_virtual || false,
      category: product.category || "",
      is_double: false,
    });
  }

  this.renderCart();
  this.showAlert("pos-alerts", `Added ${product.name} to cart`, "success");

  // Clear success message after 2 seconds
  setTimeout(() => {
    const alertDiv = document.getElementById("pos-alerts");
    if (alertDiv.innerHTML.includes("Added")) {
      alertDiv.innerHTML = "";
    }
  }, 2000);
};

WebPOS.prototype.updateQuantity = function (productId, delta) {
  const item = this.cart.find((item) => item.product_id === productId);
  if (!item) return;

  item.quantity += delta;

  if (item.quantity <= 0) {
    this.cart = this.cart.filter((item) => item.product_id !== productId);
  }

  this.renderCart();
};

WebPOS.prototype.removeFromCart = function (productId) {
  this.cart = this.cart.filter((item) => item.product_id !== productId);
  this.renderCart();
};

WebPOS.prototype.hasLiquor = function (productId) {
  const product = this.products.find((p) => p.id === productId);
  if (!product) return false;

  const liquorCategories = ["cocktails", "spirits", "mixed drinks"];
  const liquorKeywords = [
    "jack",
    "vodka",
    "rum",
    "whiskey",
    "bourbon",
    "gin",
    "tequila",
    "coke",
    "sprite",
    "mixer",
  ];

  return (
    liquorCategories.includes(product.category.toLowerCase()) ||
    liquorKeywords.some((keyword) =>
      product.name.toLowerCase().includes(keyword),
    )
  );
};

WebPOS.prototype.toggleDouble = function (productId) {
  const item = this.cart.find((item) => item.product_id === productId);
  if (!item) return;

  item.is_double = !item.is_double;
  this.renderCart();

  const action = item.is_double ? "Made double" : "Removed double from";
  this.showAlert("pos-alerts", `${action} ${item.product_name}`, "success");

  setTimeout(() => {
    const alertDiv = document.getElementById("pos-alerts");
    if (alertDiv.innerHTML.includes(action)) {
      alertDiv.innerHTML = "";
    }
  }, 2000);
};

WebPOS.prototype.renderCart = function () {
  const cartItems = document.getElementById("cart-items");
  const cartTotal = document.getElementById("cart-total");
  const clearBtn = document.getElementById("clear-cart-btn");
  const checkoutBtn = document.getElementById("checkout-btn");

  if (this.cart.length === 0) {
    cartItems.innerHTML =
      '<div class="empty-cart">Cart is empty<br><small>Click products to add them</small></div>';
    cartTotal.style.display = "none";
    clearBtn.disabled = true;
    checkoutBtn.disabled = true;
    return;
  }

  let totalItems = 0;
  let totalAmount = 0;

  const fragment = document.createDocumentFragment();

  const noDiscountCategories = ["cards", "food"];

  this.cart.forEach((item) => {
    const doubleText = item.is_double ? " (Double)" : "";
    const memberDiscount =
      this.selectedMember &&
      !item.is_virtual &&
      !noDiscountCategories.includes(item.category.toLowerCase())
        ? 1.0
        : 0;
    const doublePrice = item.is_double
      ? item.price_per_unit + 2.0
      : item.price_per_unit;
    const effectivePrice = doublePrice - memberDiscount;
    const actualItemTotal = item.quantity * effectivePrice;

    totalItems += item.quantity;
    totalAmount += actualItemTotal;

    const discountBadge =
      memberDiscount > 0
        ? ` <span style="font-size: 10px; color: #4CAF50;">(Member -$${memberDiscount.toFixed(2)})</span>`
        : "";

    const cartItemDiv = document.createElement("div");
    cartItemDiv.className = "cart-item";
    cartItemDiv.innerHTML = `
                <div class="cart-item-info">
                    <div class="cart-item-name">${this.escapeHtml(item.product_name)}${doubleText}</div>
                    <div class="cart-item-details">
                        ${item.size_info} • $${effectivePrice.toFixed(2)} each${discountBadge}
                    </div>
                    <div style="font-weight: 600; color: #667eea;">
                        $${actualItemTotal.toFixed(2)}
                    </div>
                </div>
                <div class="cart-item-controls">
                    <button class="qty-btn" onclick="pos.updateQuantity(${item.product_id}, -1)">−</button>
                    <div class="qty-display">${item.quantity}</div>
                    <button class="qty-btn" onclick="pos.updateQuantity(${item.product_id}, 1)">+</button>
                    ${
                      this.hasLiquor(item.product_id)
                        ? `
                        <button class="btn ${item.is_double ? "btn-warning" : "btn-secondary"}" 
                                style="margin-left: 5px; padding: 5px 8px; font-size: 11px;" 
                                onclick="pos.toggleDouble(${item.product_id})"
                                title="${item.is_double ? "Remove Double" : "Make Double (+$2)"}">
                            ${item.is_double ? "2X" : "DBL"}
                        </button>
                    `
                        : ""
                    }
                    <button class="btn btn-danger" style="margin-left: 5px; padding: 5px 10px; font-size: 12px;" 
                            onclick="pos.removeFromCart(${item.product_id})">✕</button>
                </div>
            `;
    fragment.appendChild(cartItemDiv);
  });

  cartItems.innerHTML = "";
  cartItems.appendChild(fragment);

  document.getElementById("total-items").textContent = totalItems;
  document.getElementById("total-amount").textContent =
    `$${totalAmount.toFixed(2)}`;
  cartTotal.style.display = "block";
  clearBtn.disabled = false;
  checkoutBtn.disabled = false;
};

WebPOS.prototype.clearCart = function () {
  if (confirm("Are you sure you want to clear the cart?")) {
    this.cart = [];
    this.renderCart();
    document.getElementById("order-note").value = "";
  }
};

WebPOS.prototype.processSale = async function () {
  if (this.cart.length === 0) {
    this.showAlert("pos-alerts", "Cart is empty", "error");
    return;
  }

  const orderNote = document.getElementById("order-note").value.trim();
  const transactionId = `WEB-${Date.now()}`;

  const isMemberSale = this.selectedMember !== null;

  const saleType = isMemberSale ? "Member Tab" : "Guest (Cash)";
  const paymentMethod = isMemberSale ? "tab" : "cash";

  const noDiscountCategories = ["cards", "food"];

  const memberDiscount = (item) =>
    isMemberSale &&
    !item.is_virtual &&
    !noDiscountCategories.includes(item.category.toLowerCase())
      ? 1.0
      : 0;

  const totalAmount = this.cart.reduce((total, item) => {
    const itemPrice =
      (item.is_double ? item.price_per_unit + 2.0 : item.price_per_unit) -
      memberDiscount(item);
    return total + itemPrice * item.quantity;
  }, 0);

  const saleData = {
    items: this.cart.map((item) => ({
      product_id: item.product_id,
      quantity: item.quantity,
      price_per_unit:
        (item.is_double ? item.price_per_unit + 2.0 : item.price_per_unit) -
        memberDiscount(item),
      is_double: item.is_double || false,
    })),
    payment_method: paymentMethod,
    total_amount: totalAmount,
    transaction_id: transactionId,
    note: orderNote || `Web POS ${saleType} Sale`,
  };

  if (isMemberSale) {
    saleData.member_id = this.selectedMember.member_id;
  }

  const endpoint = isMemberSale ? "/sales/member" : "/sales";

  try {
    const checkoutBtn = document.getElementById("checkout-btn");
    checkoutBtn.disabled = true;
    checkoutBtn.textContent = "Processing...";

    const result = await this.apiRequest(endpoint, "POST", saleData);

    let successMessage = `✅ Sale processed successfully! Transaction ID: ${result.transaction_id} | Total: $${result.total_revenue}`;

    if (isMemberSale && result.member_name) {
      successMessage += ` | Member: ${result.member_name}`;
      if (result.new_balance !== undefined) {
        const balanceText =
          result.new_balance > 0
            ? `Owes $${result.new_balance.toFixed(2)}`
            : result.new_balance < 0
              ? `Credit $${Math.abs(result.new_balance).toFixed(2)}`
              : "Even";
        successMessage += ` | New Balance: ${balanceText}`;
      }
    }

    this.showAlert("pos-alerts", successMessage, "success");

    // Capture sold items before clearing cart for stock cache update
    const soldItems = [...this.cart];

    // Clear cart and reset form
    this.cart = [];
    this.renderCart();
    document.getElementById("order-note").value = "";

    // Update member balance if applicable
    if (
      isMemberSale &&
      this.selectedMember &&
      result.new_balance !== undefined
    ) {
      this.selectedMember.current_balance = result.new_balance;

      document.getElementById("balance-amount").textContent =
        `$${Math.abs(result.new_balance).toFixed(2)}`;

      const statusSpan = document.getElementById("balance-status");

      if (result.new_balance > 0) {
        statusSpan.textContent = `(Owes $${result.new_balance.toFixed(2)})`;
        statusSpan.className = "balance-status balance-owed";
      } else if (result.new_balance < 0) {
        statusSpan.textContent = `(Credit $${Math.abs(result.new_balance).toFixed(2)})`;
        statusSpan.className = "balance-status balance-credit";
      } else {
        statusSpan.textContent = `(Even)`;
        statusSpan.className = "balance-status balance-even";
      }
    }
    // Always reset customer dropdown to Guest after sale
    document.getElementById("member-select").value = "";
    this.selectMember("");

    // Update stock cache for sold items
    soldItems.forEach((item) => {
      const cachedStock = this.stockCache.get(item.product_id);
      if (cachedStock) {
        cachedStock.on_hand = Math.max(0, cachedStock.on_hand - item.quantity);
        this.stockCache.set(item.product_id, cachedStock);
      }
    });

    this.renderProducts();

    // Refresh recent transactions after successful sale
    this.loadTransactionHistory();

    // Refresh stock levels after successful sale
    setTimeout(async () => {
      console.log("🔄 Refreshing stock levels after sale...");
      this.stockCache.clear();
      await this.loadBulkStock();
      this.renderProducts();
      console.log("✅ Stock levels refreshed successfully");
    }, 1500);
  } catch (error) {
    console.error("Sale processing failed:", error);
    this.showAlert("pos-alerts", `Sale failed: ${error.message}`, "error");
  } finally {
    const checkoutBtn = document.getElementById("checkout-btn");
    checkoutBtn.disabled = false;
    checkoutBtn.textContent = "💳 Process Sale";
  }
};

WebPOS.prototype.showAlert = function (containerId, message, type) {
  const container = document.getElementById(containerId);
  const alertClass =
    type === "error"
      ? "alert-error"
      : type === "success"
        ? "alert-success"
        : "alert-info";

  container.innerHTML = `<div class="alert ${alertClass}">${message}</div>`;

  if (type === "success") {
    setTimeout(() => {
      container.innerHTML = "";
    }, 5000);
  }
};
