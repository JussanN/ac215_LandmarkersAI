"use strict";

(async () => {
  const container = document.getElementById("archive-content");
  try {
    const comparison = await DeskUI.api("/api/examples/walton");
    DeskPrecedents.render(container, comparison);
  } catch (error) {
    container.textContent = "Could not load the archived case. " + error.message;
  }
})();
