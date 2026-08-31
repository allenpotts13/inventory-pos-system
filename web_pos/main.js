// Web POS - Main JavaScript
class WebPOS {
  constructor() {
    this.apiUrl = "";
    this.apiKey = "";
    this.products = [];
    this.members = [];
    this.cart = [];
    this.filteredProducts = [];
    this.currentCategory = "all";
    this.searchTerm = "";
    this.selectedMember = null;
    this.currentTab = "pos";
    this.salesView = "daily";
    this.editingMember = null;
    this.filteredMembers = [];
    this.stockCache = new Map();
    this.sessionTimeout = null;

    this.initializeTheme();
    this.initializeEventListeners();
    this.setupSessionTimeout();
  }

  // API abstraction for cleaner code and better error handling
  async apiRequest(endpoint, method = "GET", body = null) {
    const options = {
      method,
      headers: {
        Authorization: `Bearer ${this.apiKey}`,
        "Content-Type": "application/json",
      },
    };

    if (body && method !== "GET") {
      options.body = JSON.stringify(body);
    }

    const response = await fetch(`${this.apiUrl}${endpoint}`, options);

    if (!response.ok) {
      let errorMessage = `${method} ${endpoint} failed: ${response.status}`;
      try {
        const errorData = await response.json();
        if (errorData.detail) {
          errorMessage = Array.isArray(errorData.detail)
            ? errorData.detail
                .map((err) => `${err.loc?.join(".") || "Field"}: ${err.msg}`)
                .join(", ")
            : errorData.detail;
        }
      } catch (parseError) {
        // Use default error message if parsing fails
      }
      throw new Error(errorMessage);
    }

    return await response.json();
  }

  // Session timeout for security
  setupSessionTimeout() {
    this.resetSessionTimeout();
  }

  resetSessionTimeout() {
    if (this.sessionTimeout) {
      clearTimeout(this.sessionTimeout);
    }

    // Auto-logout after 1 hour of inactivity
    this.sessionTimeout = setTimeout(
      () => {
        this.showAlert(
          "pos-alerts",
          "Session expired due to inactivity. Please log in again.",
          "error",
        );
        this.logout();
      },
      window.CONFIG?.PERFORMANCE?.SESSION_TIMEOUT_MS ?? 60 * 60 * 1000,
    );
  }

  initializeTheme() {
    const savedTheme = localStorage.getItem("pos-theme") || "light";
    this.setTheme(savedTheme);
  }

  setTheme(theme) {
    const body = document.body;
    const themeIcon = document.getElementById("theme-icon");
    const themeText = document.querySelector(".theme-toggle-text");

    if (theme === "dark") {
      body.setAttribute("data-theme", "dark");
      themeIcon.textContent = "☀️";
      themeText.textContent = "Light Mode";
    } else {
      body.removeAttribute("data-theme");
      themeIcon.textContent = "🌙";
      themeText.textContent = "Dark Mode";
    }

    localStorage.setItem("pos-theme", theme);
  }

  toggleTheme() {
    const currentTheme = document.body.getAttribute("data-theme");
    const newTheme = currentTheme === "dark" ? "light" : "dark";
    this.setTheme(newTheme);
  }

