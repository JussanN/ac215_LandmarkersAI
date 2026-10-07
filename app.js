const pages = [...document.querySelectorAll("[data-page]")];
const tabLinks = [...document.querySelectorAll(".navigation a")];
const projectStorageKey = "lpc-ui-project";

function showPage(pageName) {
  const selectedPage = pages.find((page) => page.dataset.page === pageName) ?? pages[0];

  for (const page of pages) {
    page.hidden = page !== selectedPage;
  }

  for (const link of tabLinks) {
    const isCurrent = link.hash === `#${selectedPage.dataset.page}`;
    link.classList.toggle("active", isCurrent);
    if (isCurrent) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  }
}

function updateProjectSummary(project) {
  const address = document.querySelector("#project-address");
  const districtHeading = document.querySelector("#project-district-heading");
  if (project.address && address) address.textContent = project.address;
  if (project.district && districtHeading) districtHeading.textContent = project.district;

  for (const [key, value] of Object.entries(project)) {
    for (const element of document.querySelectorAll(`[data-project="${key}"]`)) {
      element.textContent = value;
    }
  }
}

function readSavedProject() {
  try {
    return JSON.parse(localStorage.getItem(projectStorageKey) ?? "{}");
  } catch {
    return {};
  }
}

const savedProject = readSavedProject();
updateProjectSummary(savedProject);

for (const [key, value] of Object.entries(savedProject)) {
  for (const form of document.querySelectorAll(".edit-form")) {
    const field = form.elements.namedItem(key);
    if (field && "value" in field) field.value = value;
  }
}

function onLocationChange() {
  const pageName = window.location.hash.slice(1);
  showPage(["overview", "details", "cases", "rules", "chatbot"].includes(pageName) ? pageName : "overview");
}

window.addEventListener("hashchange", onLocationChange);
onLocationChange();

for (const form of document.querySelectorAll(".edit-form")) {
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const updates = Object.fromEntries(new FormData(form).entries());
    const project = { ...readSavedProject(), ...updates };
    localStorage.setItem(projectStorageKey, JSON.stringify(project));
    updateProjectSummary(project);
    form.querySelector(".form-status").textContent = "Changes saved in this browser.";
  });
}

function sendChatMessage(message) {
  const reply = document.querySelector("#chat-reply");
  reply.textContent = `This preview is not connected to an LPC assistant yet. Your question was: “${message}”`;
  reply.hidden = false;
}

document.querySelector("#chat-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const question = document.querySelector("#chat-question");
  const message = question.value.trim();
  if (!message) return;
  sendChatMessage(message);
});

for (const button of document.querySelectorAll("[data-chat-question]")) {
  button.addEventListener("click", () => {
    const question = document.querySelector("#chat-question");
    question.value = button.dataset.chatQuestion;
    question.focus();
  });
}

for (const button of document.querySelectorAll("#overview-page [data-question]")) {
  button.addEventListener("click", () => {
    window.location.hash = "chatbot";
    const question = document.querySelector("#chat-question");
    question.value = button.dataset.question;
    question.focus();
  });
}
