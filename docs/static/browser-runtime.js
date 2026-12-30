
(function () {
  const nativeFetch = window.fetch.bind(window);
  const worker = new Worker("worker.js");
  let next = 0;
  const pending = new Map();
  function status(message, error) {
    let el = document.getElementById("static-status");
    if (!el && document.body) {
      el = document.createElement("div");
      el.id = "static-status";
      el.setAttribute("role", "status");
      el.style.cssText = "position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:9999;background:#111827;color:white;padding:12px 18px;border-radius:8px;font:14px system-ui;box-shadow:0 4px 20px #0005;max-width:90vw";
      document.body.appendChild(el);
    }
    if (el) {
      el.textContent = message || "";
      el.style.display = message ? "block" : "none";
      if (error) el.style.background = "#991b1b";
    }
  }
  worker.onmessage = (e) => {
    const p = pending.get(e.data.id);
    if (!p) return;
    pending.delete(e.data.id);
    if (e.data.error) {
      status("The demo could not load. Please reload the page. " + e.data.error, true);
      p.reject(new Error(e.data.error));
    } else {
      status("");
      p.resolve(JSON.parse(e.data.result));
    }
  };
  worker.onerror = (e) => {
    const err = new Error(e.message || "Could not start the browser demo");
    status("The demo could not load. Please reload the page.", true);
    for (const p of pending.values()) p.reject(err);
    pending.clear();
  };
  function request(path, opts) {
    return new Promise((resolve, reject) => {
      const id = ++next;
      pending.set(id, {resolve, reject});
      worker.postMessage({id, method: (opts && opts.method || "GET").toUpperCase(),
                          path, body: opts && opts.body || ""});
    });
  }
  window.fetch = async function (input, opts) {
    if (typeof input === "string" && (input.startsWith("/api/") || input.startsWith("/report"))) {
      const r = await request(input, opts);
      return new Response(r.body, {status: r.status, headers: {"Content-Type": r.type}});
    }
    return nativeFetch(input, opts);
  };
  document.addEventListener("DOMContentLoaded", () => {
    const link = document.getElementById("reportLink");
    if (link) {
      const map = () => {
        const h = link.getAttribute("href") || "";
        if (h === "/report" || h.startsWith("/report?")) {
          link.setAttribute("href", "report.html" + h.slice("/report".length));
        }
      };
      new MutationObserver(map).observe(link, {attributes: true, attributeFilter: ["href"]});
      map();
    }
    status(location.pathname.endsWith("/report.html") ? "Preparing scouting report…" : "Loading C9 Draft Room and professional match data…");
    if (location.pathname.endsWith("/report.html")) {
      request("/report" + location.search).then(async (r) => {
        if (r.status !== 200) throw new Error(JSON.parse(r.body).error || "Could not create report");
        const doc = new DOMParser().parseFromString(r.body, "text/html");
        for (const a of doc.querySelectorAll('a[href]')) {
          const h = a.getAttribute("href");
          if (h === "/" || h.startsWith("/?")) a.setAttribute("href", "index.html" + h.slice(1));
        }
        document.title = doc.title;
        for (const s of doc.head.querySelectorAll("style, link")) document.head.appendChild(s);
        document.body.replaceWith(doc.body);
      }).catch((e) => status(e.message, true));
    }
  });
})();
