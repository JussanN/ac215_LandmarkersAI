// Run the shared precedent card renderer in strict mode.
"use strict";

// Expose one comparison renderer to both the proposal and archive pages.
window.DeskPrecedents = (() => {
  // Use the shared DOM helper to insert each field as literal text.
  const { node } = DeskUI;

  // Append the accepted source URLs as independent, labeled links.
  function appendLinks(parent, links) {
    // Ignore missing or malformed collections of source links.
    if (!Array.isArray(links)) return;
    // Create the list that will contain only usable links.
    const list = node("ul", null, "record-links");
    // Inspect the label and URL supplied for each source.
    for (const entry of links) {
      // Require strings for both pieces of visible link data.
      if (typeof entry?.url !== "string" || typeof entry.label !== "string") continue;
      // Reserve the parsed URL for scheme and credential checks.
      let url;
      // Parse an absolute URL and skip entries the browser cannot interpret.
      try { url = new URL(entry.url); } catch { continue; }
      // Allow HTTPS destinations that have no embedded username or password.
      if (url.protocol !== "https:" || url.username || url.password) continue;
      // Create a separate list item for the source record.
      const item = node("li");
      // Use the supplied source label as the link text.
      const anchor = node("a", entry.label);
      // Assign the parsed absolute URL as the target.
      anchor.href = url.href;
      // Open the primary source in another browsing context.
      anchor.target = "_blank";
      // Keep the destination independent of the Desk window and omit its referrer.
      anchor.rel = "noopener noreferrer";
      // Place the source link inside the item.
      item.append(anchor);
      // Collect the item for insertion into the document.
      list.append(item);
    // Finish validating and displaying the supplied source links.
    }
    // Avoid producing an empty list when all entries were skipped.
    if (list.childElementCount) parent.append(list);
  // Finish attaching the list of usable primary-source links.
  }

  // Build a comparison panel with recorded outcomes, differences, gaps, and sources.
  function render(container, comparison) {
    // Clear any cards belonging to an earlier proposal.
    container.replaceChildren();
    // Handle responses that cannot provide a list of comparison cards.
    if (!comparison || !Array.isArray(comparison.cards)) {
      // Give the panel a visible unavailable state.
      container.append(node("p", "Precedent comparison is unavailable for this result.", "state"));
      // Skip card rendering after showing that state.
      return;
    // Finish handling results with no available comparison.
    }
    // Display the comparison summary when supplied.
    if (comparison.summary) container.append(node("p", comparison.summary, "comparison-note"));
    // Prefer an explicitly matched or historical card over general context for initial expansion.
    const firstCandidate = comparison.cards.findIndex(card => card.category !== "General context");
    // Draw every returned comparison in server order.
    comparison.cards.forEach((card, index) => {
      // Represent one precedent as an expandable card.
      const record = node("details", null, "record-card");
      // Expand the selected candidate or the first card if all are general context.
      record.open = index === Math.max(0, firstCandidate);
      // Create the clickable disclosure label for this record.
      const heading = node("summary");
      // Prefix retrieved permit categories with their local P-number citation ID.
      const sourceLabel = /^P\d+$/.test(card.id) ? card.id + " · " + card.category : card.category;
      // Show the card's title and its category together.
      heading.append(node("strong", card.title), node("span", sourceLabel, "record-category"));
      // Attach the heading to the expandable card.
      record.append(heading);
      // Lay out record fields as term-and-description pairs.
      const facts = node("dl", null, "record-facts");
      // Select historical labels for the curated window case and archived hearing.
      const archived = card.category === "Curated window comparison" || card.category === "Archived hearing";
      // Iterate through the common card fields in a consistent reading order.
      for (const [field, label] of [
        // Start with the originally proposed scope and recorded outcome.
        ["proposed", "Proposed work"], ["outcome", "Recorded outcome"],
        // Describe overlap as building features for the archived hearing.
        ["overlap", card.category === "Archived hearing" ? "Building features" : "What matches"],
        // Adapt the difference label to the record and show unresolved verification needs.
        ["difference", archived ? "Hearing account" : "What differs"], ["unknown", "What to verify"],
      // Read each field's stored value under the corresponding display label.
      ]) {
        // Skip missing fields and render populated values as literal text.
        if (card[field]) facts.append(node("dt", label), node("dd", card[field]));
      // Finish adding fields that are present on this case.
      }
      // Attach the completed facts list to this record.
      record.append(facts);
      // Attach links back to original evidence where available.
      appendLinks(record, card.links);
      // Publish the finished precedent card to the panel.
      container.append(record);
    // Finish adding each returned precedent card to the comparison.
    });
  // Finish rendering the comparison in the requested container.
  }

  // Share both HTML rendering helpers with the chat and the proposal page.
  return { render, appendLinks };
// Expose the shared precedent rendering functions.
})();
