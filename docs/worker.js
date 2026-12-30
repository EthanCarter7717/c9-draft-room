
const RT = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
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
