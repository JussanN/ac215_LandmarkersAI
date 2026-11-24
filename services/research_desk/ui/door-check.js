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
  // Allocate separate results for both analyses, the Walton case, and browser observations.
  const result = {mode: "live", full: null, short: null, walton: null, ui: {}};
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
    // Expand evidence, details, and comparison disclosures so their contents can be checked.
    for (const disclosure of doc.querySelectorAll("#sources details,#details details,#precedents-content details")) disclosure.open = true;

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
    record(key, "Review pathway and score", visible(byId("pathway")) && visible(byId("score")) && visible(byId("threshold"))
        // Validate the fractions, positive threshold, and translated pathway.
        && isProbability(score) && isProbability(threshold) && threshold > 0 && text("pathway") === pathway
        // Compare the hearing flag with the numeric decision at the returned threshold.
        && rawPathway !== "" && flagsHearing === (score >= threshold)
        // Compare formatted probability and threshold with the displayed values.
        && text("score") === percent(score) && text("threshold") === percent(threshold),
        // Record the actual displayed numbers for inspection.
        text("pathway") + " | " + text("score") + " | threshold " + text("threshold"));

    // Find the main page's link to the separate Walton Avenue archive.
    const archiveLink = doc.querySelector("a[href='/precedent-example']");
    // Check that the visible link names the correct address.
    record(key, "Historical case link", visible(archiveLink) && archiveLink.textContent.includes("711 Walton Avenue") &&
        // Require that the historical page itself passed its independent check.
        result.ui.historical_page === true, "The proposal links to the verified window-case page.");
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
    // Match saved permit IDs to the two allowed retrieved-card categories.
    const cardsShown = permits.filter(s => cards.some(c => c.id === s.id && ["Shared feature · verify scope","General context"].includes(c.category)
      // Check that the corresponding identifier and category are visible on the page.
      && compareCards.some(d => visible(d) && d.querySelector(".record-category")?.textContent === s.id + " · " + c.category
      // Match the card's title, proposed work, and recorded outcome against the snapshot.
      && d.querySelector("strong")?.textContent === c.title && d.textContent.includes(c.proposed) && d.textContent.includes(c.outcome))));
    // Count the cards for which the comparison found a shared feature.
    const common = cards.filter(card => card.category === "Shared feature · verify scope").length;
    // Find the separately labeled curated door case by its fixed ID and category.
    const curated = cards.filter(card => card.id === "ARCHIVE-DOOR" && card.category === "Curated door comparison");
    // Require every card to come from a retrieved permit or the curated case.
    const honest = cards.every(card => permits.some(s => s.id === card.id) || curated.includes(card));
    // Require visible precedents, at least one actual retrieval, and known card provenance.
    record(key, "Historical permits displayed", visible(byId("precedents")) && permits.length > 0 && honest &&
      // Compare card counts and report the number with shared features.
      compareCards.length === cards.length && cardsShown.length === permits.length, cardsShown.length + " permit card(s); " + common +
      // Record that an overlap still requires reviewing the original excerpt.
      " with a detected feature in common. Inspect the excerpt before relying on a match.");

    // Select the first curated case for detailed checks.
    const archived = curated[0];
    // Find the displayed curated door card by its exact category.
    const display = compareCards.find(d => d.querySelector(".record-category")?.textContent === "Curated door comparison");
    // Collect original-document URLs, stripping fragments before comparing files.
    const urls = display ? [...display.querySelectorAll("a")].map(a => a.href.split("#")[0]) : [];
    // Restrict the expected archive documents to the NYC LPC calendar location.
    const official = "https://www.nyc.gov/assets/lpc/downloads/pdf/calendar/";
    // Require retrieved permits, exactly one curated comparison, and its visible card.
    const archivedOK = permits.length > 0 && curated.length === 1 && visible(display) &&
      // Match the curated address to the 249 Church Street card on the page.
      /249 church street/i.test(archived.title) && display.textContent.includes(archived.title) &&
      // Require a displayed recorded outcome whose text mentions approval.
      display.textContent.includes(archived.outcome) && /approv/i.test(archived.outcome) &&
      // Require the scope or outcome to specify the canopy.
      /canopy/i.test(archived.proposed + " " + archived.outcome) &&
      // Check that both dated official calendar documents are linked.
      urls.includes(official + "03_04_08.pdf") && urls.includes(official + "01_22_08.pdf");
    // Record the outcome of the complete curated-case check.
    record(key, "Curated door case", archivedOK, archivedOK ?
      // Summarize the expected entryway/canopy evidence on a pass.
      "249 Church Street: official entryway/canopy case and primary-source links displayed." :
      // Show an explicit missing/incomplete-source explanation otherwise.
      "The source-backed door comparison was missing or incomplete.");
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
    if (!doc.getElementById("environment").textContent.startsWith("Live")) throw new Error("Expected a live proposal form.");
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

  // Verify that the independent archived Walton hearing is visible with primary sources.
  async function historical() {
    // Show the archive section before opening its frame.
    el("history-section").hidden = false;
    // Load the curated precedent route into the archive frame.
    const doc = await frameDocument(el("history-frame"), "/precedent-example");
    // Wait for its rendered historical record rather than only document load.
    const card = await poll(() => doc.querySelector("#archive-content .record-card"), 15, "Archived case did not render.");
    // Expand the card to make its recorded facts visible.
    card.open = true;
    // Fetch the historical data behind the example for comparison.
    result.walton = await get("/api/examples/walton");
    // Select the expected first archive record if one is present.
    const saved = result.walton.cards?.[0];
    // Read every source URL from the displayed card.
    const links = [...card.querySelectorAll("a")].map(a => a.href);
    // Match the archived category, exact docket, and title.
    const ok = saved?.category === "Archived hearing" && saved.id === "LPC-19-26494" && card.textContent.includes(saved.title) &&
      // Check the partial-approval wording and Walton Avenue page heading.
      card.textContent.includes("Approved in part/No action") && doc.querySelector("h1")?.textContent === "711 Walton Avenue" &&
      // Require an NYC source and verify all declared source URLs are present.
      links.some(link => new URL(link).hostname === "www.nyc.gov") && saved.links.every(link => links.includes(link.url));
    // Abort preflight if the historical case cannot be verified.
    if (!ok) throw new Error("The Walton example is incomplete or its docket, decision or sources did not render.");
    // Distinguish the passing window archive from the separate door-proposal matches.
    el("history-status").textContent = "PASS · Archived window hearing and source links displayed. Door matches are shown separately on each proposal.";
    // Record that the archive entry point passed before live analyses begin.
    result.ui.historical_page = true;
  // Finish validating the independently archived Walton Avenue example.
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
      // Check the Walton archive before spending inference on either door case.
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
