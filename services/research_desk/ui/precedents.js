"use strict";

window.DeskPrecedents = (() => {
  const { node } = DeskUI;

  function appendLinks(parent, links) {
    if (!Array.isArray(links)) return;
    const list = node("ul", null, "record-links");
    for (const entry of links) {
      if (typeof entry?.url !== "string" || typeof entry.label !== "string") continue;
      let url;
      try { url = new URL(entry.url); } catch { continue; }
      if (url.protocol !== "https:" || url.username || url.password) continue;
      const item = node("li");
      const anchor = node("a", entry.label);
      anchor.href = url.href;
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
      item.append(anchor);
      list.append(item);
    }
    if (list.childElementCount) parent.append(list);
  }

  function render(container, comparison) {
    container.replaceChildren();
    if (!comparison || !Array.isArray(comparison.cards)) {
      container.append(node("p", "Precedent comparison is unavailable for this result.", "state"));
      return;
    }
    if (comparison.summary) container.append(node("p", comparison.summary, "comparison-note"));
    const firstCandidate = comparison.cards.findIndex(card => card.category !== "General context");
    comparison.cards.forEach((card, index) => {
      const record = node("details", null, "record-card");
      record.open = index === Math.max(0, firstCandidate);
      const heading = node("summary");
      const sourceLabel = /^P\d+$/.test(card.id) ? card.id + " · " + card.category : card.category;
      heading.append(node("strong", card.title), node("span", sourceLabel, "record-category"));
      record.append(heading);
      const facts = node("dl", null, "record-facts");
      const archived = card.category === "Curated window comparison" || card.category === "Archived hearing";
      for (const [field, label] of [
        ["proposed", "Proposed work"], ["outcome", "Recorded outcome"],
        ["overlap", card.category === "Archived hearing" ? "Building features" : "What matches"],
        ["difference", archived ? "Hearing account" : "What differs"], ["unknown", "What to verify"],
      ]) {
        if (card[field]) facts.append(node("dt", label), node("dd", card[field]));
      }
      record.append(facts);
      appendLinks(record, card.links);
      container.append(record);
    });
  }

  return { render, appendLinks };
})();
