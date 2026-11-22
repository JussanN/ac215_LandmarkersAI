"use strict";

(() => {
  const { api, node, percent, route } = DeskUI;
  const el = id => document.getElementById(id);
  const origin = location.origin;
  let config = null;
  let active = null;
  let history = [];
  let previousTurnId = null;
  let revision = 0;
  let pending = null;
  let popup = null;

  function chatPeer() {
    if (popup && !popup.closed) return popup;
    return el("chat-drawer").hidden ? null : el("chat-frame").contentWindow;
  }

  function publishContext() {
    const peer = chatPeer();
    if (peer) peer.postMessage({
      type: "desk:context", analysisId: active?.analysis_id || null, revision, history, previousTurnId,
    }, origin);
  }

  window.addEventListener("message", event => {
    if (event.origin !== origin || !event.source || event.source !== chatPeer()) return;
    const message = event.data;
    if (message?.type === "desk:ready") publishContext();
    if (message?.type === "desk:history" && active && message.analysisId === active.analysis_id &&
      message.revision === revision && Array.isArray(message.history)) {
      history = message.history.slice(-12);
      previousTurnId = typeof message.previousTurnId === "string" ? message.previousTurnId : null;
    }
  });

  function invalidate(message) {
    revision++;
    pending?.abort();
    pending = null;
    active = null;
    history = [];
    previousTurnId = null;
    delete document.documentElement.dataset.analysisId;
    el("analysis-state").textContent = message;
    el("result-body").hidden = true;
    el("details").hidden = true;
    el("precedents").hidden = true;
    el("precedents-content").replaceChildren();
    el("chat-open").disabled = true;
    el("chat-dock").disabled = true;
    el("analyze").disabled = !config;
    publishContext();
  }

  function appendRichLine(container, line) {
    const heading = /^#{1,6}\s+/.test(line);
    const paragraph = node(heading ? "h3" : "p");
    const content = line.replace(/^#{1,6}\s+/, "").replace(/^\s*[-*]\s+/, "• ");
    content.split(/(\*\*.+?\*\*)/g).forEach(part => {
      if (part.startsWith("**") && part.endsWith("**")) paragraph.append(node("strong", part.slice(2, -2)));
      else paragraph.append(document.createTextNode(part));
    });
    container.append(paragraph);
  }

  function render(snapshot) {
    active = snapshot;
    document.documentElement.dataset.analysisId = snapshot.analysis_id;
    el("analysis-state").textContent = "";
    el("pathway").textContent = route(snapshot.pathway);
    el("score").textContent = percent(snapshot.probability);
    el("threshold").textContent = percent(snapshot.threshold);
    el("mode-note").textContent = snapshot.mode_label ?
      "Reported operating mode: " + snapshot.mode_label + ". The returned threshold is shown above." :
      "The service did not return an operating-mode label.";
    const warnings = Array.isArray(snapshot.warnings) ? snapshot.warnings : [];
    el("warnings").replaceChildren(...warnings.map(warning => node("li",
      warning === "FRONT_FACADE_NOT_MODELED"
        ? "The classifier cannot score the front-facade detail separately. Evidence retrieval uses your full proposal."
        : warning
    )));
    el("warnings").hidden = !warnings.length;
    const sources = el("sources");
    sources.replaceChildren();
    for (const source of snapshot.sources || []) {
      const details = node("details", null, "disclosure");
      details.append(node("summary", source.id + " · " + source.title), node("p", source.text, "source-text"));
      sources.append(details);
    }
    if (!sources.childElementCount) sources.append(node("p", "No source excerpts were returned.", "small"));
    const report = el("report");
    report.replaceChildren();
    const lines = String(snapshot.report || "No report is available for this result.").split(/\r?\n/);
    for (const line of lines) if (line.trim() && line.trim() !== "---") appendRichLine(report, line);
    const services = el("component-status");
    services.replaceChildren();
    for (const [name, status] of Object.entries(snapshot.component_status || {})) {
      services.append(node("dt", name), node("dd", status));
    }
    if (!services.childElementCount) services.append(node("dt", "Service status"), node("dd", "Unavailable"));
    el("details").hidden = false;
    el("result-body").hidden = false;
    DeskPrecedents.render(el("precedents-content"), snapshot.comparison);
    el("precedents").hidden = false;
    el("chat-open").disabled = false;
    el("chat-dock").disabled = false;
    publishContext();
  }

  async function analyze(event) {
    event.preventDefault();
    if (!config) return;
    const address = el("address").value.trim();
    const proposed_work = el("work").value.trim();
    invalidate("Analyzing this proposal…");
    const mine = revision;
    const controller = new AbortController();
    pending = controller;
    el("analyze").disabled = true;
    try {
      const snapshot = await api("/api/analyze", {
        method: "POST", body: JSON.stringify({ address, proposed_work }), signal: controller.signal,
      });
      if (revision !== mine) return;
      if (!snapshot?.analysis_id) throw new Error("The service did not return an analysis ID.");
      render(snapshot);
    } catch (error) {
      if (revision === mine) el("analysis-state").textContent = error.message;
    } finally {
      if (revision === mine) {
        pending = null;
        el("analyze").disabled = false;
      }
    }
  }

  function hideDrawer() {
    el("chat-drawer").hidden = true;
    el("chat-frame").removeAttribute("src");
  }

  function showDrawer() {
    if (!active) return;
    if (popup && !popup.closed) popup.close();
    popup = null;
    if (el("chat-drawer").hidden) {
      el("chat-drawer").hidden = false;
      el("chat-frame").src = "/chat-window";
    }
    el("drawer-close").focus();
  }

  el("chat-open").addEventListener("click", () => {
    if (!active) return;
    if (popup && !popup.closed) { popup.focus(); return; }
    try { popup = window.open("/chat-window", "_blank", "popup,width=470,height=710,resizable=yes,scrollbars=yes"); }
    catch { popup = null; }
    if (!popup || popup.closed) { showDrawer(); return; }
    hideDrawer();
    popup.focus();
  });
  el("chat-dock").addEventListener("click", showDrawer);
  el("drawer-close").addEventListener("click", () => {
    hideDrawer();
    (active ? el("chat-dock") : el("analyze")).focus();
  });
  el("proposal-form").addEventListener("submit", analyze);
  el("proposal-form").addEventListener("input", () => invalidate("Run a new analysis for the edited proposal."));
  el("sample").addEventListener("click", () => {
    if (!config) return;
    el("address").value = config.default_address;
    el("work").value = config.default_work;
    invalidate("Saved sample restored. Select Analyze proposal to load its result.");
  });
  window.addEventListener("pagehide", () => invalidate("Analysis closed."));
  api("/api/config").then(data => {
    config = data;
    el("address").disabled = false;
    el("work").disabled = false;
    el("address").value = data.default_address || "";
    el("work").value = data.default_work || "";
    el("environment").textContent = data.mode === "demo"
      ? "Demo · Saved 17 King Street analysis and scripted chat. Use the sample inputs."
      : "Live · This desk uses the configured analysis and research services.";
    el("sample").hidden = data.mode !== "demo";
    el("analyze").disabled = false;
  }).catch(error => { el("environment").textContent = "Could not load desk settings. " + error.message; });
})();
