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

let currentOrigin = "";

async function refresh() {
  const res = await browser.runtime.sendMessage({ type: "LFA_GET_PERMISSIONS" });
  const perms = res?.permissions || {};
  const localeSel = document.getElementById("localeSelect");
  if (localeSel) {
    localeSel.value = res?.localeOverride || "";
  }

  if (currentOrigin) {
    document.getElementById("currentCard").style.display = "block";
    document.getElementById("currentOrigin").textContent = currentOrigin;
    const state = perms[currentOrigin];
    document.getElementById("curAllow").className = state === "allow" ? "active-allow" : "";
    document.getElementById("curDeny").className = state === "deny" ? "active-deny" : "";
  }

  const list = document.getElementById("permList");
  list.innerHTML = "";
  const entries = Object.entries(perms).sort((a, b) => a[0].localeCompare(b[0]));
  if (entries.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = t("emptyPermissions", "No saved site permissions yet.");
    list.appendChild(empty);
    return;
  }

  for (const [origin, decision] of entries) {
    const row = document.createElement("div");
    row.className = "item";

    const label = document.createElement("span");
    label.className = "item-origin";
    label.title = origin;
    label.textContent = origin;

    const badge = document.createElement("span");
    badge.className = `badge ${decision}`;
    badge.textContent =
      decision === "allow" ? t("statusAllow", "Allowed") : t("statusDeny", "Denied");

    const toggleBtn = document.createElement("button");
    toggleBtn.textContent =
      decision === "allow"
        ? t("actionSwitchToDeny", "Deny")
        : t("actionSwitchToAllow", "Allow");
    toggleBtn.addEventListener("click", async () => {
      await browser.runtime.sendMessage({
        type: "LFA_SET_PERMISSION",
        origin,
        decision: decision === "allow" ? "deny" : "allow",
      });
      refresh();
    });

    const delBtn = document.createElement("button");
    delBtn.textContent = "×";
    delBtn.title = t("tooltipRemoveSite", "Remove permission for this site");
    delBtn.addEventListener("click", async () => {
      await browser.runtime.sendMessage({
        type: "LFA_SET_PERMISSION",
        origin,
        decision: null,
      });
      refresh();
    });

    row.append(label, badge, toggleBtn, delBtn);
    list.appendChild(row);
  }
}

document.getElementById("curAllow").addEventListener("click", async () => {
  if (!currentOrigin) return;
  await browser.runtime.sendMessage({
    type: "LFA_SET_PERMISSION",
    origin: currentOrigin,
    decision: "allow",
  });
  refresh();
});
document.getElementById("curDeny").addEventListener("click", async () => {
  if (!currentOrigin) return;
  await browser.runtime.sendMessage({
    type: "LFA_SET_PERMISSION",
    origin: currentOrigin,
    decision: "deny",
  });
  refresh();
});
document.getElementById("curClear").addEventListener("click", async () => {
  if (!currentOrigin) return;
  await browser.runtime.sendMessage({
    type: "LFA_SET_PERMISSION",
    origin: currentOrigin,
    decision: null,
  });
  refresh();
});

document.getElementById("localeSelect").addEventListener("change", async (e) => {
  await browser.runtime.sendMessage({
    type: "LFA_SET_LOCALE_OVERRIDE",
    locale: e.target.value,
  });
});

browser.tabs
  .query({ active: true, currentWindow: true })
  .then((tabs) => {
    const url = tabs[0]?.url || "";
    if (/^https?:\/\//i.test(url)) {
      currentOrigin = new URL(url).origin;
    }
    refresh();
  })
  .catch(() => refresh());
