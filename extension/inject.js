(() => {
  if (typeof window.queryLocalFonts === "function") return;

  const REQ_EVENT = "__LFA_BRIDGE_REQ__";
  const RES_EVENT = "__LFA_BRIDGE_RES__";
  let nextId = 1;
  const pending = new Map();

  window.addEventListener("message", (event) => {
    if (
      event.source !== window ||
      event.origin !== window.location.origin ||
      !event.data ||
      event.data.channel !== RES_EVENT
    ) {
      return;
    }
    const { id, response } = event.data;
    const entry = pending.get(id);
    if (!entry) return;
    pending.delete(id);
    entry.resolve(response);
  });

  function requestBridge(action, payload = {}) {
    return new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      window.postMessage({ channel: REQ_EVENT, id, action, payload }, window.location.origin);
    });
  }

  async function fetchFontBlob(fontId) {
    const chunks = [];
    let offset = 0;
    while (true) {
      const res = await requestBridge("readChunk", { id: fontId, offset, chunkSize: 512 * 1024 });
      if (!res || !res.ok) {
        throw new DOMException(res?.error || "Failed to read font blob", "NotReadableError");
      }
      const binary = atob(res.data);
      const arr = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) arr[i] = binary.charCodeAt(i);
      chunks.push(arr);
      if (res.eof) break;
      offset = res.nextOffset;
    }
    return new Blob(chunks, { type: "font/sfnt" });
  }

  window.queryLocalFonts = async function queryLocalFonts(options = {}) {
    const res = await requestBridge("query", {});
    if (!res || !res.ok) {
      const name = res?.denied ? "NotAllowedError" : "OperationError";
      throw new DOMException(res?.error || "Local Font Access failed", name);
    }
    let fonts = res.fonts || [];
    if (options && Array.isArray(options.postscriptNames)) {
      const allowSet = new Set(options.postscriptNames);
      fonts = fonts.filter((f) => allowSet.has(f.postscriptName));
    }
    return fonts.map((f) => ({
      family: f.family,
      fullName: f.fullName,
      postscriptName: f.postscriptName,
      style: f.style,
      blob: () => fetchFontBlob(f.id),
    }));
  };
})();
