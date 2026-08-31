WebPOS.prototype.loadSalesData = async function () {
  try {
    const today = new Date();
    const localToday = new Date(
      today.getTime() - today.getTimezoneOffset() * 60000,
    )
      .toISOString()
      .split("T")[0];
    document.getElementById("sales-date-picker").value = localToday;

    await Promise.all([
      this.loadDailySales(localToday),
      this.loadMonthlySales(),
      this.loadTransactionHistory(),
    ]);
  } catch (error) {
    console.error("Error loading sales data:", error);
    this.showAlert("sales-alerts", "Failed to load sales data", "error");
  }
};

WebPOS.prototype.loadDailySales = async function (date = null) {
  try {
    // Always use local date for sales queries
    let targetDate = date;
    if (!targetDate) {
      const today = new Date();
      targetDate = new Date(today.getTime() - today.getTimezoneOffset() * 60000)
        .toISOString()
        .split("T")[0];
    }
    const data = await this.apiRequest(`/sales/daily?date=${targetDate}`);
    this.displayDailySalesData(data);
  } catch (error) {
    console.error("Error loading daily sales:", error);
    this.showAlert("sales-alerts", "Failed to load daily sales data", "error");
  }
};

WebPOS.prototype.loadMonthlySales = async function (year = null, month = null) {
  try {
    const today = new Date();
    const targetYear = year || today.getFullYear();
    const targetMonth = month || today.getMonth() + 1;

    const data = await this.apiRequest(
      `/sales/monthly?year=${targetYear}&month=${targetMonth}`,
    );
    this.displayMonthlySalesData(data);
  } catch (error) {
    console.error("Error loading monthly sales:", error);
    this.showAlert(
      "sales-alerts",
      "Failed to load monthly sales data",
      "error",
    );
  }
};

WebPOS.prototype.displayDailySalesData = function (data) {
  document.getElementById("today-revenue").textContent =
    `$${data.summary.total_revenue.toFixed(2)}`;
  document.getElementById("today-transactions").textContent =
    `${data.summary.transaction_count} transactions`;
  document.getElementById("avg-transaction").textContent =
    `$${data.summary.average_transaction.toFixed(2)}`;

  // Calculate guest/member sales totals for today
  let guestTotal = 0,
    guestCount = 0,
    memberTotal = 0,
    memberCount = 0;
  if (data.payment_methods && Array.isArray(data.payment_methods)) {
    data.payment_methods.forEach((pm) => {
      if (pm.method === "cash") {
        guestTotal += pm.total_revenue;
        guestCount += pm.transaction_count;
      } else if (pm.method === "tab") {
        memberTotal += pm.total_revenue;
        memberCount += pm.transaction_count;
      }
    });
  }
  if (this.salesView === "daily") {
    document.getElementById("guest-sales-total").textContent =
      `$${guestTotal.toFixed(2)}`;
    document.getElementById("guest-sales-count").textContent =
      `${guestCount} transactions`;
    document.getElementById("member-sales-total").textContent =
      `$${memberTotal.toFixed(2)}`;
    document.getElementById("member-sales-count").textContent =
      `${memberCount} transactions`;
  }
  // Display payment methods
  const paymentMethodsContainer = document.getElementById(
    "daily-payment-methods",
  );
  if (data.payment_methods.length === 0) {
    paymentMethodsContainer.innerHTML =
      '<div class="loading">No payment data for this date</div>';
  } else {
    const fragment = document.createDocumentFragment();
    data.payment_methods.forEach((pm) => {
      const paymentDiv = document.createElement("div");
      paymentDiv.className = "payment-method-item";
      paymentDiv.innerHTML = `
                    <div class="payment-method-name">${pm.method}</div>
                    <div class="payment-method-stats">
                        <div class="payment-method-revenue">$${pm.total_revenue.toFixed(2)}</div>
                        <div>${pm.transaction_count} transactions</div>
                    </div>
                `;
      fragment.appendChild(paymentDiv);
    });
    paymentMethodsContainer.innerHTML = "";
    paymentMethodsContainer.appendChild(fragment);
  }

  // Display top products
  const topProductsContainer = document.getElementById("daily-top-products");
  if (data.top_products.length === 0) {
    topProductsContainer.innerHTML =
      '<div class="loading">No product sales for this date</div>';
  } else {
    const fragment = document.createDocumentFragment();
    data.top_products.forEach((product) => {
      const productDiv = document.createElement("div");
      productDiv.className = "top-product-item";
      productDiv.innerHTML = `
                    <div class="top-product-info">
                        <div class="top-product-name">${this.escapeHtml(product.product_name)}</div>
                        <div class="top-product-category">${product.category}</div>
                    </div>
                    <div class="top-product-stats">
                        <div class="top-product-revenue">$${product.revenue.toFixed(2)}</div>
                        <div class="top-product-quantity">${product.quantity_sold} sold</div>
                    </div>
                `;
      fragment.appendChild(productDiv);
    });
    topProductsContainer.innerHTML = "";
    topProductsContainer.appendChild(fragment);
  }
};

