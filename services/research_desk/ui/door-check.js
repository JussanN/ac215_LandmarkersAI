"use strict";

(() => {
  const el = id => document.getElementById(id);
  const ADDRESS = "420 West 45th Street, New York, NY";
  const WORK = {
    full: "Replace the historic main entrance door on the front facade.",
    short: "Replace the historic main entrance door.",
  };
  const result = {mode: "live", full: null, short: null, walton: null, ui: {}};
  const receipts = new Set();
  const get = async path => {
    const response = await fetch(path, {credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(15000)});
    if (!response.ok) throw new Error(path.split("/api/results/")[0] + " returned HTTP " + response.status);
    return response.json();
  };
  function poll(read, seconds, message) {
    const until = Date.now() + seconds * 1000;
    return new Promise((resolve, reject) => {
      function check() {
        try {
          const value = read();
          if (value) return resolve(value);
          if (Date.now() >= until) throw new Error(message);
          setTimeout(check, 150);
        } catch (error) { reject(error); }
      }
      check();
    });
  }
  function frameDocument(frame, path) {
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error("The page at " + path + " did not load.")), 20000);
      frame.addEventListener("load", () => {
        clearTimeout(timeout);
        try { resolve(frame.contentDocument); } catch(error) { reject(error); }
      }, {once:true});
      frame.src = path;
    });
  }
  function record(key, label, pass, detail) {
    result.ui[key].push({label, pass: Boolean(pass), detail});
    const item = document.createElement("li");
    item.textContent = (pass ? "PASS" : "CHECK") + " · " + label + " · " + detail;
    el(key + "-checks").append(item);
  }
  function verifyRendered(key, doc, snapshot) {
    const byId = id => doc.getElementById(id);
    const text = id => byId(id)?.textContent.trim() || "";
    const visible = element => Boolean(element && element.getClientRects().length && !element.closest("[hidden]"));
    const normalized = text => text.replace(/\s+/g, " ").trim();
    const compareCards = [...doc.querySelectorAll("#precedents-content .record-card")];
    for (const disclosure of doc.querySelectorAll("#sources details,#details details,#precedents-content details")) disclosure.open = true;

    const score = snapshot.probability;
    const threshold = snapshot.threshold;
    const percent = value => new Intl.NumberFormat("en-US", {style:"percent", maximumFractionDigits:3}).format(value);
    const rawPathway = String(snapshot.pathway || "").toUpperCase();
    const pathway = {STAFF:"Staff review", COMMISSION_RISK:"COMMISSION_RISK", COMMISSION:"Commission hearing"}[rawPathway];
    const flagsHearing = ["COMMISSION_RISK", "COMMISSION"].includes(rawPathway);
    const isProbability = value => Number.isFinite(value) && value >= 0 && value <= 1;
    record(key, "Exact proposal", byId("address").value === ADDRESS && byId("work").value === WORK[key]
        && snapshot.address === ADDRESS && snapshot.proposed_work === WORK[key], byId("work").value);
    record(key, "Review pathway and score", visible(byId("pathway")) && visible(byId("score")) && visible(byId("threshold"))
        && isProbability(score) && isProbability(threshold) && threshold > 0 && text("pathway") === pathway
        && rawPathway !== "" && flagsHearing === (score >= threshold)
        && text("score") === percent(score) && text("threshold") === percent(threshold),
        text("pathway") + " | " + text("score") + " | threshold " + text("threshold"));

    const archiveLink = doc.querySelector("a[href='/precedent-example']");
    record(key, "Historical case link", visible(archiveLink) && archiveLink.textContent.includes("711 Walton Avenue") &&
        result.ui.historical_page === true, "The proposal links to the verified window-case page.");
    const limitation = "FRONT_FACADE_NOT_MODELED";
    const hasWarning = (snapshot.warnings || []).includes(limitation);
    const shown = visible(byId("warnings")) && /front.facade.*separately/i.test(text("warnings"));
    const expectedWarning = key === "full";
    record(key, "Verified-model façade limitation", hasWarning === expectedWarning && shown === expectedWarning,
        key === "full" ? (shown && hasWarning ? "Separate façade feature omitted; full proposal retained." :
        "Expected the limitation for the previously verified deployment. Check the current model schema before claiming support.") :
        (hasWarning || shown ? "Unexpected omission warning for the short proposal." : "No front-façade warning."));

    const statuses = snapshot.component_status || {};
    const statusMatches = Object.entries({prediction:"available", retrieval:"available", report:"generated"})
      .every(([name, expected]) => statuses[name] === expected && [...byId("component-status").querySelectorAll("dt")]
        .some(dt => dt.textContent === name && dt.nextElementSibling?.textContent === expected));
    record(key, "Service status", visible(byId("component-status")) && statusMatches,
        Object.entries(statuses).map(([name,value]) => name + " " + value).join(" | ") || "Missing");
    const sources = snapshot.sources || [];
    const sourceElements = [...doc.querySelectorAll("#sources details")];
    for (const kind of ["rule","permit"]) {
      const entries = sources.filter(s => s.kind === kind);
      const displayed = entries.filter(s => s.text?.trim() && sourceElements.some(d =>
        d.querySelector("summary")?.textContent.startsWith(s.id + " · ") && visible(d.querySelector("p")) &&
        d.querySelector("p")?.textContent === s.text));
      record(key, "Retrieved " + kind + " evidence", displayed.length > 0 && displayed.length === entries.length,
             displayed.length + " source excerpt(s) visible.");
    }
    const report = snapshot.report;
    let reportProbe = "";
    if (typeof report === "string") {
      const lines = report.split(/\r?\n/).map(line => normalized(line.replace(/^#{1,6}\s+/, "").replace(/^\s*[-*]\s+/, "").replace(/\*\*/g, "")));
      reportProbe = lines.sort((a,b) => b.length-a.length)[0]?.slice(0,64) || "";
    }
    record(key, "Generated report", statuses.report === "generated" && reportProbe.length > 0 &&
      visible(byId("report")) && normalized(text("report")).includes(reportProbe), report ? report.length + " characters in the saved report." : "Missing");

    const permits = sources.filter(s => s.kind === "permit");
    const cards = snapshot.comparison?.cards || [];
    const cardsShown = permits.filter(s => cards.some(c => c.id === s.id && ["Shared feature · verify scope","General context"].includes(c.category)
      && compareCards.some(d => visible(d) && d.querySelector(".record-category")?.textContent === s.id + " · " + c.category
      && d.querySelector("strong")?.textContent === c.title && d.textContent.includes(c.proposed) && d.textContent.includes(c.outcome))));
    const common = cards.filter(card => card.category === "Shared feature · verify scope").length;
    const curated = cards.filter(card => card.id === "ARCHIVE-DOOR" && card.category === "Curated door comparison");
    const honest = cards.every(card => permits.some(s => s.id === card.id) || curated.includes(card));
    record(key, "Historical permits displayed", visible(byId("precedents")) && permits.length > 0 && honest &&
      compareCards.length === cards.length && cardsShown.length === permits.length, cardsShown.length + " permit card(s); " + common +
      " with a detected feature in common. Inspect the excerpt before relying on a match.");

    const archived = curated[0];
    const display = compareCards.find(d => d.querySelector(".record-category")?.textContent === "Curated door comparison");
    const urls = display ? [...display.querySelectorAll("a")].map(a => a.href.split("#")[0]) : [];
    const official = "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/";
    const archivedOK = permits.length > 0 && curated.length === 1 && visible(display) &&
      /249 church street/i.test(archived.title) && display.textContent.includes(archived.title) &&
      display.textContent.includes(archived.outcome) && /approv/i.test(archived.outcome) &&
      /canopy/i.test(archived.proposed + " " + archived.outcome) &&
      urls.includes(official + "03_04_08.pdf") && urls.includes(official + "01_22_08.pdf");
    record(key, "Curated door case", archivedOK, archivedOK ?
      "249 Church Street: official entryway/canopy case and primary-source links displayed." :
      "The source-backed door comparison was missing or incomplete.");
  }
  async function examine(key) {
    el(key + "-section").hidden = false;
    result.ui[key] = [];
    const doc = await frameDocument(el(key + "-frame"), "/");
    await poll(() => doc.querySelector("#analyze:enabled"), 20, "The proposal form did not become ready.");
    if (!doc.getElementById("environment").textContent.startsWith("Live")) throw new Error("Expected a live proposal form.");
    const address = doc.getElementById("address");
    address.value = ADDRESS;
    const work = doc.getElementById("work");
    work.value = WORK[key];
    work.dispatchEvent(new Event("input", {bubbles:true}));
    el("state").textContent = "Submitted " + (key === "full" ? "the full" : "the shorter") + " proposal. Waiting for the live analysis…";
    doc.getElementById("analyze").click();
    const id = await poll(() => {
      const id = doc.documentElement.dataset.analysisId;
      if (id && !doc.getElementById("result-body").hidden) return id;
      if (!doc.getElementById("analyze").disabled) throw new Error(doc.getElementById("analysis-state").textContent || "Form failed.");
      return null;
    }, 300, "The form did not return within five minutes. No new request was submitted.");
    if (receipts.has(id)) throw new Error("The server reused an analysis ID across the two proposals.");
    receipts.add(id);
    const {analysis_id, ...snapshot} = await get("/api/results/" + encodeURIComponent(id));
    if (analysis_id !== id) throw new Error("Saved result does not match the form.");
    result[key] = snapshot;
    verifyRendered(key, doc, snapshot);
  }

  async function historical() {
    el("history-section").hidden = false;
    const doc = await frameDocument(el("history-frame"), "/precedent-example");
    const card = await poll(() => doc.querySelector("#archive-content .record-card"), 15, "Archived case did not render.");
    card.open = true;
    result.walton = await get("/api/examples/walton");
    const saved = result.walton.cards?.[0];
    const links = [...card.querySelectorAll("a")].map(a => a.href);
    const ok = saved?.category === "Archived hearing" && saved.id === "LPC-19-26494" && card.textContent.includes(saved.title) &&
      card.textContent.includes("Approved in part/No action") && doc.querySelector("h1")?.textContent === "711 Walton Avenue" &&
      links.some(link => new URL(link).hostname === "www.nyc.gov") && saved.links.every(link => links.includes(link.url));
    if (!ok) throw new Error("The Walton example is incomplete or its docket, decision or sources did not render.");
    el("history-status").textContent = "PASS · Archived window hearing and source links displayed. Door matches are shown separately on each proposal.";
    result.ui.historical_page = true;
  }
  el("download").addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(result,null,2)], {type:"application/json"}));
    const a = document.createElement("a");
    a.href = url; a.download = "landmarkers-420-browser-" + result.started_at.replace(/[:.]/g,"-") + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  });
  el("start").addEventListener("click", async () => {
    if (result.started_at) return;
    el("start").disabled = true;
    result.started_at = new Date().toISOString();
    try {
      for (const key of Object.keys(WORK)) await examine(key);
      const pass = Object.keys(WORK).every(key => result.ui[key].every(check => check.pass));
      el("state").textContent = pass ? "PASS · Both live forms displayed the expected data. Save the results below." :
        "One or more checks need attention. Review each item and save the results.";
    } catch(error) {
      result.ui.error = error.message;
      el("state").textContent = "Stopped · " + error.message;
    } finally {
      result.finished_at = new Date().toISOString();
      el("download").disabled = false;
    }
  });
  (async () => {
    try {
      if (!["127.0.0.1","localhost","[::1]"].includes(location.hostname)) throw new Error("Open this check on the loopback Research Desk.");
      if ((await get("/api/config")).mode !== "live") throw new Error("Start the Research Desk in live mode.");
      await historical();
      el("start").disabled = false;
      el("state").textContent = "Ready. Both door forms will remain open for inspection.";
    } catch(error) {
      el("state").textContent = "Preflight stopped before any proposal was submitted. " + error.message;
    }
  })();
})();
