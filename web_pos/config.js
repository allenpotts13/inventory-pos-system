// Configuration for Web POS
// Browser-visible configuration only. Do not store secrets here.

(function () {
  "use strict";

  window.CONFIG = {
    // Public/browser configuration
    API_URL: null,

    // API key should be entered at login.
    // Do not hard-code secrets in browser-side JavaScript.
    API_KEY: null,

    FEATURES: {
      AUTO_REFRESH_STOCK: true,
      SESSION_TIMEOUT: true,
      THEME_PERSISTENCE: true,
      LAZY_LOADING: true,
    },

    PERFORMANCE: {
      SEARCH_DEBOUNCE_MS: 300,
      SESSION_TIMEOUT_MS: 60 * 60 * 1000,
      STOCK_REFRESH_DELAY_MS: 1500,
      ALERT_AUTO_CLEAR_MS: 5000,
    },

    UI: {
      DEFAULT_THEME: "light",
      ITEMS_PER_PAGE: 50,
      MAX_CART_ITEMS: 100,
    },
  };

  function initializeConfig() {
    const apiUrlMeta = document.querySelector('meta[name="api-url"]');

    if (apiUrlMeta) {
      window.CONFIG.API_URL = apiUrlMeta.getAttribute("content");

      const apiUrlInput = document.getElementById("api-url");

      if (apiUrlInput && !apiUrlInput.value) {
        apiUrlInput.value = window.CONFIG.API_URL;
      }
    }

    console.log("Web POS configuration initialized:", {
      hasApiUrl: !!window.CONFIG.API_URL,
      features: window.CONFIG.FEATURES,
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeConfig);
  } else {
    initializeConfig();
  }
})();