  initializeEventListeners() {
    // Reset session timeout on user activity
    ["click", "keypress", "scroll", "mousemove"].forEach((eventType) => {
      document.addEventListener(
        eventType,
        () => {
          if (this.apiKey) {
            // Only reset if logged in
            this.resetSessionTimeout();
          }
        },
        { passive: true },
      );
    });

    // Theme toggle
    document.getElementById("theme-toggle").addEventListener("click", () => {
      this.toggleTheme();
    });

    // Login form
    document.getElementById("login-form").addEventListener("submit", (e) => {
      e.preventDefault();
      this.login();
    });

    // Logout
    document.getElementById("logout-btn").addEventListener("click", () => {
      this.logout();
    });

    // Search with debouncing for performance
    let searchTimeout;
    document.getElementById("product-search").addEventListener("input", (e) => {
      clearTimeout(searchTimeout);
      searchTimeout = setTimeout(() => {
        this.searchTerm = e.target.value.toLowerCase();
        this.filterProducts();
      }, 300);
    });

    // Category filters
    document
      .getElementById("category-filters")
      .addEventListener("click", (e) => {
        if (e.target.classList.contains("category-btn")) {
          document
            .querySelectorAll(".category-btn")
            .forEach((btn) => btn.classList.remove("active"));
          e.target.classList.add("active");
          this.currentCategory = e.target.dataset.category;
          this.filterProducts();
        }
      });

    // Member selection
    document.getElementById("member-select").addEventListener("change", (e) => {
      this.selectMember(e.target.value);
    });

    // Cart actions
    document.getElementById("clear-cart-btn").addEventListener("click", () => {
      this.clearCart();
    });

    document.getElementById("checkout-btn").addEventListener("click", () => {
      this.processSale();
    });

    // Main tab navigation
    // Only attach navigation behavior to buttons that actually have a data-tab.
    document.querySelectorAll(".tab-btn[data-tab]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        this.switchTab(e.currentTarget.dataset.tab);
      });
    });

    // Sales tab controls
    document
      .getElementById("refresh-sales-btn")
      .addEventListener("click", () => {
        this.loadSalesData();
      });

    document
      .getElementById("sales-date-picker")
      .addEventListener("change", (e) => {
        this.loadDailySales(e.target.value);
      });

    document.getElementById("daily-view-btn").addEventListener("click", () => {
      this.switchSalesView("daily");
    });

    document
      .getElementById("monthly-view-btn")
      .addEventListener("click", () => {
        this.switchSalesView("monthly");
      });

    const refreshTransactionsBtn = document.getElementById(
      "refresh-transactions-btn",
    );

    if (refreshTransactionsBtn) {
      refreshTransactionsBtn.addEventListener("click", () => {
        this.loadTransactionHistory();
      });
    }

    const transactionStartDate = document.getElementById(
      "transaction-start-date",
    );

    if (transactionStartDate) {
      transactionStartDate.addEventListener("change", () => {
        this.loadTransactionHistory();
      });
    }

    const transactionEndDate = document.getElementById("transaction-end-date");

    if (transactionEndDate) {
      transactionEndDate.addEventListener("change", () => {
        this.loadTransactionHistory();
      });
    }

    const transactionPaymentFilter = document.getElementById(
      "transaction-payment-filter",
    );

    if (transactionPaymentFilter) {
      transactionPaymentFilter.addEventListener("change", () => {
        this.loadTransactionHistory();
      });
    }

    const transactionMemberFilter = document.getElementById(
      "transaction-member-filter",
    );

    if (transactionMemberFilter) {
      transactionMemberFilter.addEventListener("change", () => {
        this.loadTransactionHistory();
      });
    }

    const clearTransactionFilters = document.getElementById(
      "clear-transaction-filters",
    );

    if (clearTransactionFilters) {
      clearTransactionFilters.addEventListener("click", () => {
        document.getElementById("transaction-start-date").value = "";
        document.getElementById("transaction-end-date").value = "";
        document.getElementById("transaction-payment-filter").value = "";
        document.getElementById("transaction-member-filter").value = "";
        this.loadTransactionHistory();
      });
    }

    const closeTransactionModal = document.getElementById(
      "close-transaction-modal",
    );

    if (closeTransactionModal) {
      closeTransactionModal.addEventListener("click", () => {
        this.hideTransactionModal();
      });
    }

    // Member management - lazy load modal handlers
    this.initializeMemberManagement();
  }

  async login() {
    const apiUrl = document.getElementById("api-url").value.trim();
    const apiKeyInput = document.getElementById("api-key").value.trim();

    if (!apiUrl || !apiKeyInput) {
      this.showAlert(
        "login-alert",
        "Please enter both API URL and API Key",
        "error",
      );
      return;
    }

    this.apiUrl = apiUrl.replace(/\/$/, "");
    this.apiKey = apiKeyInput;

    try {
      // Test connection using new API abstraction
      await this.apiRequest("/health");

      // Login successful
      document.getElementById("login-screen").style.display = "none";
      document.getElementById("pos-interface").style.display = "block";

      // Setup session timeout
      this.setupSessionTimeout();

      await this.loadProducts();
      await this.loadMembers();
    } catch (error) {
      console.error("Login failed:", error);
      this.showAlert(
        "login-alert",
        `Connection failed: ${error.message}`,
        "error",
      );
    }
  }

  logout() {
    // Clear session timeout
    if (this.sessionTimeout) {
      clearTimeout(this.sessionTimeout);
      this.sessionTimeout = null;
    }

    this.apiUrl = "";
    this.apiKey = "";
    this.products = [];
    this.cart = [];
    this.stockCache.clear();

    document.getElementById("login-screen").style.display = "block";
    document.getElementById("pos-interface").style.display = "none";
    document.getElementById("login-alert").innerHTML = "";
  }

  // Utility function for XSS protection
  escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  showAlert(containerId, message, type) {
    const container = document.getElementById(containerId);

    if (!container) {
      return;
    }

    const alertClass =
      type === "error"
        ? "alert-error"
        : type === "success"
          ? "alert-success"
          : "alert-info";

    container.innerHTML = `
    <div class="alert ${alertClass}">
      ${this.escapeHtml(message)}
    </div>
  `;

    const clearDelay = type === "error" ? 8000 : 5000;

    setTimeout(() => {
      container.innerHTML = "";
    }, clearDelay);
  }

  // Tab Management
  switchTab(tabName) {
    this.currentTab = tabName;

    document
      .querySelectorAll("#pos-alerts, #member-alerts, #sales-alerts")
      .forEach((container) => {
        container.innerHTML = "";
      });

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });

    document.querySelectorAll(".tab-content").forEach((content) => {
      content.classList.toggle("active", content.id === `${tabName}-tab`);
    });

    const cartSection = document.querySelector(".cart-section");
    if (tabName === "members" || tabName === "sales") {
      cartSection.style.display = "none";
    } else {
      cartSection.style.display = "block";
    }

    // Lazy load data for the active tab
    if (tabName === "members") {
      this.loadMembersForManagement();
    } else if (tabName === "sales") {
      this.loadSalesData();
    }
  }
}
