const HOST_NAME = "local_font_access_bridge";
const STORAGE_KEY = "originPermissions";
const LOCALE_KEY = "localeOverride";

let nativePort = null;
let pendingHostReq = null;
const hostQueue = [];
let nextStreamId = 1;

function decodeBase64ToBytes(b64) {
  const binary = atob(b64);
  const len = binary.length;
  const out = new Uint8Array(len);
  for (let i = 0; i < len; i++) {
    out[i] = binary.charCodeAt(i);
  }
  return out;
}

// Pending permission prompts keyed by origin: { resolvers: [], windowId }
const pendingPrompts = new Map();
// Session-only ("allow once") grants keyed by tabId -> Set<origin>
const sessionGrants = new Map();

function ensurePort() {
  if (nativePort) return nativePort;
  nativePort = browser.runtime.connectNative(HOST_NAME);
  nativePort.onMessage.addListener((msg) => {
    if (!pendingHostReq) return;
    const req = pendingHostReq;
    if (req.isStream) {
      if (!msg.ok) {
        pendingHostReq = null;
        req.resolve({ ok: false, error: msg.error || "Failed to stream font" });
        pumpHostQueue();
        return;
      }
      if (msg.data) {
        req.chunks.push(decodeBase64ToBytes(msg.data));
      }
      if (msg.eof) {
        pendingHostReq = null;
        req.resolve({ ok: true, chunks: req.chunks, size: msg.size || 0 });
        pumpHostQueue();
      }
      return;
    }
    pendingHostReq = null;
    req.resolve(msg);
    pumpHostQueue();
  });
  nativePort.onDisconnect.addListener((port) => {
    const err = port?.error?.message || browser.runtime.lastError?.message || "Native host disconnected";
    nativePort = null;
    if (pendingHostReq) {
      const req = pendingHostReq;
      pendingHostReq = null;
      req.reject(new Error(err));
    }
    while (hostQueue.length > 0) {
      hostQueue.shift().reject(new Error(err));
    }
  });
  return nativePort;
}

function pumpHostQueue() {
  if (pendingHostReq || hostQueue.length === 0) return;
  const next = hostQueue.shift();
  pendingHostReq = next;
  try {
    ensurePort().postMessage(next.payload);
  } catch (err) {
    pendingHostReq = null;
    next.reject(err);
    pumpHostQueue();
  }
}

function callNative(payload, isStream = false) {
  return new Promise((resolve, reject) => {
    hostQueue.push({ payload, isStream, chunks: isStream ? [] : null, resolve, reject });
    pumpHostQueue();
  });
}

async function getPermissions() {
  const res = await browser.storage.local.get(STORAGE_KEY);
  return res[STORAGE_KEY] || {};
}

async function getLocaleOverride() {
  const res = await browser.storage.local.get(LOCALE_KEY);
  return typeof res[LOCALE_KEY] === "string" ? res[LOCALE_KEY] : "";
}

async function setLocaleOverride(locale) {
  const clean = typeof locale === "string" ? locale.trim() : "";
  await browser.storage.local.set({ [LOCALE_KEY]: clean });
  return clean;
}

async function setOriginPermission(origin, decision) {
  const perms = await getPermissions();
  if (decision === "allow" || decision === "deny") {
    perms[origin] = decision;
  } else {
    delete perms[origin];
  }
  await browser.storage.local.set({ [STORAGE_KEY]: perms });
  return perms;
}

async function checkOrPromptPermission(origin, tabId) {
  const perms = await getPermissions();
  if (perms[origin] === "allow") return true;
  if (perms[origin] === "deny") return false;
  if (tabId != null && sessionGrants.get(tabId)?.has(origin)) return true;

  if (pendingPrompts.has(origin)) {
    return new Promise((resolve) => {
      pendingPrompts.get(origin).resolvers.push(resolve);
    });
  }

  return new Promise(async (resolve) => {
    const entry = { resolvers: [resolve], windowId: null };
    pendingPrompts.set(origin, entry);
    try {
      const win = await browser.windows.create({
        url: browser.runtime.getURL(
          `prompt.html?origin=${encodeURIComponent(origin)}&tabId=${tabId ?? ""}`
        ),
        type: "popup",
        width: 440,
        height: 230,
      });
      entry.windowId = win.id;
    } catch (_) {
      pendingPrompts.delete(origin);
      resolve(false);
    }
  });
}