WebPOS.prototype.displayMonthlySalesData = function (data) {
  document.getElementById("month-revenue").textContent =
    `$${data.summary.total_revenue.toFixed(2)}`;
  document.getElementById("month-transactions").textContent =
    `${data.summary.transaction_count} transactions`;
  document.getElementById("active-days").textContent =
    `${data.summary.active_days} active days`;

  // Calculate guest/member sales totals for this month
  let guestTotal = 0,
    guestCount = 0,
    memberTotal = 0,
    memberCount = 0;
  if (data.payment_methods && Array.isArray(data.payment_methods)) {
    data.payment_methods.forEach((pm) => {
      if (pm.method === "cash") {
        guestTotal += pm.total_revenue;
        guestCount += pm.transaction_count;
      } else if (pm.method === "tab") {
        memberTotal += pm.total_revenue;
        memberCount += pm.transaction_count;
      }
    });
  }
  if (this.salesView === "monthly") {
    document.getElementById("guest-sales-total").textContent =
      `$${guestTotal.toFixed(2)}`;
    document.getElementById("guest-sales-count").textContent =
      `${guestCount} transactions`;
    document.getElementById("member-sales-total").textContent =
      `$${memberTotal.toFixed(2)}`;
    document.getElementById("member-sales-count").textContent =
      `${memberCount} transactions`;
  }
  // Find and display best day
  if (data.daily_breakdown.length > 0) {
    const bestDay = data.daily_breakdown.reduce((max, day) =>
      day.revenue > max.revenue ? day : max,
    );
    document.getElementById("best-day-revenue").textContent =
      `$${bestDay.revenue.toFixed(2)}`;
    document.getElementById("best-day-date").textContent = new Date(
      bestDay.date + "T00:00:00",
    ).toLocaleDateString();
  } else {
    document.getElementById("best-day-revenue").textContent = "$0.00";
    document.getElementById("best-day-date").textContent = "No data";
  }

  // Display monthly payment methods
  const monthlyPaymentMethodsContainer = document.getElementById(
    "monthly-payment-methods",
  );
  if (data.payment_methods.length === 0) {
    monthlyPaymentMethodsContainer.innerHTML =
      '<div class="loading">No payment data for this month</div>';
  } else {
    const fragment = document.createDocumentFragment();
    data.payment_methods.forEach((pm) => {
      const paymentDiv = document.createElement("div");
      paymentDiv.className = "payment-method-item";
      paymentDiv.innerHTML = `
                    <div class="payment-method-name">${pm.method}</div>
                    <div class="payment-method-stats">
                        <div class="payment-method-revenue">$${pm.total_revenue.toFixed(2)}</div>
                        <div>${pm.transaction_count} transactions</div>
                    </div>
                `;
      fragment.appendChild(paymentDiv);
    });
    monthlyPaymentMethodsContainer.innerHTML = "";
    monthlyPaymentMethodsContainer.appendChild(fragment);
  }

  // Display monthly top products
  const monthlyTopProductsContainer = document.getElementById(
    "monthly-top-products",
  );
  if (data.top_products.length === 0) {
    monthlyTopProductsContainer.innerHTML =
      '<div class="loading">No product sales for this month</div>';
  } else {
    const fragment = document.createDocumentFragment();
    data.top_products.forEach((product) => {
      const productDiv = document.createElement("div");
      productDiv.className = "top-product-item";
      productDiv.innerHTML = `
                    <div class="top-product-info">
                        <div class="top-product-name">${this.escapeHtml(product.product_name)}</div>
                        <div class="top-product-category">${product.category}</div>
                    </div>
                    <div class="top-product-stats">
                        <div class="top-product-revenue">$${product.revenue.toFixed(2)}</div>
                        <div class="top-product-quantity">${product.quantity_sold} sold</div>
                    </div>
                `;
      fragment.appendChild(productDiv);
    });
    monthlyTopProductsContainer.innerHTML = "";
    monthlyTopProductsContainer.appendChild(fragment);
  }

  this.displaySimpleChart(data.daily_breakdown);
};

