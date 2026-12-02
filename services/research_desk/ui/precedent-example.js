// Enable strict mode for the archived hearing page.
"use strict";

// Load the historical examples when the archive page opens.
(async () => {
  // Locate the archive container that initially holds the loading message.
  const container = document.getElementById("archive-content");
  // Fetch the cases and provide a visible failure state if the request fails.
  try {
    // Request the curated hearings independently of any prediction.
    const comparison = await DeskUI.api("/api/examples");
    // Render the facts and original source links with the same card layout as the main page.
    DeskPrecedents.render(container, comparison);
  // Handle archive lookup or rendering errors.
  } catch (error) {
    // Replace the loading state with the error while preserving the rest of the page.
    container.textContent = "Could not load the historical examples. " + error.message;
  // Finish handling a failed lookup of the archived hearings.
  }
// Run the archive lookup when the precedent page loads.
})();
