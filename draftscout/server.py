"""HTTP server for C9 Draft Room (standard library only).

Run:  python3 -m draftscout.server --port 8000
"""
from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .engine import get_engine
from .report import render_report

STATIC = Path(__file__).resolve().parent / "static"


def _opt(qs: dict, key: str) -> str | None:
    v = qs.get(key, [""])[0].strip()
    return v or None


def _int(qs: dict, key: str) -> int | None:
    v = _opt(qs, key)
    try:
        return int(v) if v else None
    except ValueError:
        return None


class Handler(BaseHTTPRequestHandler):
    server_version = "C9DraftRoom/0.2"

    def log_message(self, fmt, *args):  # quieter logs
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path):
        if not path.is_file():
            self.send_error(404)
            return
        body = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") or "javascript" in ctype else ""))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        eng = get_engine()
        try:
            if url.path in ("/", "/index.html"):
                return self._file(STATIC / "index.html")
            if url.path == "/favicon.ico":
                return self._file(STATIC / "favicon.ico")
            if url.path in ("/report", "/report.html"):
                opp = _opt(qs, "opponent") or "Team Liquid"
                team = _opt(qs, "team") or "Cloud9"
                if not eng.resolve_team(opp):
                    return self._json({"error": f"unknown team: {opp}"}, 404)
                html = render_report(eng.scouting_report(opp, our_team=team, since=_opt(qs, "since"))).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html)
                return
            if url.path == "/api/report":
                opp = _opt(qs, "opponent")
                if not opp:
                    return self._json({"error": "opponent is required"}, 400)
                if not eng.resolve_team(opp):
                    return self._json({"error": f"unknown team: {opp}"}, 404)
                return self._json(eng.scouting_report(opp, our_team=_opt(qs, "team") or "Cloud9",
                                                     since=_opt(qs, "since")))
            if url.path == "/api/model":
                return self._json(eng.model.validation_summary())
            if url.path.startswith("/static/"):
                rel = url.path[len("/static/"):]
                target = (STATIC / rel).resolve()
                if STATIC.resolve() not in target.parents:
                    return self.send_error(403)
                return self._file(target)
            if url.path == "/api/meta":
                return self._json(eng.meta())
            if url.path == "/api/teams":
                return self._json(eng.teams(_opt(qs, "q") or "", limit=_int(qs, "limit") or 40, since=_opt(qs, "since")))
            if url.path == "/api/scout":
                team = _opt(qs, "team")
                if not team:
                    return self._json({"error": "team is required"}, 400)
                resolved = eng.resolve_team(team)
                if not resolved:
                    return self._json({"error": f"unknown team: {team}"}, 404)
                return self._json(eng.scout(resolved, since=_opt(qs, "since"), league=_opt(qs, "league"),
                                            patches=_int(qs, "patches")))
            if url.path == "/api/insights":
                opp = _opt(qs, "opponent")
                if not opp:
                    return self._json({"error": "opponent is required"}, 400)
                return self._json({"insights": eng.insights(opp, our_team=_opt(qs, "team") or "Cloud9",
                                                           since=_opt(qs, "since"))})
            if url.path == "/api/h2h":
                opp = _opt(qs, "opponent")
                if not opp:
                    return self._json({"error": "opponent is required"}, 400)
                return self._json(eng.head_to_head(_opt(qs, "team") or "Cloud9", opp, since=_opt(qs, "since")))
            if url.path == "/api/health":
                return self._json({"ok": True})
            return self.send_error(404)
        except Exception as exc:  # pragma: no cover - defensive
            return self._json({"error": str(exc)}, 500)

    def do_POST(self):
        url = urlparse(self.path)
        if url.path != "/api/draft":
            return self.send_error(404)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "invalid JSON"}, 400)
        if not payload.get("opponent"):
            return self._json({"error": "opponent is required"}, 400)
        eng = get_engine()
        try:
            res = eng.draft_state(
                opponent=payload["opponent"],
                our_side=payload.get("our_side", "blue"),
                game_number=int(payload.get("game_number", 1)),
                previous_games=payload.get("previous_games") or [],
                actions=payload.get("actions") or [],
                our_team=payload.get("our_team") or "Cloud9",
                since=payload.get("since") or None,
                fearless=bool(payload.get("fearless", True)),
            )
            return self._json(res)
        except Exception as exc:  # pragma: no cover
            return self._json({"error": str(exc)}, 500)


def main() -> None:
    ap = argparse.ArgumentParser(description="C9 Draft Room server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    get_engine()  # load data before serving
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"C9 Draft Room running at http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
