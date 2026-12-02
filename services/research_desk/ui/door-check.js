// Enable strict mode for the two-proposal live acceptance check.
"use strict";

// Collect browser observations for the two door scopes and the independent archived hearing.
(() => {
  // Locate controls on the outer test page by ID.
  const el = id => document.getElementById(id);
  // Hold the property constant to isolate the change in scope wording.
  const ADDRESS = "420 West 45th Street, New York, NY";
  // Keep the two literal proposal descriptions together for repeatable submissions.
  const WORK = {
    // Exercise the classifier limitation using the complete front-facade proposal.
    full: "Replace the historic main entrance door on the front facade.",
    // Use the shorter version for the comparison at the same property.
    short: "Replace the historic main entrance door.",
  // Finish defining the two versions of the door proposal.
  };
  // Allocate separate results for both analyses, the independent archives, and browser observations.
  const result = {mode: "live", full: null, short: null, historical_examples: null, walton: null, ui: {}};
  // Track issued result IDs to catch accidental reuse between proposals.
  const receipts = new Set();
  // Read a saved result or archive record and retain an informative error status.
  const get = async path => {
    // Send the current browser's cookie and bound the uncached lookup to fifteen seconds.
    const response = await fetch(path, {credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(15000)});
    // Preserve request failures as failed test observations.
    if (!response.ok) {
      // Use a descriptive label for a saved-result failure without printing the analysis ID.
      const label = path.startsWith("/api/results/") ? "Saved proposal lookup" : path;
      // Read the gateway detail if its error body contains JSON.
      const detail = await response.json().catch(() => ({}));
      // Include the failing operation and the actual HTTP status in the test error.
      throw new Error(label + " returned HTTP " + response.status +
        // Append the API explanation only when it is readable text.
        (typeof detail.detail === "string" ? ". " + detail.detail : ""));
    // Finish constructing a diagnostic for an unsuccessful API request.
    }
    // Decode the successful lookup for the following assertions.
    return response.json();
  // Finish the helper that reads a Desk API result.
  };
  // Wait for an observable UI condition with an explicit per-step deadline.
  function poll(read, seconds, message) {
    // Convert the allowed seconds to an absolute millisecond deadline.
    const until = Date.now() + seconds * 1000;
    // Resolve this asynchronous wait when the condition finally produces a value.
    return new Promise((resolve, reject) => {
      // Check once and schedule the next observation only when necessary.
      function check() {
        // Handle timeout and failures thrown by the caller's observation function.
        try {
          // Read the current UI state.
          const value = read();
          // Immediately return a truthy observation as this step's result.
          if (value) return resolve(value);
          // Fail once the deadline passes without observing readiness.
          if (Date.now() >= until) throw new Error(message);
          // Schedule the next observation after 150 milliseconds.
          setTimeout(check, 150);
        // Reject the caller's waiting promise with the original failure.
        } catch (error) { reject(error); }
      // Finish one polling attempt.
      }
      // Start the first observation immediately.
      check();
    // Start the bounded polling sequence and return its promise.
    });
  // Finish the polling helper shared by the browser checks.
  }
  // Navigate an iframe and wait for its same-origin document before inspecting it.
  function frameDocument(frame, path) {
    // Wrap frame loading and access errors in one asynchronous operation.
    return new Promise((resolve, reject) => {
      // Limit navigation to twenty seconds to avoid a hung test page.
      const timeout = setTimeout(() => reject(new Error("The page at " + path + " did not load.")), 20000);
      // Register the load listener before assigning the new location.
      frame.addEventListener("load", () => {
        // Release the navigation deadline once the frame loads.
        clearTimeout(timeout);
        // Return the loaded document or propagate a frame access error.
        try { resolve(frame.contentDocument); } catch(error) { reject(error); }
      // Listen for this one navigation only.
      }, {once:true});
      // Navigate the frame to the requested Desk route.
      frame.src = path;
    // Finish registering the iframe load and timeout handlers.
    });
  // Finish the helper that obtains the embedded document.
  }
  // Record the same named pass/fail observation in the export and visible checklist.
  function record(key, label, pass, detail) {
    // Store the label, Boolean outcome, and evidence text for this case.
    result.ui[key].push({label, pass: Boolean(pass), detail});
    // Create a checklist row on the page.
    const item = document.createElement("li");
    // Distinguish a passing assertion from an item needing investigation.
    item.textContent = (pass ? "PASS" : "CHECK") + " · " + label + " · " + detail;
    // Append the observation to the matching door case.
    el(key + "-checks").append(item);
  // Finish recording one visible assertion in the appropriate case section.
  }
  // Compare a real rendered result with its server snapshot and both historical examples.
  function verifyRendered(key, doc, snapshot) {
    // Resolve IDs inside this proposal's iframe.
    const byId = id => doc.getElementById(id);
    // Read visible field text with whitespace trimmed and a safe empty fallback.
    const text = id => byId(id)?.textContent.trim() || "";
    // Require a layout box and no hidden ancestor before declaring content visible.
    const visible = element => Boolean(element && element.getClientRects().length && !element.closest("[hidden]"));
    // Normalize whitespace for report excerpt comparison.
    const normalized = text => text.replace(/\s+/g, " ").trim();
    // Collect the displayed precedent cards for this proposal.
    const compareCards = [...doc.querySelectorAll("#precedents-content .record-card")];
    // Open the same disclosure that users open to inspect the model's cutoff.
    const explanation = byId("threshold-note")?.closest("details");
    if (explanation) explanation.open = true;
    for (const disclosure of doc.querySelectorAll("#details details,#precedents-content details")) disclosure.open = true;

    // Read the saved hearing probability before any display formatting.
    const score = snapshot.probability;
    // Read the threshold used by the same model response.
    const threshold = snapshot.threshold;
    // Match the three-decimal percentage presentation used in the UI.
    const percent = value => new Intl.NumberFormat("en-US", {style:"percent", maximumFractionDigits:3}).format(value);
    // Normalize the server pathway name for label comparison.
    const rawPathway = String(snapshot.pathway || "").toUpperCase();
    // Map supported model labels to their displayed equivalents.
    const pathway = {STAFF:"Staff review", COMMISSION_RISK:"COMMISSION_RISK", COMMISSION:"Commission hearing"}[rawPathway];
    // Determine whether this pathway is a hearing flag.
    const flagsHearing = ["COMMISSION_RISK", "COMMISSION"].includes(rawPathway);
    // Require legitimate finite fractional values for both numeric fields.
    const isProbability = value => Number.isFinite(value) && value >= 0 && value <= 1;
    // Check the exact address and work in the submitted form.
    record(key, "Exact proposal", byId("address").value === ADDRESS && byId("work").value === WORK[key]
        // Independently compare both fields against the saved server result.
        && snapshot.address === ADDRESS && snapshot.proposed_work === WORK[key], byId("work").value);
    // Require the pathway label and both score fields to be visible.
    record(key, "Review pathway and score", visible(byId("pathway")) && visible(byId("score")) && visible(byId("threshold-note"))
        // Validate the fractions, positive threshold, and translated pathway.
        && isProbability(score) && isProbability(threshold) && threshold > 0 && text("pathway") === pathway
        // Compare the hearing flag with the numeric decision at the returned threshold.
        && rawPathway !== "" && flagsHearing === (score >= threshold)
        // Compare formatted probability and threshold with the displayed values.
        && explanation?.querySelector("summary")?.textContent.trim() === "How was this estimated?"
        && text("score") === percent(score) && text("threshold-note").match(/\d[\d,.]*%/g)?.includes(percent(threshold)),
        // Record the actual displayed numbers for inspection.
        text("pathway") + " | " + text("score") + " | " + text("threshold-note"));

    // Find the main page's link to the separate historical examples.
    const archiveLink = doc.querySelector("a[href='/precedent-example']");
    // Check that the visible link identifies the archive.
    record(key, "Historical case link", visible(archiveLink) && /^Historical examples(?:\s*↗)?$/.test(archiveLink.textContent.trim()) &&
        // Require that the historical page itself passed its independent check.
        result.ui.historical_page === true, "The proposal links to the historical examples page with both verified cases.");
    // Use the warning code that identifies the verified model schema limitation.
    const limitation = "FRONT_FACADE_NOT_MODELED";
    // Inspect the authoritative warning list in this result.
    const hasWarning = (snapshot.warnings || []).includes(limitation);
    // Check for the matching human-readable explanation in the visible warning panel.
    const shown = visible(byId("warnings")) && /front.facade.*separately/i.test(text("warnings"));
    // Expect this limitation only on the longer door proposal.
    const expectedWarning = key === "full";
    // Compare both the raw and rendered warning against that expectation.
    record(key, "Verified-model façade limitation", hasWarning === expectedWarning && shown === expectedWarning,
        // For the detailed proposal, report that retrieval retained the full scope.
        key === "full" ? (shown && hasWarning ? "Separate façade feature omitted; full proposal retained." :
        // Flag an unexpected change in schema behavior for review.
        "Expected the limitation for the previously verified deployment. Check the current model schema before claiming support.") :
        // For the shorter proposal, check that no irrelevant omission warning appears.
        (hasWarning || shown ? "Unexpected omission warning for the short proposal." : "No front-façade warning."));

    // Read the service-level statuses from the saved result.
    const statuses = snapshot.component_status || {};
    // Define the prediction, retrieval, and report outcomes expected for this live test.
    const statusMatches = Object.entries({prediction:"available", retrieval:"available", report:"generated"})
      // Check each saved service status and find its term in the displayed definition list.
      .every(([name, expected]) => statuses[name] === expected && [...byId("component-status").querySelectorAll("dt")]
        // Match that term to the immediately following displayed value.
        .some(dt => dt.textContent === name && dt.nextElementSibling?.textContent === expected));
    // Require the service status area to be visible as well as accurate.
    record(key, "Service status", visible(byId("component-status")) && statusMatches,
        // List the actual component outcomes so failures can be traced.
        Object.entries(statuses).map(([name,value]) => name + " " + value).join(" | ") || "Missing");
    // Read the saved evidence passages, falling back to an empty list.
    const sources = snapshot.sources || [];
    // Collect rendered source disclosures for comparison.
    const sourceElements = [...doc.querySelectorAll("#sources details")];
    // Evaluate rule passages separately from historical permit passages.
    for (const kind of ["rule","permit"]) {
      // Select the saved excerpts for the current evidence category.
      const entries = sources.filter(s => s.kind === kind);
      // Match each populated excerpt to a displayed disclosure.
      const displayed = entries.filter(s => s.text?.trim() && sourceElements.some(d =>
        // Require a matching identifier and a visible source paragraph.
        d.querySelector("summary")?.textContent.startsWith(s.id + " · ") && visible(d.querySelector("p")) &&
        // Check the full excerpt text for an exact match.
        d.querySelector("p")?.textContent === s.text));
      // Pass this category only when every saved excerpt is shown and at least one exists.
      record(key, "Retrieved " + kind + " evidence", displayed.length > 0 && displayed.length === entries.length,
             // Include the number of matching excerpts in the checklist.
             displayed.length + " source excerpt(s) visible.");
    // Finish validating the rendered citations of both source types.
    }
    // Read the report stored with this case.
    const report = snapshot.report;
    // Start with no textual evidence that the report was rendered.
    let reportProbe = "";
    // Prepare a comparison passage only when the saved report is text.
    if (typeof report === "string") {
      // Strip simple Markdown markup and normalize whitespace as the renderer does.
      const lines = report.split(/\r?\n/).map(line => normalized(line.replace(/^#{1,6}\s+/, "").replace(/^\s*[-*]\s+/, "").replace(/\*\*/g, "")));
      // Use up to 64 characters from the longest line as a recognizable report passage.
      reportProbe = lines.sort((a,b) => b.length-a.length)[0]?.slice(0,64) || "";
    // Finish deriving a probe from the actual generated report.
    }
    // Require the backend to report generation and the saved report to contain a comparison passage.
    record(key, "Generated report", statuses.report === "generated" && reportProbe.length > 0 &&
      // Confirm the passage appears in the visible report and record the original length.
      visible(byId("report")) && normalized(text("report")).includes(reportProbe), report ? report.length + " characters in the saved report." : "Missing");

    // Select only permit evidence for comparing retrieved case cards.
    const permits = sources.filter(s => s.kind === "permit");
    // Read the comparison cards attached to this exact snapshot.
    const cards = snapshot.comparison?.cards || [];
    // Compare the complete ordered list to the IDs gathered from this result's permit passages.
    const sameIds = permits.length === cards.length && permits.every((source, i) => source.id === cards[i].id);
    const cardsMatch = cards.every((card, i) => {
      const element = compareCards[i];
      return visible(element) && element.querySelector(".record-category")?.textContent === card.id + " · " + card.category
        && element.querySelector("strong")?.textContent === card.title
        && element.textContent.includes(card.proposed) && element.textContent.includes(card.outcome);
    });
    record(key, "Historical permits displayed", visible(byId("precedents")) && sameIds && cardsMatch
        && cards.length === compareCards.length, cards.length + " displayed card(s) checked against saved permit IDs.");
  // Finish validating the visible result against its saved snapshot.
  }
  // Submit one door variant through the real UI and inspect its saved result.
  async function examine(key) {
    // Reveal this case's dedicated iframe and checklist.
    el(key + "-section").hidden = false;
    // Initialize its independent list of observations.
    result.ui[key] = [];
    // Load the main proposal page inside the case's iframe.
    const doc = await frameDocument(el(key + "-frame"), "/");
    // Wait up to twenty seconds for the form to complete its session handshake.
    await poll(() => doc.querySelector("#analyze:enabled"), 20, "The proposal form did not become ready.");
    // Abort if the form would run a saved demo instead of a live proposal.
    const config = await doc.defaultView.DeskUI.sessionConfig();
    if (config.mode !== "live") throw new Error("Expected a live proposal form.");
    // Find the actual address input inside the frame.
    const address = doc.getElementById("address");
    // Use the fixed 420 West 45th Street address for this case.
    address.value = ADDRESS;
    // Locate the scope-of-work field inside the same form.
    const work = doc.getElementById("work");
    // Enter the exact wording for this variant.
    work.value = WORK[key];
    // Dispatch the usual edit event so the form resets any prior context.
    work.dispatchEvent(new Event("input", {bubbles:true}));
    // Tell the user which live proposal is being submitted.
    el("state").textContent = "Submitted " + (key === "full" ? "the full" : "the shorter") + " proposal. Waiting for the live analysis…";
    // Trigger the same submission action as pressing Analyze proposal manually.
    doc.getElementById("analyze").click();
    // Poll for the main page to render the new result and expose its identity.
    const id = await poll(() => {
      // Read the result ID published by the main page.
      const id = doc.documentElement.dataset.analysisId;
      // Accept it only after the result panel becomes visible.
      if (id && !doc.getElementById("result-body").hidden) return id;
      // Treat a re-enabled form without a visible result as a completed failure.
      if (!doc.getElementById("analyze").disabled) throw new Error(doc.getElementById("analysis-state").textContent || "Form failed.");
      // Continue waiting while the form is still submitting.
      return null;
    // Bound the wait to five minutes without automatically paying for a retry.
    }, 300, "The form did not return within five minutes. No new request was submitted.");
    // Fail if the server returned the same receipt for two different proposals.
    if (receipts.has(id)) throw new Error("The server reused an analysis ID across the two proposals.");
    // Register this case's distinct result ID for subsequent comparisons.
    receipts.add(id);
    // Refetch the owned result and separate its identifier from exportable case data.
    const {analysis_id, ...snapshot} = await get("/api/results/" + encodeURIComponent(id));
    // Verify that the saved result actually belongs to the ID shown by the form.
    if (analysis_id !== id) throw new Error("Saved result does not match the form.");
    // Save the result under the case key in the download.
    result[key] = snapshot;
    // Compare its fields to the live, rendered form.
    verifyRendered(key, doc, snapshot);
  // Finish checking one door proposal and saving its results.
  }

  // Check both archive cards before making either live proposal request.
  async function historical() {
    el("history-section").hidden = false;
    const doc = await frameDocument(el("history-frame"), "/precedent-example");
    const archive = await get("/api/examples");
    result.historical_examples = archive;
    const cards = await poll(() => {
      const elements = [...doc.querySelectorAll("#archive-content .record-card")];
      return elements.length === 2 && elements;
    }, 15, "Expected two historical example cards.");
    if (doc.querySelector("h1")?.textContent.trim() !== "Historical examples" || archive.cards?.length !== 2) {
      throw new Error("The historical examples page and archive data disagree.");
    }
    const cases = [
      {id: "LPC-19-26494", address: "711 Walton Avenue", outcome: /approved in part\/no action/i,
       calendars: ["02-11-20.pdf"]},
      {id: "ARCHIVE-DOOR", address: "249 Church Street", outcome: /approv/i,
       calendars: ["01_22_08.pdf", "03_04_08.pdf"]},
    ];
    for (const example of cases) {
      const saved = archive.cards.find(card => card.id === example.id);
      const element = cards.find(card => card.querySelector("summary strong")?.textContent === saved?.title);
      if (!saved?.title.includes(example.address) || !element || !example.outcome.test(saved.outcome)) {
        throw new Error("The archived case or its recorded outcome is missing for " + example.address + ".");
      }
      element.open = true;
      const urls = [...element.querySelectorAll("a")].map(link => link.href);
      const official = "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/";
      const files = urls.map(url => url.split("#")[0]);
      if (!element.textContent.includes(saved.outcome) || !saved.links?.every(link => urls.includes(link.url))
          || !example.calendars.every(name => files.includes(official + name))) {
        throw new Error("The archived decision or sources did not render for " + example.address + ".");
      }
    }
    // Keep the standalone Walton field readable by earlier evidence export consumers.
    result.walton = {cards: archive.cards.filter(card => card.id === "LPC-19-26494")};
    el("history-status").textContent = "PASS · 711 Walton Avenue and 249 Church Street displayed with their sources.";
    result.ui.historical_page = true;
  }
  // Export the completed or partial browser check for the team.
  el("download").addEventListener("click", () => {
    // Serialize the structured result as a downloadable JSON blob.
    const url = URL.createObjectURL(new Blob([JSON.stringify(result,null,2)], {type:"application/json"}));
    // Create a temporary download link.
    const a = document.createElement("a");
    // Use the run start time to give each download a distinguishable filename.
    a.href = url; a.download = "landmarkers-420-browser-" + result.started_at.replace(/[:.]/g,"-") + ".json";
    // Trigger the browser's download action.
    a.click();
    // Release the temporary blob URL after the click is processed.
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  // Register the export handler for the current set of results.
  });
  // Run each live case once when the user explicitly starts the check.
  el("start").addEventListener("click", async () => {
    // Prevent duplicate runs from the same page.
    if (result.started_at) return;
    // Disable the start button immediately to avoid double-click submissions.
    el("start").disabled = true;
    // Timestamp the beginning of this run in UTC.
    result.started_at = new Date().toISOString();
    // Keep enough data to export even when a case fails.
    try {
      // Run the full and short scopes sequentially through their own forms.
      for (const key of Object.keys(WORK)) await examine(key);
      // Require every recorded assertion in both cases to pass for an overall success.
      const pass = Object.keys(WORK).every(key => result.ui[key].every(check => check.pass));
      // Report that all expected data rendered when the observations pass.
      el("state").textContent = pass ? "PASS · Both live forms displayed the expected data. Save the results below." :
        // Otherwise direct the user to review the individual failed checks.
        "One or more checks need attention. Review each item and save the results.";
    // Handle a stopped or partially completed test sequence.
    } catch(error) {
      // Retain the diagnostic message in the exported JSON.
      result.ui.error = error.message;
      // Show the failure in the outer test page.
      el("state").textContent = "Stopped · " + error.message;
    // Finish timestamping and enable export on both success and failure.
    } finally {
      // Timestamp the end of the run in UTC.
      result.finished_at = new Date().toISOString();
      // Let the user save the captured observations.
      el("download").disabled = false;
    // Finish enabling export even if a live form failed.
    }
  // Register the single-run handler for both live proposals.
  });
  // Perform a local readiness and archive check before permitting paid live requests.
  (async () => {
    // Keep startup verification independent of submitting the two proposals.
    try {
      // Restrict the live test harness to loopback hostnames.
      if (!["127.0.0.1","localhost","[::1]"].includes(location.hostname)) throw new Error("Open this check on the loopback Research Desk.");
      // Verify the Desk reports live mode and a usable browser session.
      if ((await DeskUI.sessionConfig()).mode !== "live") throw new Error("Start the Research Desk in live mode.");
      // Check both archived cases before spending inference on either door case.
      await historical();
      // Enable the live-test button after all preflight checks pass.
      el("start").disabled = false;
      // Explain that both results will remain inspectable.
      el("state").textContent = "Ready. Both door forms will remain open for inspection.";
    // Report readiness failures before the user submits a proposal.
    } catch(error) {
      // Show which preflight condition prevented the run.
      el("state").textContent = "Preflight stopped before any proposal was submitted. " + error.message;
    // Finish handling conditions that prevent the browser checks from starting.
    }
  // Run the asynchronous preflight before allowing live checks.
  })();
// Initialize the two-proposal check page in its own scope.
})();
