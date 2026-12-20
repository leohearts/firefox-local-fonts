// Inject the page-world polyfill before page scripts execute.
const script = document.createElement("script");
script.src = browser.runtime.getURL("inject.js");
(document.head || document.documentElement).appendChild(script);
script.onload = () => script.remove();

const REQ_EVENT = "__LFA_BRIDGE_REQ__";
const RES_EVENT = "__LFA_BRIDGE_RES__";

window.addEventListener("message", (event) => {
  if (
    event.source !== window ||
    event.origin !== window.location.origin ||
    !event.data ||
    event.data.channel !== REQ_EVENT
  ) {
    return;
  }
  const { id, action, payload } = event.data;
  const origin = window.location.origin;

  const forward =
    action === "query"
      ? { type: "LFA_QUERY_FONTS", origin }
      : action === "streamFont"
      ? { type: "LFA_STREAM_FONT", origin, ...payload }
      : null;

  if (!forward) return;

  browser.runtime
    .sendMessage(forward)
    .then((response) => {
      if (response && response.ok && Array.isArray(response.chunks)) {
        const buffers = response.chunks.map((c) => c.buffer);
        window.postMessage({ channel: RES_EVENT, id, response }, origin, buffers);
      } else {
        window.postMessage({ channel: RES_EVENT, id, response }, origin);
      }
    })
    .catch((err) => {
      window.postMessage(
        { channel: RES_EVENT, id, response: { ok: false, error: err?.message || String(err) } },
        origin
      );
    });
});
