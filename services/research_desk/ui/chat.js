// Enable strict mode for the standalone chat script.
"use strict";

// Own one chat's binding, cancellation, and history independently of other open windows.
(() => {
  // Share JSON requests, DOM construction, percentage formatting, and pathway names with the main page.
  const { api, node, percent, route } = DeskUI;
  // Resolve the chat window's controls by DOM ID.
  const el = id => document.getElementById(id);
  // Use the current origin for every parent-window message.
  const origin = location.origin;
  // Select the parent when embedded and the opener when running as a popup.
  const host = window.parent !== window ? window.parent : window.opener;
  // Collect the buttons that carry preset questions.
  const suggestions = [...document.querySelectorAll("[data-question]")];
  // Track the server-issued ID of the proposal this chat represents.
  let id = null;
  // Start before the first proposal revision so the initial context will be accepted.
  let revision = -1;
  // Keep the retrieved proposal snapshot for displaying evidence and details.
  let snapshot = null;
  // Cache the Desk settings once this window has loaded them.
  let config = null;
  // Keep this chat's displayed sequence of questions and answers.
  let history = [];
  // Store the handle that ties a follow-up to an accepted server answer.
  let previousTurnId = null;
  // Keep the current fetch cancellable when the user moves to another result.
  let pending = null;
  // Track whether an answer is in progress to prevent parallel submissions.
  let busy = false;

  // Verify that the host still displays this chat's saved proposal.
  function linked() {
    // Guard access to the host document because its navigation can change the origin.
    try {
      // Require a current ID, a live host, and the same ID on the host's root element.
      return Boolean(id && host && !host.closed && host.document.documentElement.dataset.analysisId === id);
    // Treat an inaccessible host as a lost link.
    } catch { return false; }
  // Finish checking whether chat can still communicate with its proposal window.
  }

  // Apply the same availability rule to all ways of asking a question.
  function controls() {
    // Allow input only when a result and settings exist and no answer is pending.
    const enabled = Boolean(snapshot && config && !busy);
    // Gate the free-text field with that readiness flag.
    el("question").disabled = !enabled;
    // Gate the submit button together with the input.
    el("send").disabled = !enabled;
    // Lock the answer-mode selector while a turn is in progress.
    el("mode").disabled = !enabled;
    // Apply the same gate to every suggested question.
    suggestions.forEach(button => { button.disabled = !enabled; });
  // Finish synchronizing the form and suggestion controls with the current chat state.
  }

  // Remove the old proposal and all derived chat state in one reset.
  function clear() {
    // Abort any snapshot fetch or model answer for the old ID.
    pending?.abort();
    // Release the controller that was just cancelled.
    pending = null;
    // Clear the in-progress flag after cancellation.
    busy = false;
    // Remove the saved proposal identity.
    id = null;
    // Drop the snapshot used for sources and labels.
    snapshot = null;
    // Discard conversation turns belonging to the old analysis.
    history = [];
    // Clear the server follow-up handle for the old conversation.
    previousTurnId = null;
    // Show a neutral heading while no analysis is linked.
    el("context-title").textContent = "No linked analysis";
    // Tell the user where a fresh analysis must originate.
    el("context-state").textContent = "Run an analysis in the main window to link this chat.";
    // Hide the expandable linked-proposal details.
    el("context-details").hidden = true;
    // Remove the previous scope of work from the page.
    el("linked-work").textContent = "";
    // Remove the previous pathway, probability, and threshold.
    el("linked-result").textContent = "";
    // Clear unsent question text to avoid carrying it across properties.
    el("question").value = "";
    // Clear transient answer or error messages.
    el("chat-status").textContent = "";
    // Remove all rendered conversation cards.
    el("messages").replaceChildren();
    // Close any citation viewer still displaying the old proposal's sources.
    if (el("source-dialog").open) el("source-dialog").close();
    // Recalculate control availability with the now-empty state.
    controls();
  // Finish discarding the previous analysis and its pending work.
  }

  // Explain the available answer mode and its model-call behavior.
  function showMode() {
    // Check which mode the user selected.
    const council = el("mode").value === "council";
    // Leave the help area empty until configuration has arrived.
    if (!config) { el("mode-help").textContent = ""; return; }
    // Use a dedicated explanation when only quick review is configured.
    if (!config.council_available) {
      // Describe the remaining quick-answer capability.
      el("mode-help").textContent = "Quick answers use the linked result. The research council is unavailable in this configuration.";
      // Stop here so the generic mode descriptions cannot overwrite it.
      return;
    // Exit the branch that supplies the Quick-only mode explanation.
    }
    // Describe scripted behavior separately in demo mode.
    if (config.mode === "demo") {
      // For a demo council, describe the staged review and chair decision.
      el("mode-help").textContent = council ? "Scripted example of evidence review, criticism, and a chair’s conclusion." :
        // For a demo quick answer, identify the saved sample as its basis.
        "Scripted answers based on the saved sample.";
    // Choose the alternative help texts for live mode.
    } else {
      // Explain that live council uses multiple model calls on the same result.
      el("mode-help").textContent = council ? "Specialists examine the same result and challenge each other’s findings. This takes longer and uses multiple model calls." :
        // Explain the single-model path for live quick answers.
        "One model answers using the linked prediction and source excerpts.";
    // Finish choosing the help text for the active environment and answer mode.
    }
  // Finish updating the mode description.
  }

  // Render validated citations and let the reader inspect each original passage.
  function addEvidence(card, citations, expanded = false) {
    // Skip the disclosure when the answer has no citations.
    if (!citations?.length) return;
    // Create one expandable group for this answer's sources.
    const group = node("details");
    // Honor the caller's choice to show citations initially expanded.
    group.open = expanded;
    // Label the group with the supplied citation count.
    group.append(node("summary", "Cited sources (" + citations.length + ")"));
    // Resolve each citation against the current saved snapshot.
    for (const cite of citations) {
      // Look up the cited source by its stable in-result identifier.
      const source = snapshot?.sources?.find(entry => entry.id === cite.id);
      // Skip a citation that cannot be mapped to a source from this analysis.
      if (!source) continue;
      // Build a source button labeled with both its ID and document title.
      const button = node("button", cite.id + " · " + source.title, "text-button");
      // Keep the source button independent from any surrounding form.
      button.type = "button";
      // Show the matching document passage when this source is selected.
      button.addEventListener("click", () => {
        // Label the dialog with this specific source.
        el("source-title").textContent = source.id + " · " + source.title;
        // Display the complete saved excerpt alongside the cited quote.
        el("source-text").textContent = source.text;
        // Open the browser's modal source viewer.
        el("source-dialog").showModal();
      // Register the source-dialog click handler on this citation.
      });
      // Display the source control and the exact cited quotation together.
      group.append(button, node("blockquote", cite.quote));
    // Finish walking the answer's citations.
    }
    // Attach the completed citation disclosure to the answer or council-round card.
    card.append(group);
  // Finish attaching the evidence disclosure to its answer card.
  }

  // Rebuild the visible conversation from the retained twelve-turn history.
  function renderHistory() {
    // Locate the conversation log.
    const messages = el("messages");
    // Clear its rendered contents before drawing the current state.
    messages.replaceChildren();
    // Draw turns in chronological order.
    for (const turn of history) {
      // Identify which turns carry assistant response metadata.
      const assistant = turn.role === "assistant";
      // Give questions and answers distinct card styling.
      const card = node("article", null, "turn " + (assistant ? "assistant-turn" : "user-turn"));
      // Choose the initial heading from the author and requested answer mode.
      let heading = assistant ? (turn.mode === "council" ? "Research council" : "Quick answer") : "You";
      // Identify a fallback that came from the saved analysis.
      if (assistant && turn.response.answer_origin === "saved_analysis") heading = "From your saved analysis";
      // Identify a fallback based on a completed part of the model review.
      if (assistant && turn.response.answer_origin === "partial_review") heading = "From a completed review";
      // Label comparisons produced by the precedent feature.
      if (assistant && turn.response.answer_origin === "precedent_comparison") heading = "Precedent comparison";
      // Add the chosen author or answer-origin heading to the card.
      card.append(node("h3", heading));
      // Display user text directly, append its card, and skip assistant-only fields.
      if (!assistant) { card.append(node("p", turn.text, "turn-text")); messages.append(card); continue; }
      // Read the assistant payload recorded for this turn.
      const data = turn.response;
      // Render the answer as plain text.
      card.append(node("p", data.answer, "turn-text"));
      // Surface partial, unavailable, or insufficient replies explicitly.
      if (data.status && data.status !== "answered") {
        // Choose the status label that matches the response origin and mode.
        const label = data.answer_origin === "precedent_comparison" ? "Evidence status" : data.answer_origin ? (turn.mode === "council" ? "Council review" : "Quick review") : "Answer status";
        // Convert machine-readable status labels into words in the rendered card.
        card.append(node("p", label + ": " + String(data.status).replaceAll("_", " "), "small"));
      // Finish displaying an answer's nonstandard completion status.
      }
      // Show citations for the answer with their disclosure initially open.
      addEvidence(card, data.citations, true);
      // Append any source links supplied for the comparison.
      DeskPrecedents.appendLinks(card, data.source_links);
      // Add review findings only when the response contains council rounds.
      if (data.rounds?.length) {
        // Make the review details expandable beneath the main answer.
        const rounds = node("details");
        // Show how many review findings actually returned.
        rounds.append(node("summary", "Review findings (" + data.rounds.length + ")"));
        // Render the available specialist findings in order.
        for (const round of data.rounds) {
          // Create a separate styled section for each reviewer.
          const item = node("div", null, "council-round");
          // Identify the role and model and render its finding.
          item.append(node("strong", round.role + " · " + round.model), node("p", round.summary));
          // Attach this reviewer's own citations to the round.
          addEvidence(item, round.citations);
          // Add the completed reviewer section to the disclosure.
          rounds.append(item);
        // Finish collecting the findings and citations for each review round.
        }
        // Attach the council findings after the main answer.
        card.append(rounds);
      // Finish the optional council-rounds section of this answer.
      }
      // Display limitations when the gateway returned any.
      if (data.limitations?.length) {
        // Create an expandable limitations panel.
        const limits = node("details");
        // Label the panel for the reader.
        limits.append(node("summary", "Limitations"));
        // Collect limitations as a readable list.
        const list = node("ul");
        // Create an item for each limitation supplied by the backend.
        data.limitations.forEach(detail => list.append(node("li", detail)));
        // Put the list inside its disclosure.
        limits.append(list);
        // Attach the limitations to the current assistant card.
        card.append(limits);
      // Finish the limitations disclosure for this answer.
      }
      // Append the completed assistant turn to the conversation log.
      messages.append(card);
    // Finish adding one card per conversation turn.
    }
  // Finish rebuilding the conversation display.
  }

  // Return recent turns and the follow-up handle to the hosting proposal page.
  function saveHistory() {
    // Send the history only if the host still owns this exact analysis.
    if (linked()) host.postMessage({ type: "desk:history", analysisId: id, revision, history, previousTurnId }, origin);
  // Finish returning the visible conversation to its owning window.
  }

  // Record a new user or assistant turn and synchronize it with the host.
  function addTurn(turn) {
    // Append the turn and retain only the most recent twelve.
    history = [...history, turn].slice(-12);
    // Refresh the displayed conversation.
    renderHistory();
    // Save the updated history with the linked main window.
    saveHistory();
  // Finish displaying and preserving the newly appended turn.
  }

  // Bind the popup or drawer to the exact result announced by its host.
  async function bind(message) {
    // Ignore obsolete revisions and duplicate bindings to the same result.
    if (message.revision < revision || (message.revision === revision && message.analysisId === id)) return;
    // Drop the prior result and cancel its pending work.
    clear();
    // Remember the revision that supplied the new context.
    revision = message.revision;
    // Leave the UI unlinked when the host has invalidated its proposal.
    if (!message.analysisId) return;
    // Capture the new analysis ID from the accepted message.
    id = message.analysisId;
    // Retain a local copy for stale-response checks after awaiting I/O.
    const mine = id;
    // Create an abort signal for the binding operation.
    const controller = new AbortController();
    // Make the new lookup cancellable by future context changes.
    pending = controller;
    // Show the transition while the saved proposal is loading.
    el("context-title").textContent = "Loading linked proposal…";
    // Describe the saved-result lookup in the accessible status line.
    el("context-state").textContent = "Fetching the saved analysis.";
    // Attempt to load both configuration and the snapshot, handling session loss.
    try {
      // Retrieve independent settings and result data concurrently.
      const [settings, result] = await Promise.all([
        // Use cached settings if available; otherwise fetch them with this lookup's abort signal.
        config ? Promise.resolve(config) : api("/api/config", { signal: controller.signal }),
        // Fetch the session-owned snapshot using a URL-encoded analysis ID.
        api("/api/results/" + encodeURIComponent(mine), { signal: controller.signal }),
      // Wait for both the saved analysis and its runtime settings.
      ]);
      // Discard a result that arrived after cancellation or rebinding.
      if (id !== mine || controller.signal.aborted) return;
      // Require the same ID in the host DOM and the server response.
      if (!linked() || result.analysis_id !== mine) { clear(); return; }
      // Cache the settings for later bindings.
      config = settings;
      // Make the verified snapshot available to rendering and citations.
      snapshot = result;
      // Find the option that requests a council review.
      const councilOption = el("mode").querySelector('[value="council"]');
      // Enable it only when the server advertises that capability.
      councilOption.disabled = !config.council_available;
      // Select quick review if council became unavailable.
      if (!config.council_available) el("mode").value = "quick";
      // Update the answer-mode explanation.
      showMode();
      // Use the returned property address as the linked-result title.
      el("context-title").textContent = result.address || "Linked proposal";
      // Identify scripted demo replies or live replies grounded in this result.
      el("context-state").textContent = config.mode === "demo" ? "Saved demo result · scripted replies" : "Live result · questions use this saved analysis";
      // Reveal the details after result verification succeeds.
      el("context-details").hidden = false;
      // Display the exact work description that was scored.
      el("linked-work").textContent = result.proposed_work;
      // Show the pathway, hearing probability, and threshold from the linked snapshot.
      el("linked-result").textContent = route(result.pathway) + " · Hearing probability " + percent(result.probability) + " · Threshold " + percent(result.threshold);
      // Restore a well-formed continuation handle from the previous popup or drawer.
      previousTurnId = typeof message.previousTurnId === "string" ? message.previousTurnId : null;
      // Restore up to twelve recent turns when the host supplied a history array.
      history = Array.isArray(message.history) ? message.history.slice(-12) : [];
      // Redisplay those restored questions and answers.
      renderHistory();
      // Enable chat now that configuration and snapshot are ready.
      controls();
    // Handle a failed configuration or saved-result lookup.
    } catch (error) {
      // Ignore failures associated with a superseded binding.
      if (id !== mine || controller.signal.aborted) return;
      // Return to the unlinked state after a current lookup failure.
      clear();
      // Display the gateway's error and directions for re-establishing the result.
      el("context-state").textContent = "Could not link this result. " + error.message + " Reopen chat or run the proposal again.";
    // Finish handling a failed lookup of the saved analysis.
    }
  // Finish binding the chat window to this analysis revision.
  }

  // Submit a user question against a single saved analysis and handle late or partial replies.
  async function ask(question) {
    // Clear context immediately if the host has already changed proposals.
    if (!linked()) { clear(); return; }
    // Require a verified snapshot, configuration, a nonempty question, and an idle chat.
    if (!snapshot || !config || busy || !question) return;
    // Capture the current analysis ID before waiting for the response.
    const mine = id;
    // Capture the selected review mode for this turn.
    const mode = el("mode").value;
    // Make the question request cancellable.
    const controller = new AbortController();
    // Register the question controller as the pending operation.
    pending = controller;
    // Mark the chat busy before changing the form controls.
    busy = true;
    // Disable other submissions until the answer returns.
    controls();
    // Clear the submitted question from the composer.
    el("question").value = "";
    // Show progress tailored to precedent lookup, council review, or quick answering.
    el("chat-status").textContent = question === "Which precedents support this proposal?" ? "Comparing saved evidence…" : mode === "council" ? "The council is reviewing this result…" : "Preparing an answer…";
    // Inspect the most recent displayed turn for a retry of the same question.
    const last = history.at(-1);
    // Append the user message unless it is already the last pending question.
    if (last?.role !== "user" || last.text !== question) addTurn({ role: "user", text: question });
    // Request an answer and handle expected session and provider errors.
    try {
      // Send the question to the same-origin Desk chat endpoint.
      const result = await api("/api/chat", {
        // Select POST and attach this question's abort signal.
        method: "POST", signal: controller.signal,
        // Send the analysis ID, question, mode, and any prior accepted turn ID.
        body: JSON.stringify({ analysis_id: mine, question, mode, ...(previousTurnId ? { previous_turn_id: previousTurnId } : {}) }),
      // Send the chat request with the selected result, mode, and conversation parent.
      });
      // Discard the reply after a result change or cancellation.
      if (id !== mine || controller.signal.aborted) return;
      // Require the host and the returned answer to refer to the same saved analysis.
      if (!linked() || result.analysis_id !== mine) { clear(); return; }
      // Advance the conversation only when the backend issued a new handle.
      if (typeof result.turn_id === "string") {
        // Remember that handle for a follow-up to this reply.
        previousTurnId = result.turn_id;
      // Finish saving the server-issued parent for the next follow-up.
      }
      // Add the assistant turn with its response metadata and requested mode.
      addTurn({ role: "assistant", mode, response: result });
      // Clear the waiting status once this answer is visible.
      el("chat-status").textContent = "";
    // Handle result expiry, invalid continuation handles, or transient request errors.
    } catch (error) {
      // Ignore errors from a request that has since been cancelled or replaced.
      if (id !== mine || controller.signal.aborted) return;
      // Reset immediately if the main page no longer shows this result.
      if (!linked()) { clear(); return; }
      // Recognize the conflict or missing-reply response for an old follow-up handle.
      if (previousTurnId && (error.status === 409 || (error.status === 404 && error.message.startsWith("Previous reply")))) {
        // Drop the invalid parent turn so the user can start fresh.
        previousTurnId = null;
        // Propagate the cleared follow-up handle back to the host.
        saveHistory();
        // Restore the original question for rephrasing.
        el("question").value = question;
        // Explain how to continue as a standalone question.
        el("chat-status").textContent = "The earlier exchange expired. Rephrase your follow-up as a standalone question and send it again.";
      // Handle statuses indicating a lost or unauthorized analysis.
      } else if ([403, 404, 409, 410].includes(error.status)) {
        // Clear the inaccessible result and conversation.
        clear();
        // Direct the user back to the proposal page for a new analysis.
        el("context-state").textContent = "This result is unavailable. Run the proposal again to continue.";
      // Handle remaining request errors as potentially retryable.
      } else {
        // Show the original error and a retry option.
        el("chat-status").textContent = error.message + " You can retry the question.";
        // Restore the question so the user need not retype it.
        el("question").value = question;
      // Finish choosing the appropriate recovery for a failed question.
      }
    // Release request state whether the service succeeded or failed.
    } finally {
      // Reset only controls still owned by the same active request.
      if (id === mine && !controller.signal.aborted) {
        // Allow another question on this result.
        busy = false;
        // Release the completed request controller.
        pending = null;
        // Recompute the form and suggestion-button state.
        controls();
      // Finish releasing the controls that still belong to this question.
      }
    // Complete cleanup of the pending request.
    }
  // Finish the question-and-answer cycle.
  }

  // Receive result bindings posted by the authorized hosting page.
  window.addEventListener("message", event => {
    // Accept messages only from the expected origin and specific host window.
    if (event.origin !== origin || !host || event.source !== host) return;
    // Require a Desk context message with a numeric edit revision before binding.
    if (event.data?.type === "desk:context" && Number.isInteger(event.data.revision)) bind(event.data);
  // Register the listener for context updates from the owning window.
  });
  // Drop stale context when focus returns after the host has changed.
  window.addEventListener("focus", () => { if (id && !linked()) clear(); });
  // Abort pending work when the chat page is being hidden or closed.
  window.addEventListener("pagehide", () => pending?.abort());
  // Refresh mode help whenever the user changes the selection.
  el("mode").addEventListener("change", showMode);
  // Submit trimmed free text through the same ask function as suggestions.
  el("chat-form").addEventListener("submit", event => { event.preventDefault(); ask(el("question").value.trim()); });
  // Map each suggested button to the full question in its data attribute.
  suggestions.forEach(button => button.addEventListener("click", () => ask(button.dataset.question)));
  // Start with empty conversation state and disabled controls.
  clear();
  // Notify an available opener or parent that it can now send the active context.
  if (host && !host.closed) host.postMessage({ type: "desk:ready" }, origin);
// Run the chat-page setup in its own scope.
})();
