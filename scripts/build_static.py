"""Build a browser-only version of C9 Draft Room for static hosting.

Usage: python3 scripts/build_static.py [--output docs]
The generated site runs the same Python engine in the browser with Pyodide.
"""
from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/"

BRIDGE = r'''
import io, json
from draftscout.server import Handler
from draftscout.engine import get_engine

get_engine()

def dispatch(method, path, body):
    h = object.__new__(Handler)
    h.path = path
    data = (body or "").encode("utf-8")
    h.headers = {"Content-Length": str(len(data))}
    h.rfile = io.BytesIO(data)
    h.wfile = io.BytesIO()
    h.status = 200
    h.ctype = "text/plain"
    def send_response(code, message=None):
        h.status = code
    def send_header(key, value):
        if key.lower() == "content-type":
            h.ctype = value
    def end_headers():
        pass
    def send_error(code, message=None, explain=None):
        h.status = code
        h.wfile.write(json.dumps({"error": message or str(code)}).encode())
    h.send_response = send_response
    h.send_header = send_header
    h.end_headers = end_headers
    h.send_error = send_error
    if method == "POST":
        h.do_POST()
    else:
        h.do_GET()
    return json.dumps({"status": h.status, "type": h.ctype,
                       "body": h.wfile.getvalue().decode("utf-8")})
'''

WORKER = r'''
const RT = "__PYODIDE__";
let ready;
async function init() {
  importScripts(RT + "pyodide.js");
  const py = await loadPyodide({indexURL: RT});
  const r = await fetch("app.zip");
  if (!r.ok) throw new Error("Could not load application data: " + r.status);
  py.unpackArchive(new Uint8Array(await r.arrayBuffer()), "zip", {extractDir: "/app"});
  await py.runPythonAsync("import sys\nsys.path.insert(0, '/app')\n" + await (await fetch("bridge.py")).text());
  return py.globals.get("dispatch");
}
ready = init();
self.onmessage = async (e) => {
  const {id, method, path, body} = e.data;
  try {
    const dispatch = await ready;
    const result = dispatch(method, path, body || "");
    self.postMessage({id, result});
  } catch (err) {
    self.postMessage({id, error: String(err && err.message || err)});
  }
};
'''.replace("__PYODIDE__", PYODIDE)

CLIENT = r'''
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
'''


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one occurrence of {old!r}")
    return text.replace(old, new)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs")
    args = parser.parse_args()
    out = args.output.resolve()
    if out == ROOT or ROOT.is_relative_to(out):
        parser.error("Output directory must not contain the project root")
    out.mkdir(parents=True, exist_ok=True)
    static = out / "static"
    static.mkdir(exist_ok=True)
    src = ROOT / "draftscout" / "static"

    with zipfile.ZipFile(out / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        files = list(sorted((ROOT / "draftscout").glob("*.py")))
        files += [ROOT / "data" / "games.json.gz", ROOT / "data" / "win_model.json"]
        for p in files:
            info = zipfile.ZipInfo(p.relative_to(ROOT).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())

    html = (src / "index.html").read_text(encoding="utf-8")
    html = replace_once(html, 'href="/static/favicon.svg"', 'href="static/favicon.svg"')
    html = replace_once(html, 'href="/static/favicon.ico"', 'href="static/favicon.ico"')
    html = replace_once(html, 'href="/static/style.css"', 'href="static/style.css"')
    html = replace_once(html, 'href="/report?', 'href="report.html?')
    html = replace_once(html, '<script src="/static/app.js"></script>',
                        '<script src="static/browser-runtime.js"></script>\n<script src="static/app.js"></script>')
    (out / "index.html").write_text(html, encoding="utf-8")
    for name in ("style.css", "app.js", "favicon.svg", "favicon.ico"):
        shutil.copyfile(src / name, static / name)
    shutil.copyfile(src / "favicon.ico", out / "favicon.ico")
    (static / "browser-runtime.js").write_text(CLIENT, encoding="utf-8")
    (out / "worker.js").write_text(WORKER, encoding="utf-8")
    (out / "bridge.py").write_text(BRIDGE, encoding="utf-8")
    (out / "report.html").write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<link rel="icon" type="image/svg+xml" href="static/favicon.svg"><title>C9 Draft Room · Pre-match report</title></head><body>'
        '<script src="static/browser-runtime.js"></script></body></html>',
        encoding="utf-8",
    )
    (out / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copyfile(ROOT / "LICENSE", out / "LICENSE.txt")
    (out / "DATA_ATTRIBUTION.txt").write_text(
        "Game data derived from GPTilt lol-esports-matches (Leaguepedia), CC BY-SA 3.0.\n"
        "https://huggingface.co/datasets/gptilt/lol-esports-matches\n",
        encoding="utf-8",
    )
    print(f"Built static demo in {out}")


if __name__ == "__main__":
    main()
