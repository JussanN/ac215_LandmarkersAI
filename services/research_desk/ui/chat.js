"use strict";

(() => {
  const { api, node, percent, route } = DeskUI;
  const el = id => document.getElementById(id);
  const origin = location.origin;
  const host = window.parent !== window ? window.parent : window.opener;
  const suggestions = [...document.querySelectorAll("[data-question]")];
  let id = null;
  let revision = -1;
  let snapshot = null;
  let config = null;
  let history = [];
  let previousTurnId = null;
  let pending = null;
  let busy = false;

  function linked() {
    try {
      return Boolean(id && host && !host.closed && host.document.documentElement.dataset.analysisId === id);
    } catch { return false; }
  }

  function controls() {
    const enabled = Boolean(snapshot && config && !busy);
    el("question").disabled = !enabled;
    el("send").disabled = !enabled;
    el("mode").disabled = !enabled;
    suggestions.forEach(button => { button.disabled = !enabled; });
  }

  function clear() {
    pending?.abort();
    pending = null;
    busy = false;
    id = null;
    snapshot = null;
    history = [];
    previousTurnId = null;
    el("context-title").textContent = "No linked analysis";
    el("context-state").textContent = "Run an analysis in the main window to link this chat.";
    el("context-details").hidden = true;
    el("linked-work").textContent = "";
    el("linked-result").textContent = "";
    el("question").value = "";
    el("chat-status").textContent = "";
    el("messages").replaceChildren();
    if (el("source-dialog").open) el("source-dialog").close();
    controls();
  }

  function showMode() {
    const council = el("mode").value === "council";
    if (!config) { el("mode-help").textContent = ""; return; }
    if (!config.council_available) {
      el("mode-help").textContent = "Quick answers use the linked result. The research council is unavailable in this configuration.";
      return;
    }
    if (config.mode === "demo") {
      el("mode-help").textContent = council ? "Scripted example of evidence review, criticism, and a chair’s conclusion." :
        "Scripted answers based on the saved sample.";
    } else {
      el("mode-help").textContent = council ? "Specialists examine the same result and challenge each other’s findings. This takes longer and uses multiple model calls." :
        "One model answers using the linked prediction and source excerpts.";
    }
  }

  function addEvidence(card, citations, expanded = false) {
    if (!citations?.length) return;
    const group = node("details");
    group.open = expanded;
    group.append(node("summary", "Cited sources (" + citations.length + ")"));
    for (const cite of citations) {
      const source = snapshot?.sources?.find(entry => entry.id === cite.id);
      if (!source) continue;
      const button = node("button", cite.id + " · " + source.title, "text-button");
      button.type = "button";
      button.addEventListener("click", () => {
        el("source-title").textContent = source.id + " · " + source.title;
        el("source-text").textContent = source.text;
        el("source-dialog").showModal();
      });
      group.append(button, node("blockquote", cite.quote));
    }
    card.append(group);
  }

  function renderHistory() {
    const messages = el("messages");
    messages.replaceChildren();
    for (const turn of history) {
      const assistant = turn.role === "assistant";
      const card = node("article", null, "turn " + (assistant ? "assistant-turn" : "user-turn"));
      let heading = assistant ? (turn.mode === "council" ? "Research council" : "Quick answer") : "You";
      if (assistant && turn.response.answer_origin === "saved_analysis") heading = "From your saved analysis";
      if (assistant && turn.response.answer_origin === "partial_review") heading = "From a completed review";
      if (assistant && turn.response.answer_origin === "precedent_comparison") heading = "Precedent comparison";
      card.append(node("h3", heading));
      if (!assistant) { card.append(node("p", turn.text, "turn-text")); messages.append(card); continue; }
      const data = turn.response;
      card.append(node("p", data.answer, "turn-text"));
      if (data.status && data.status !== "answered") {
        const label = data.answer_origin === "precedent_comparison" ? "Evidence status" : data.answer_origin ? (turn.mode === "council" ? "Council review" : "Quick review") : "Answer status";
        card.append(node("p", label + ": " + String(data.status).replaceAll("_", " "), "small"));
      }
      addEvidence(card, data.citations, true);
      DeskPrecedents.appendLinks(card, data.source_links);
      if (data.rounds?.length) {
        const rounds = node("details");
        rounds.append(node("summary", "Review findings (" + data.rounds.length + ")"));
        for (const round of data.rounds) {
          const item = node("div", null, "council-round");
          item.append(node("strong", round.role + " · " + round.model), node("p", round.summary));
          addEvidence(item, round.citations);
          rounds.append(item);
        }
        card.append(rounds);
      }
      if (data.limitations?.length) {
        const limits = node("details");
        limits.append(node("summary", "Limitations"));
        const list = node("ul");
        data.limitations.forEach(detail => list.append(node("li", detail)));
        limits.append(list);
        card.append(limits);
      }
      messages.append(card);
    }
  }

  function saveHistory() {
    if (linked()) host.postMessage({ type: "desk:history", analysisId: id, revision, history, previousTurnId }, origin);
  }

  function addTurn(turn) {
    history = [...history, turn].slice(-12);
    renderHistory();
    saveHistory();
  }

  async function bind(message) {
    if (message.revision < revision || (message.revision === revision && message.analysisId === id)) return;
    clear();
    revision = message.revision;
    if (!message.analysisId) return;
    id = message.analysisId;
    const mine = id;
    const controller = new AbortController();
    pending = controller;
    el("context-title").textContent = "Loading linked proposal…";
    el("context-state").textContent = "Fetching the saved analysis.";
    try {
      const [settings, result] = await Promise.all([
        config ? Promise.resolve(config) : api("/api/config", { signal: controller.signal }),
        api("/api/results/" + encodeURIComponent(mine), { signal: controller.signal }),
      ]);
      if (id !== mine || controller.signal.aborted) return;
      if (!linked() || result.analysis_id !== mine) { clear(); return; }
      config = settings;
      snapshot = result;
      const councilOption = el("mode").querySelector('[value="council"]');
      councilOption.disabled = !config.council_available;
      if (!config.council_available) el("mode").value = "quick";
      showMode();
      el("context-title").textContent = result.address || "Linked proposal";
      el("context-state").textContent = config.mode === "demo" ? "Saved demo result · scripted replies" : "Live result · questions use this saved analysis";
      el("context-details").hidden = false;
      el("linked-work").textContent = result.proposed_work;
      el("linked-result").textContent = route(result.pathway) + " · Hearing probability " + percent(result.probability) + " · Threshold " + percent(result.threshold);
      previousTurnId = typeof message.previousTurnId === "string" ? message.previousTurnId : null;
      history = Array.isArray(message.history) ? message.history.slice(-12) : [];
      renderHistory();
      controls();
    } catch (error) {
      if (id !== mine || controller.signal.aborted) return;
      clear();
      el("context-state").textContent = "Could not link this result. " + error.message + " Reopen chat or run the proposal again.";
    }
  }

  async function ask(question) {
    if (!linked()) { clear(); return; }
    if (!snapshot || !config || busy || !question) return;
    const mine = id;
    const mode = el("mode").value;
    const controller = new AbortController();
    pending = controller;
    busy = true;
    controls();
    el("question").value = "";
    el("chat-status").textContent = question === "Which precedents support this proposal?" ? "Comparing saved evidence…" : mode === "council" ? "The council is reviewing this result…" : "Preparing an answer…";
    const last = history.at(-1);
    if (last?.role !== "user" || last.text !== question) addTurn({ role: "user", text: question });
    try {
      const result = await api("/api/chat", {
        method: "POST", signal: controller.signal,
        body: JSON.stringify({ analysis_id: mine, question, mode, ...(previousTurnId ? { previous_turn_id: previousTurnId } : {}) }),
      });
      if (id !== mine || controller.signal.aborted) return;
      if (!linked() || result.analysis_id !== mine) { clear(); return; }
      if (typeof result.turn_id === "string") {
        previousTurnId = result.turn_id;
      }
      addTurn({ role: "assistant", mode, response: result });
      el("chat-status").textContent = "";
    } catch (error) {
      if (id !== mine || controller.signal.aborted) return;
      if (!linked()) { clear(); return; }
      if (previousTurnId && (error.status === 409 || (error.status === 404 && error.message.startsWith("Previous reply")))) {
        previousTurnId = null;
        saveHistory();
        el("question").value = question;
        el("chat-status").textContent = "The earlier exchange expired. Rephrase your follow-up as a standalone question and send it again.";
      } else if ([403, 404, 409, 410].includes(error.status)) {
        clear();
        el("context-state").textContent = "This result is unavailable. Run the proposal again to continue.";
      } else {
        el("chat-status").textContent = error.message + " You can retry the question.";
        el("question").value = question;
      }
    } finally {
      if (id === mine && !controller.signal.aborted) {
        busy = false;
        pending = null;
        controls();
      }
    }
  }

  window.addEventListener("message", event => {
    if (event.origin !== origin || !host || event.source !== host) return;
    if (event.data?.type === "desk:context" && Number.isInteger(event.data.revision)) bind(event.data);
  });
  window.addEventListener("focus", () => { if (id && !linked()) clear(); });
  window.addEventListener("pagehide", () => pending?.abort());
  el("mode").addEventListener("change", showMode);
  el("chat-form").addEventListener("submit", event => { event.preventDefault(); ask(el("question").value.trim()); });
  suggestions.forEach(button => button.addEventListener("click", () => ask(button.dataset.question)));
  clear();
  if (host && !host.closed) host.postMessage({ type: "desk:ready" }, origin);
})();
