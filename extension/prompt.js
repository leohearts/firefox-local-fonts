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