WebPOS.prototype.loadTransactionHistory = async function () {
  try {
    const params = new URLSearchParams();

    const startDateElement = document.getElementById("transaction-start-date");

    const endDateElement = document.getElementById("transaction-end-date");

    const paymentMethodElement = document.getElementById(
      "transaction-payment-filter",
    );

    const memberIdElement = document.getElementById(
      "transaction-member-filter",
    );

    const startDate = startDateElement?.value || "";
    const endDate = endDateElement?.value || "";
    const paymentMethod = paymentMethodElement?.value || "";
    const memberId = memberIdElement?.value || "";

    if (startDate) {
      params.append("start_date", startDate);
    }

    if (endDate) {
      params.append("end_date", endDate);
    }

    if (memberId) {
      params.append("member_id", memberId);
    }

    if (paymentMethod) {
      params.append("payment_method", paymentMethod);
    }

    params.append("limit", "100");

    const activity = await this.apiRequest(`/activity?${params.toString()}`);

    this.renderTransactionHistory(activity);
  } catch (error) {
    console.error("Failed to load activity history:", error);

    const tbody = document.getElementById("transaction-history-body");

    if (tbody) {
      tbody.innerHTML = `
                <tr>
                    <td colspan="7">
                        Failed to load activity history
                    </td>
                </tr>
            `;
    }
  }
};

