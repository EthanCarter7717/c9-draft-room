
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
