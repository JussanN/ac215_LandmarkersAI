// Enable strict mode for the archived hearing page.
"use strict";

// Load the named historical case when the archive page opens.
(async () => {
  // Locate the archive container that initially holds the loading message.
  const container = document.getElementById("archive-content");
  // Fetch the case and provide a visible failure state if the request fails.
  try {
    // Request the curated Walton Avenue example independently of any prediction.
    const comparison = await DeskUI.api("/api/examples/walton");
    // Render its facts and original source links with the same card layout as the main page.
    DeskPrecedents.render(container, comparison);
  // Handle archive lookup or rendering errors.
  } catch (error) {
    // Replace the loading state with the error while preserving the rest of the page.
    container.textContent = "Could not load the archived case. " + error.message;
  // Finish handling a failed lookup of the archived hearing.
  }
// Run the archive lookup when the precedent page loads.
})();
