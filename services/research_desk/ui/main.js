// Enable strict JavaScript for the proposal page.
"use strict";

// Keep the proposal's state private while connecting its DOM, Desk API, and chat peer.
(() => {
  // Reuse common request, text-element, percentage, and pathway helpers.
  const { api, node, percent, route } = DeskUI;
  // Resolve frequently accessed controls in the main document by their IDs.
  const el = id => document.getElementById(id);
  // Restrict messages between the chat and proposal to this page's origin.
  const origin = location.origin;
  // Hold the session-verified settings that enable the form.
  let config = null;
  // Remember the current server snapshot while the form inputs remain unchanged.
  let active = null;
  // Keep recent chat turns so re-opening the popup restores this conversation.
  let history = [];
  // Track which accepted server turn a follow-up should reference.
  let previousTurnId = null;
  // Count edits and submissions so a late reply cannot replace a newer proposal.
  let revision = 0;
  // Retain the abort controller for the current analyze request.
  let pending = null;
  // Keep a handle to the popup so a second click can focus it.
  let popup = null;

  // Find the window currently authorized to exchange context with this form.
  function chatPeer() {
    // Prefer the existing popup while it remains open.
    if (popup && !popup.closed) return popup;
    // Otherwise use the visible drawer's iframe, or report that no chat is open.
    return el("chat-drawer").hidden ? null : el("chat-frame").contentWindow;
  // Finish selecting the chat window associated with the current page.
  }

  // Send the current result identity and conversation state to the active chat window.
  function publishContext() {
    // Choose the popup or drawer associated with this specific main window.
    const peer = chatPeer();
    // Send only when a chat peer currently exists.
    if (peer) peer.postMessage({
      // Attach the current revision, optional saved result ID, and follow-up history.
      type: "desk:context", analysisId: active?.analysis_id || null, revision, history, previousTurnId,
    // Limit delivery to the same application origin.
    }, origin);
  // Finish delivering the active analysis revision to chat.
  }

  // Handle readiness and history messages returned by the linked chat.
  window.addEventListener("message", event => {
    // Ignore messages from other origins, tabs, or an obsolete peer.
    if (event.origin !== origin || !event.source || event.source !== chatPeer()) return;
    // Read the accepted sender's message body.
    const message = event.data;
    // Resend the active proposal when a newly loaded chat announces readiness.
    if (message?.type === "desk:ready") publishContext();
    // Accept conversation updates only for the active saved analysis.
    if (message?.type === "desk:history" && active && message.analysisId === active.analysis_id &&
      // Also require the current edit revision and an actual array of turns.
      message.revision === revision && Array.isArray(message.history)) {
      // Retain at most twelve turns for redisplay if the user re-opens chat.
      history = message.history.slice(-12);
      // Keep a follow-up handle only when the peer provided a string.
      previousTurnId = typeof message.previousTurnId === "string" ? message.previousTurnId : null;
    // Finish accepting a history update from the current analysis and revision.
    }
  // Register the listener for messages from the active chat window.
  });

  // Invalidate the displayed result and linked conversation when the proposal changes.
  function invalidate(message) {
    // Advance the generation number used to reject late analysis responses.
    revision++;
    // Cancel any analysis still in flight after an edit or navigation.
    pending?.abort();
    // Release the aborted request handle.
    pending = null;
    // Discard the reference to the previous proposal's saved snapshot.
    active = null;
    // Clear the conversation shown for the former result.
    history = [];
    // Drop the old server follow-up handle to prevent cross-proposal history.
    previousTurnId = null;
    // Remove the old result ID from the DOM so linked windows can detect the change.
    delete document.documentElement.dataset.analysisId;
    // Show the caller-supplied reason for the reset.
    el("analysis-state").textContent = message;
    // Hide the earlier prediction metrics.
    el("result-body").hidden = true;
    // Hide the earlier evidence, report, and component statuses.
    el("details").hidden = true;
    // Hide the comparison section until another analysis supplies its data.
    el("precedents").hidden = true;
    // Remove the preceding proposal's precedent cards from the document.
    el("precedents-content").replaceChildren();
    // Prevent opening an unlinked popup.
    el("chat-open").disabled = true;
    // Disable the in-page chat entry point for the same reason.
    el("chat-dock").disabled = true;
    // Allow a new analysis only after the Desk configuration has loaded.
    el("analyze").disabled = !config;
    // Notify an open chat that the old result is no longer active.
    publishContext();
  // Finish resetting the page after its proposal or result changes.
  }

  // Render the supported subset of report formatting with literal DOM text.
  function appendRichLine(container, line) {
    // Recognize Markdown heading markers at the beginning of a line.
    const heading = /^#{1,6}\s+/.test(line);
    // Use a section heading for marked lines and a paragraph for ordinary text.
    const paragraph = node(heading ? "h3" : "p");
    // Remove heading markers and display bullet prefixes as a bullet character.
    const content = line.replace(/^#{1,6}\s+/, "").replace(/^\s*[-*]\s+/, "• ");
    // Separate bold spans from surrounding plain text.
    content.split(/(\*\*.+?\*\*)/g).forEach(part => {
      // Put delimited text inside a strong element while stripping the delimiters.
      if (part.startsWith("**") && part.endsWith("**")) paragraph.append(node("strong", part.slice(2, -2)));
      // Insert all other content as plain text, preserving any literal markup.
      else paragraph.append(document.createTextNode(part));
    // Finish rendering the inline pieces of this report line.
    });
    // Append the completed report line to its container.
    container.append(paragraph);
  // Finish appending one formatted report paragraph.
  }

  // Populate the result, warnings, evidence, precedents, and chat controls from one saved snapshot.
  function render(snapshot) {
    // Mark this response as the active proposal.
    active = snapshot;
    // Publish the result ID on the root element for chat and the door comparison test.
    document.documentElement.dataset.analysisId = snapshot.analysis_id;
    // Clear the prior loading message after the response arrives.
    el("analysis-state").textContent = "";
    // Display the user-facing review pathway.
    el("pathway").textContent = route(snapshot.pathway);

    // Display the estimated chance of Commission hearing.
    el("score").textContent = percent(snapshot.probability);

    // Describe the probability in plain language.
    const probability = snapshot.probability;
    const threshold = snapshot.threshold;

    let probabilityLevel = "Unavailable";

    if (typeof probability === "number" && Number.isFinite(probability)) {
      probabilityLevel = probability < 0.01
        ? "Low likelihood"
        : probability < 0.05
          ? "Moderate likelihood"
          : "Higher likelihood";
    }

    el("probability-level").textContent = probabilityLevel;

    // Explain why the model selected the pathway.
    if (
      typeof probability === "number" &&
      Number.isFinite(probability) &&
      typeof threshold === "number" &&
      Number.isFinite(threshold)
    ) {
      const belowThreshold = probability < threshold;

      el("why-result").textContent = belowThreshold
        ? "The estimated chance of a Commission hearing is below the model’s review cutoff, so this proposal was classified as likely Staff review."
        : "The estimated chance of a Commission hearing meets or exceeds the model’s review cutoff, so this proposal may require Commission review.";

      el("threshold-note").textContent =
        "The model’s review cutoff for this assessment was " + percent(threshold) + ".";
    } else {
      el("why-result").textContent =
        "The model returned a review-pathway estimate, but the supporting probability information is unavailable.";

      el("threshold-note").textContent =
        "The model cutoff was not returned.";
    }

    // Read the warning list defensively from the snapshot.
    const warnings = Array.isArray(snapshot.warnings) ? snapshot.warnings : [];
    // Build one list item per warning and replace earlier warning content.
    el("warnings").replaceChildren(...warnings.map(warning => node("li",
      // Recognize the model's specific front-facade feature warning.
      warning === "FRONT_FACADE_NOT_MODELED"
        // Explain why that feature cannot be scored separately while retrieval still sees the full text.
        ? "The classifier cannot score the front-facade detail separately. Evidence retrieval uses your full proposal."
        // Display other server warnings as supplied.
        : warning
    // Finish constructing the list of warnings for this result.
    )));
    // Suppress an empty warning list.
    el("warnings").hidden = !warnings.length;
    // Locate the source excerpt panel.
    const sources = el("sources");
    // Remove excerpts from the previous proposal.
    sources.replaceChildren();
    // Walk the available retrieved sources, including partial results.
    for (const source of snapshot.sources || []) {
      // Make each source a collapsible disclosure.
      const details = node("details", null, "disclosure");
      // Label the excerpt with its saved identifier and title and render the passage as text.
      details.append(node("summary", source.id + " · " + source.title), node("p", source.text, "source-text"));
      // Add this completed disclosure to the source panel.
      sources.append(details);
    // Finish adding each returned source excerpt.
    }
    // Explain an empty source list without inventing evidence.
    if (!sources.childElementCount) sources.append(node("p", "No source excerpts were returned.", "small"));
    // Locate the report body independently from the source excerpts.
    const report = el("report");
    // Remove the previous report before rendering a new one.
    report.replaceChildren();
    // Split the supplied report or its missing-state message into display lines.
    const lines = String(snapshot.report || "No report is available for this result.").split(/\r?\n/);
    // Skip blank lines and Markdown divider lines when rendering report content.
    for (const line of lines) if (line.trim() && line.trim() !== "---") appendRichLine(report, line);
    // Locate the definition list for component-level status.
    const services = el("component-status");
    // Clear any displayed statuses from the preceding analysis.
    services.replaceChildren();
    // Read each component name and its status from this response.
    for (const [name, status] of Object.entries(snapshot.component_status || {})) {
      // Display the component as a term and the returned status as its definition.
      services.append(node("dt", name), node("dd", status));
    // Finish displaying the state of each backend component.
    }
    // Provide an explicit unavailable state if the service sent no statuses.
    if (!services.childElementCount) services.append(node("dt", "Service status"), node("dd", "Unavailable"));
    // Reveal the source, report, and service sections.
    el("details").hidden = false;
    // Reveal the completed prediction card.
    el("result-body").hidden = false;
    // Use the same saved permit cards and summary as the linked chat.
    DeskPrecedents.render(el("precedents-content"), snapshot.comparison);
    // Show the comparison panel, including its possible unavailable state.
    el("precedents").hidden = false;
    // Enable opening a popup now that this proposal has an analysis ID.
    el("chat-open").disabled = false;
    // Enable the alternate in-page chat.
    el("chat-dock").disabled = false;
    // Refresh an already open chat with the newly selected result.
    publishContext();
  // Finish rendering the saved prediction, sources, and chat link.
  }

  // Link each error to its field and remove the invalid state as soon as the user edits it.
  function setFieldError(id, message) {
    const field = el(id);
    const hint = el(id + "-error");
    hint.textContent = message;
    hint.hidden = !message;
    if (message) field.setAttribute("aria-invalid", "true");
    else field.removeAttribute("aria-invalid");
  }

  // Submit one proposal while excluding obsolete results from later revisions.
  async function analyze(event) {
    // Keep the form submission in the current page.
    event.preventDefault();
    // Wait for the configuration handshake before sending a live proposal.
    if (!config) return;
    // Remove accidental leading and trailing spaces from the address.
    const address = el("address").value.trim();
    // Read the user's full work description and trim only exterior whitespace.
    const proposed_work = el("work").value.trim();
    // Check both trimmed fields together so the user can correct them in one pass.
    setFieldError("address", address ? "" : "Enter a New York City street address.");
    setFieldError("work", proposed_work ? "" : "Describe the work you are proposing.");
    if (!address || !proposed_work) {
      invalidate("Check the highlighted fields before submitting.");
      el(address ? "work" : "address").focus();
      return;
    }
    // Clear stale results and show the analysis-in-progress message.
    invalidate("Analyzing this proposal…");
    // Capture this submission's revision for all response checks.
    const mine = revision;
    // Make this request cancellable on edits or navigation.
    const controller = new AbortController();
    // Register its controller as the current one.
    pending = controller;
    // Prevent duplicate submits while awaiting this proposal's response.
    el("analyze").disabled = true;
    // Handle the upstream call and result validation together.
    try {
      // Ask the Research Desk to run its configured analysis pipeline.
      const snapshot = await api("/api/analyze", {
        // Send the address and work as JSON with the cancellation signal.
        method: "POST", body: JSON.stringify({ address, proposed_work }), signal: controller.signal,
      // Submit the proposal using this request's cancellation signal.
      });
      // Ignore the response if the user has already edited the form.
      if (revision !== mine) return;
      // Require a server result ID before enabling links to chat.
      if (!snapshot?.analysis_id) throw new Error("The service did not return an analysis ID.");
      // Show the verified current snapshot.
      render(snapshot);
    // Handle request, validation, and rendering errors.
    } catch (error) {
      // Display the error only if it still belongs to the current proposal.
      if (revision !== mine) return;
      if (error.status === 422 && error.field === "address") {
        setFieldError("address", error.message);
        el("analysis-state").textContent = "Check the property address before submitting again.";
        el("address").focus();
      } else {
        el("analysis-state").textContent = error.message;
      }
    // Restore input availability on both success and failure.
    } finally {
      // Avoid changing controls now owned by a newer request.
      if (revision === mine) {
        // Release this request's controller after completion.
        pending = null;
        // Re-enable the form for another submission.
        el("analyze").disabled = false;
      // Finish releasing the form for the still-current request.
      }
    // Finish submission cleanup whether analysis succeeded or failed.
    }
  // Finish handling the submitted proposal.
  }

  // Close the docked chat and detach its content.
  function hideDrawer() {
    // Hide the drawer from the page and assistive technology.
    el("chat-drawer").hidden = true;
    // Remove the chat document from the iframe when closing it.
    el("chat-frame").removeAttribute("src");
  // Finish closing and clearing the embedded chat.
  }

  // Offer the same linked chat inside the page.
  function showDrawer() {
    // Require a current analysis before opening the drawer.
    if (!active) return;
    // Close the separate chat to keep one active peer for this form.
    if (popup && !popup.closed) popup.close();
    // Release the popup reference.
    popup = null;
    // Initialize the iframe only when opening a hidden drawer.
    if (el("chat-drawer").hidden) {
      // Reveal the docked chat panel.
      el("chat-drawer").hidden = false;
      // Load the same chat route used by the popup.
      el("chat-frame").src = "/chat-window";
    // Finish opening the embedded chat if it was hidden.
    }
    // Move keyboard focus to the drawer's close control.
    el("drawer-close").focus();
  // Finish bringing the chat drawer into use.
  }

  // Open or refocus the separate chat in response to a deliberate user click.
  el("chat-open").addEventListener("click", () => {
    // Ignore clicks until the form has a saved result.
    if (!active) return;
    // Focus an existing popup instead of creating another.
    if (popup && !popup.closed) { popup.focus(); return; }
    // Request a resizable, scrollable popup with an initial narrow layout.
    try { popup = window.open("/chat-window", "_blank", "popup,width=470,height=710,resizable=yes,scrollbars=yes"); }
    // Handle browsers that reject popup creation by exception.
    catch { popup = null; }
    // Use the drawer when the popup was blocked or immediately closed.
    if (!popup || popup.closed) { showDrawer(); return; }
    // Close the drawer once the separate window is available.
    hideDrawer();
    // Bring the new popup forward.
    popup.focus();
  // Register the handler that opens or reuses a chat window.
  });
  // Wire the explicit in-page chat button to the drawer.
  el("chat-dock").addEventListener("click", showDrawer);
  // Return focus to a useful main-page control when closing the drawer.
  el("drawer-close").addEventListener("click", () => {
    // Tear down the embedded chat document.
    hideDrawer();
    // Focus the chat control for a valid result or the analyze button otherwise.
    (active ? el("chat-dock") : el("analyze")).focus();
  // Register the handler that closes the embedded drawer.
  });
  // Route keyboard and button submissions through the same analyze handler.
  el("proposal-form").addEventListener("submit", analyze);
  // Immediately invalidate a saved prediction when proposal inputs change.
  for (const id of ["address", "work"]) {
    el(id).addEventListener("input", () => {
      setFieldError(id, "");
      invalidate("Run a new analysis for the edited proposal.");
    });
  }
  // Restore the exact saved demonstration inputs on demand.
  el("sample").addEventListener("click", () => {
    // Use defaults only after the settings response is present.
    if (!config) return;
    // Copy the configured sample address into the form.
    el("address").value = config.default_address;
    // Copy the matching sample scope of work.
    el("work").value = config.default_work;
    setFieldError("address", "");
    setFieldError("work", "");
    // Require a new explicit submit before showing a result for the restored inputs.
    invalidate("Saved sample restored. Select Analyze proposal to load its result.");
  // Register the handler that restores the packaged example.
  });
  // Drop the live context and cancel work when leaving this page.
  window.addEventListener("pagehide", () => invalidate("Analysis closed."));
  // Confirm the browser session before enabling input or analysis.
  DeskUI.sessionConfig().then(data => {
    // Store the verified Desk settings for later submissions.
    config = data;
    // Allow address edits after configuration succeeds.
    el("address").disabled = false;
    // Allow work-description edits after configuration succeeds.
    el("work").disabled = false;
    // Prepopulate the example address when supplied.
    el("address").value = data.default_address || "";
    // Prepopulate the matching work description when supplied.
    el("work").value = data.default_work || "";
    // Keep the technical environment status out of the user-facing interface.
    el("environment").textContent = "";
    el("environment").hidden = true;
    // Offer the restore-sample action only during a demonstration.
    el("sample").hidden = data.mode !== "demo";
    // Release the Analyze button once the session and inputs are ready.
    el("analyze").disabled = false;
  // Leave the form gated and display a useful startup error if the configuration fails.
  }).catch(error => {
  console.error("Could not load Research Desk settings:", error);
});
// Initialize the proposal page within its private scope.
})();
