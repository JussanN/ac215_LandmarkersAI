// Use strict mode so accidental global assignments become errors.
"use strict";

// Expose the request, formatting, and DOM helpers shared by the main page and chat.
window.DeskUI = (() => {
  // Read one same-origin JSON response and retain its HTTP status on errors.
  async function api(path, options = {}) {
    // Dispatch the request using the supplied root-relative API path.
    const response = await fetch(path, {
      // Include the browser cookie that owns this analysis.
      credentials: "same-origin",
      // Always request the current value from the Desk.
      cache: "no-store",
      // Accept caller settings such as POST, an abort signal, and a request body.
      ...options,
      // Add a JSON content type when sending a body and honor explicit caller headers.
      headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
    // Dispatch the request with the assembled options.
    });
    // Treat a missing or non-JSON response body as an empty object.
    const data = await response.json().catch(() => ({}));
    // Translate unsuccessful HTTP responses into errors callers can display.
    if (!response.ok) {
      // The Desk returns plain-text errors and structured errors with a field and message.
      const detail = data?.detail;
      const message = typeof detail === "string" ? detail : detail?.message;
      const error = new Error(typeof message === "string" ? message : "Request failed (HTTP " + response.status + ").");
      error.field = detail?.field;
      // Attach the numeric status so chat can distinguish expired results from retryable errors.
      error.status = response.status;
      // Stop normal response handling and transfer control to the caller's error path.
      throw error;
    // Finish handling a non-successful HTTP response.
    }
    // Give successful callers the decoded response.
    return data;
  // Finish returning the decoded API payload.
  }

  // Confirm the Desk received its session cookie before enabling the proposal form.
  async function sessionConfig() {
    // Handshake with the configuration endpoint using the same browser that will submit the form.
    async function check() {
      // Limit each session probe to fifteen seconds.
      const read = () => api("/api/config", {signal: AbortSignal.timeout(15000)});
      // First read the configuration so the Desk can issue a cookie if needed.
      const first = await read();
      // Reuse the first result when the server already recognized this browser.
      if (first.session_ready) return first;
      // Repeat the read to see whether a newly issued cookie made the return trip.
      const confirmed = await read();
      // Return the settings as soon as the cookie is recognized.
      if (confirmed.session_ready) return confirmed;
      // Keep the form disabled and give a recovery instruction if the cookie never arrives.
      throw new Error("The browser could not keep the Research Desk session. Allow cookies for this site and reload.");
    // Finish confirming that the browser can reuse its session cookie.
    }
    // Two newly opened forms on the same origin should establish one session.
    // Serialize simultaneous tab handshakes when Web Locks are available.
    return navigator.locks ? navigator.locks.request("research-desk-session", check) : check();
  // Finish obtaining the Desk configuration under the available session coordination.
  }

  // Build a DOM element, assigning supplied content as text so it is displayed literally.
  function node(tag, value, cssClass) {
    // Create the requested HTML tag in the current document.
    const element = document.createElement(tag);
    // Populate the text only when a value was supplied, preserving zero and empty strings.
    if (value != null) element.textContent = value;
    // Apply an optional class for the site's shared styling.
    if (cssClass) element.className = cssClass;
    // Return the unattached element for the caller to compose into a card or section.
    return element;
  // Finish building the text-safe DOM element.
  }

  // Format a model fraction as a percentage for both prediction and chat views.
  function percent(value) {
    // Show an unavailable state when the value is missing or non-finite.
    if (typeof value !== "number" || !Number.isFinite(value)) return "Unavailable";
    // Convert the fraction to a US-formatted percentage with at most three decimal places.
    return new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 3 }).format(value);
  // Finish formatting a model score or threshold for display.
  }

  // Map known classifier labels to their user-facing review pathways.
  function route(value) {
    // Show the missing-prediction state when the classifier returned no label.
    if (!value) return "Prediction unavailable";
    // Keep a common translation for staff and commission labels across both windows.
    const names = { STAFF: "Staff review", COMMISSION: "Commission hearing" };
    // Match case-insensitively and preserve unfamiliar labels for inspection.
    return names[String(value).toUpperCase()] || String(value);
  // Finish mapping the backend pathway value to the display label.
  }

  // Publish the five helpers that the other browser scripts call.
  return { api, sessionConfig, node, percent, route };
// Expose the initialized helper collection as DeskUI.
})();