WebPOS.prototype.renderTransactionHistory = function (activity) {
  const tbody = document.getElementById("transaction-history-body");

  if (!activity || activity.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="7">
          No activity found
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = activity
    .map((entry) => {
      const date = new Date(entry.timestamp);

      const paymentLabel =
        entry.payment_method === "tab"
          ? "Tab"
          : entry.payment_method === "cash"
            ? "Cash"
            : entry.payment_method || "";

      const typeClass =
        entry.activity_type === "Tab Payment"
          ? "activity-payment"
          : entry.activity_type === "Member Sale"
            ? "activity-member-sale"
            : "activity-guest-sale";

      const amountClass =
        entry.amount < 0 ? "activity-negative" : "activity-positive";

      const amountText =
        entry.amount < 0
          ? `-$${Math.abs(entry.amount).toFixed(2)}`
          : `$${entry.amount.toFixed(2)}`;

      const actionButton =
        entry.source === "sale"
          ? `
              <button
                class="btn btn-secondary"
                onclick="pos.viewTransactionDetails(${entry.source_id})"
              >
                View
              </button>
            `
          : "";

      return `
        <tr>
          <td>${date.toLocaleString()}</td>

          <td>
            ${
              entry.source === "sale"
                ? `#${entry.source_id}`
                : `P-${entry.source_id}`
            }
          </td>

          <td>
            ${this.escapeHtml(entry.customer_name)}
          </td>

          <td>
            <span class="activity-badge ${typeClass}">
              ${this.escapeHtml(entry.activity_type)}
            </span>
          </td>

          <td>
            ${this.escapeHtml(paymentLabel)}
          </td>

          <td class="${amountClass}">
            ${amountText}
          </td>

          <td class="transaction-action-cell">
            ${actionButton}
          </td>
        </tr>
      `;
    })
    .join("");
};

WebPOS.prototype.viewTransactionDetails = async function (transactionId) {
  try {
    const transaction = await this.apiRequest(
      `/sales/transactions/${transactionId}`,
    );

    const date = new Date(transaction.timestamp);

    document.getElementById("transaction-modal-title").textContent =
      `Transaction #${transaction.id}`;

    document.getElementById("transaction-summary").innerHTML = `
            <div class="transaction-summary-grid">

                <div>
                    <strong>Date</strong><br>
                    ${date.toLocaleString()}
                </div>

                <div>
                    <strong>Customer</strong><br>
                    ${this.escapeHtml(transaction.customer_name)}
                </div>

                <div>
                    <strong>Type</strong><br>
                    ${this.escapeHtml(transaction.sale_type)}
                </div>

                <div>
                    <strong>Payment</strong><br>
                    ${this.escapeHtml(transaction.payment_method)}
                </div>

                <div>
                    <strong>Total</strong><br>
                    $${transaction.total.toFixed(2)}
                </div>

            </div>
        `;

    const tbody = document.getElementById("transaction-items-body");

    tbody.innerHTML = transaction.items
      .map(
        (item) => `
            <tr>
                <td>
                    ${this.escapeHtml(item.product_name)}
                    ${item.is_double ? " (Double)" : ""}
                </td>

                <td>
                    ${this.escapeHtml(item.category || "")}
                </td>

                <td>${item.quantity}</td>

                <td>
                    $${item.unit_price.toFixed(2)}
                </td>

                <td>
                    $${item.line_total.toFixed(2)}
                </td>
            </tr>
        `,
      )
      .join("");

    document.getElementById("transaction-modal").style.display = "flex";
  } catch (error) {
    console.error("Failed to load transaction details:", error);

    this.showAlert(
      "sales-alerts",
      "Failed to load transaction details",
      "error",
    );
  }
};

WebPOS.prototype.hideTransactionModal = function () {
  document.getElementById("transaction-modal").style.display = "none";
};

WebPOS.prototype.displaySimpleChart = function (dailyData) {
  const chartContainer = document.getElementById("monthly-chart");

  if (dailyData.length === 0) {
    chartContainer.innerHTML =
      '<div style="color: #666; text-align: center;">No sales data available for chart</div>';
    return;
  }

  const maxRevenue = Math.max(...dailyData.map((d) => d.revenue));
  const chartHTML = dailyData
    .map((day) => {
      const percentage = maxRevenue > 0 ? (day.revenue / maxRevenue) * 100 : 0;
      const date = new Date(day.date + "T00:00:00");
      const dayName = date.toLocaleDateString("en-US", {
        weekday: "short",
        day: "numeric",
      });

      return `
                <div style="display: flex; align-items: end; flex-direction: column; margin: 2px; min-width: 30px;">
                    <div style="font-size: 0.7em; color: #666; margin-bottom: 2px;">$${day.revenue.toFixed(0)}</div>
                    <div style="
                        background: linear-gradient(135deg, #4CAF50, #45a049);
                        height: ${Math.max(percentage, 5)}%;
                        width: 100%;
                        border-radius: 2px 2px 0 0;
                        min-height: 20px;
                        transition: all 0.3s ease;
                    " title="$${day.revenue.toFixed(2)} on ${day.date}"></div>
                    <div style="font-size: 0.6em; color: #666; margin-top: 2px; text-align: center;">${dayName}</div>
                </div>
            `;
    })
    .join("");

  chartContainer.innerHTML = `
            <div style="display: flex; justify-content: space-around; align-items: end; height: 250px; padding: 10px; border: 1px solid #e0e0e0; border-radius: 8px; background: #f9f9f9;">
                ${chartHTML}
            </div>
        `;
};

WebPOS.prototype.switchSalesView = function (view) {
  this.salesView = view;

  document
    .getElementById("daily-view-btn")
    .classList.toggle("active", view === "daily");

  document
    .getElementById("monthly-view-btn")
    .classList.toggle("active", view === "monthly");

  document.getElementById("daily-sales-view").style.display =
    view === "daily" ? "block" : "none";

  document.getElementById("monthly-sales-view").style.display =
    view === "monthly" ? "block" : "none";

  if (view === "daily") {
    const selectedDate = document.getElementById("sales-date-picker").value;

    this.loadDailySales(selectedDate);
  } else {
    this.loadMonthlySales();
  }
};