browser.windows.onRemoved.addListener((winId) => {
  for (const [origin, entry] of pendingPrompts.entries()) {
    if (entry.windowId === winId) {
      pendingPrompts.delete(origin);
      entry.resolvers.forEach((r) => r(false));
    }
  }
});

browser.tabs.onRemoved.addListener((tabId) => {
  sessionGrants.delete(tabId);
});

browser.runtime.onMessage.addListener((msg, sender) => {
  if (!msg || typeof msg !== "object") return;

  // Permission prompt response
  if (msg.type === "LFA_PROMPT_DECISION") {
    const { origin, decision } = msg;
    const entry = pendingPrompts.get(origin);
    pendingPrompts.delete(origin);
    return (async () => {
      if (decision === "allow" || decision === "deny") {
        await setOriginPermission(origin, decision);
      }
      const allowed = decision === "allow" || decision === "once";
      if (decision === "once" && msg.tabId != null) {
        if (!sessionGrants.has(msg.tabId)) sessionGrants.set(msg.tabId, new Set());
        sessionGrants.get(msg.tabId).add(origin);
      }
      if (entry) {
        entry.resolvers.forEach((r) => r(allowed));
        if (entry.windowId != null) {
          browser.windows.remove(entry.windowId).catch(() => {});
        }
      }
      return { ok: true };
    })();
  }

  // Popup permission & settings management API
  if (msg.type === "LFA_GET_PERMISSIONS") {
    return Promise.all([getPermissions(), getLocaleOverride()]).then(
      ([permissions, localeOverride]) => ({ ok: true, permissions, localeOverride })
    );
  }
  if (msg.type === "LFA_SET_LOCALE_OVERRIDE") {
    return setLocaleOverride(msg.locale).then((localeOverride) => ({
      ok: true,
      localeOverride,
    }));
  }
  if (msg.type === "LFA_SET_PERMISSION") {
    return setOriginPermission(msg.origin, msg.decision).then((permissions) => ({
      ok: true,
      permissions,
    }));
  }

  // Content script requests from web pages
  if (msg.type === "LFA_QUERY_FONTS") {
    const origin = msg.origin;
    const tabId = sender.tab?.id ?? null;
    return (async () => {
      const allowed = await checkOrPromptPermission(origin, tabId);
      if (!allowed) {
        return {
          ok: false,
          denied: true,
          error: browser.i18n?.getMessage("errPermissionDenied") || "User denied local font access permission.",
        };
      }
      if (tabId != null) {
        if (!sessionGrants.has(tabId)) sessionGrants.set(tabId, new Set());
        sessionGrants.get(tabId).add(origin);
      }
      const override = await getLocaleOverride();
      const locale = override || browser.i18n?.getUILanguage?.() || "";
      return await callNative({ op: "list", locale });
    })();
  }

  if (msg.type === "LFA_STREAM_FONT") {
    const origin = msg.origin;
    const tabId = sender.tab?.id ?? null;
    return (async () => {
      const perms = await getPermissions();
      const allowed =
        perms[origin] === "allow" || (tabId != null && sessionGrants.get(tabId)?.has(origin));
      if (!allowed) {
        return {
          ok: false,
          denied: true,
          error: browser.i18n?.getMessage("errReadUnauthorized") || "Not authorized to read local font files.",
        };
      }
      const streamId = `s${nextStreamId++}`;
      return await callNative(
        {
          op: "stream",
          id: msg.id,
          streamId,
          chunkSize: 720 * 1024,
        },
        true
      );
    })();
  }

  if (msg.type === "LFA_READ_FONT_CHUNK") {
    const origin = msg.origin;
    const tabId = sender.tab?.id ?? null;
    return (async () => {
      const perms = await getPermissions();
      const allowed =
        perms[origin] === "allow" || (tabId != null && sessionGrants.get(tabId)?.has(origin));
      if (!allowed) {
        return {
          ok: false,
          denied: true,
          error: browser.i18n?.getMessage("errReadUnauthorized") || "Not authorized to read local font files.",
        };
      }
      return await callNative({
        op: "read",
        id: msg.id,
        offset: msg.offset || 0,
        chunkSize: msg.chunkSize || 512 * 1024,
      });
    })();
  }
});
