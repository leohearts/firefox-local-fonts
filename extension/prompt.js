function t(key, fallback = "") {
  return browser.i18n?.getMessage(key) || fallback || key;
}

document.querySelectorAll("[data-i18n]").forEach((el) => {
  const msg = t(el.dataset.i18n, el.textContent);
  if (el.tagName === "TITLE") {
    document.title = msg;
  } else {
    el.textContent = msg;
  }
});

const params = new URLSearchParams(location.search);
const origin = params.get("origin") || "";
const rawTabId = params.get("tabId");
const tabId = rawTabId ? Number(rawTabId) : null;
document.getElementById("originBox").textContent = origin;

async function decide(decision) {
  await browser.runtime.sendMessage({
    type: "LFA_PROMPT_DECISION",
    origin,
    tabId,
    decision,
  });
  window.close();
}

document.getElementById("btnAllow").addEventListener("click", () => decide("allow"));
document.getElementById("btnOnce").addEventListener("click", () => decide("once"));
document.getElementById("btnDeny").addEventListener("click", () => decide("deny"));
