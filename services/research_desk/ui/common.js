"use strict";

window.DeskUI = (() => {
  async function api(path, options = {}) {
    const response = await fetch(path, {
      credentials: "same-origin",
      cache: "no-store",
      ...options,
      headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = typeof data.detail === "string" ? data.detail : "Request failed (HTTP " + response.status + ").";
      const error = new Error(detail);
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function node(tag, value, cssClass) {
    const element = document.createElement(tag);
    if (value != null) element.textContent = value;
    if (cssClass) element.className = cssClass;
    return element;
  }

  function percent(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) return "Unavailable";
    return new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 3 }).format(value);
  }

  function route(value) {
    if (!value) return "Prediction unavailable";
    const names = { STAFF: "Staff review", COMMISSION: "Commission hearing" };
    return names[String(value).toUpperCase()] || String(value);
  }

  return { api, node, percent, route };
})();
