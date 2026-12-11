"""CitizenOps app: standard library HTTP server, React front end without a build step."""

from __future__ import annotations

import json
import mimetypes
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from citizenops import i18n
from citizenops.assets import ADAPTERS

from . import config, pipeline, roles
from .store import STORE

mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("text/javascript", ".js")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stdout.write(f"{self.command} {self.path.split('?')[0]}\n")

    def _send(self, code, body: bytes, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _login(self):
        return self.headers.get("X-Forwarded-Email") or config.persona("analyst")["email"]

    def _email(self):
        if config.ROLES.demo_personas and self._role() == "techlead":
            return config.persona("techlead")["email"]
        return self._login()

    def _role(self):
        if config.ROLES.demo_personas:
            return "techlead" if self.headers.get("X-Role") == "techlead" else "analyst"
        return "techlead" if roles.is_tech_lead(self._login(), self.headers.get("X-Forwarded-Access-Token")) else "analyst"

    def _can_admin(self):
        if config.ROLES.demo_personas:
            return self._role() == "techlead"
        return roles.is_admin(self._login(), self.headers.get("X-Forwarded-Access-Token"))

    def _techlead(self):
        if self._role() != "techlead":
            raise PermissionError("ui.err.techlead_only")

    def _admin(self):
        if not (self._role() == "techlead" or self._can_admin()):
            raise PermissionError("ui.err.techlead_only")

    def do_GET(self):
        self._go("GET")

    def do_POST(self):
        self._go("POST")

    def _go(self, method):
        url = urlparse(self.path)
        try:
            if url.path.startswith("/api/"):
                return self._api(method, url.path, {k: v[0] for k, v in parse_qs(url.query).items()})
            rel = "index.html" if url.path in ("", "/") else url.path.lstrip("/")
            target = (config.WEB / rel).resolve()
            if config.WEB.resolve() not in target.parents or not target.is_file():
                target = config.WEB / "index.html"
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))
        except KeyError as exc:
            self._json({"error": f"Not found: {exc}"}, 404)
        except PermissionError as exc:
            self._json({"error": str(exc)}, 403)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._json({"error": f"Internal error: {exc}"}, 500)

    def _api(self, method, path, qs):
        GET, POST = method == "GET", method == "POST"
        m = lambda pat: re.fullmatch(pat, path)  # noqa: E731
        token = self.headers.get("X-Forwarded-Access-Token")
        s = config.SETTINGS
        if path == "/api/me" and GET:
            return self._json({
                "email": self._email(), "name": pipeline.name_of(self._email()), "role": self._role(),
                "can_admin": self._can_admin(), "demo_personas": config.ROLES.demo_personas,
                "analyst": config.persona("analyst"), "techlead": config.persona("techlead"),
                "company": s.company, "areas": config.AREAS, "steps": pipeline.STEPS, "types": list(ADAPTERS),
                "languages": list(i18n.LANGS), "language": s.language, "host": pipeline.host(), "catalog": s.catalog,
                "envs": {k: {"catalog": e.catalog, "schema": e.schema, "folder": e.folder} for k, e in s.environments.items()},
                **pipeline.orchestration_info()})
        g = m(r"/api/i18n/(\w+)")
        if g and GET:
            return self._json(i18n.catalog(g.group(1)))
        if path == "/api/assets" and GET:
            t = qs.get("type", "metric_view")
            if t not in ADAPTERS:
                raise ValueError("ui.err.type")
            if qs.get("refresh"):
                STORE.forget(f"dev:{t}")
            return self._json(pipeline.list_assets(token, t))
        if path == "/api/promote" and POST:
            b = self._body()
            if b.get("type") not in ADAPTERS or not b.get("ref") or not b.get("name"):
                raise ValueError("ui.err.type")
            p = pipeline.new_promotion(b["type"], b["ref"], b["name"], self._email(), token, b.get("area") or config.AREAS[0])
            return self._json(pipeline.summary(p), 202)
        if path == "/api/check" and POST:
            b = self._body()
            if b.get("type") not in ADAPTERS or not b.get("ref"):
                raise ValueError("ui.err.type")
            return self._json(pipeline.start_check(b["type"], b["ref"], token), 202)
        if path == "/api/check" and GET:
            return self._json(pipeline.CHECKS.get(qs.get("ref", "")) or {"status": "none"})
        if path == "/api/fix" and POST:
            return self._json(pipeline.start_fix(self._body().get("ref", ""), self._email()), 202)
        if path == "/api/fix" and GET:
            f = pipeline.get_fix(qs.get("ref", "")) or {"status": "none"}
            return self._json({k: v for k, v in f.items() if k != "previous"})
        if path == "/api/fix/apply" and POST:
            f = pipeline.apply_fix(self._body().get("ref", ""), self._email(), token)
            return self._json({k: v for k, v in f.items() if k != "previous"})
        if path == "/api/fix/undo" and POST:
            f = pipeline.undo_fix(self._body().get("ref", ""), self._email(), token)
            return self._json({k: v for k, v in f.items() if k != "previous"})
        if path == "/api/promotions" and GET:
            scope = qs.get("scope", "all")
            ps = STORE.all()
            if scope == "pending":
                ps = [p for p in ps if p["status"] == "AWAITING_APPROVAL"]
            elif scope == "decided":
                ps = [p for p in ps if p.get("approval")]
            if qs.get("type"):
                ps = [p for p in ps if p["asset_type"] == qs["type"]]
            return self._json({"promotions": [pipeline.summary(p) for p in ps]})
        g = m(r"/api/promotions/(\w+)")
        if g and GET:
            return self._json(STORE.get(g.group(1)))
        g = m(r"/api/promotions/(\w+)/decide")
        if g and POST:
            self._techlead()
            b = self._body()
            return self._json(pipeline.summary(pipeline.decide(g.group(1), b.get("decision", "approve"), b.get("comment", ""), self._email())))
        if path == "/api/registry" and GET:
            return self._json({"assets": pipeline.registry()})
        if path == "/api/overview" and GET:
            return self._json(pipeline.overview())
        if path == "/api/deploys" and GET:
            return self._json(pipeline.deploys())
        if path == "/api/rules" and GET:
            return self._json({"rules": pipeline.rules(), "can_edit": self._role() == "techlead" or self._can_admin()})
        if path == "/api/rules" and POST:
            self._admin()
            return self._json(pipeline.save_rule(self._body(), self._email()))
        if path == "/api/rules/delete" and POST:
            self._admin()
            b = self._body()
            pipeline.delete_rule(b.get("asset_type"), b.get("id"))
            return self._json({"ok": True})
        if path == "/api/settings" and POST:
            self._admin()
            pipeline.set_orchestrator(self._body().get("orchestrator", ""), self._email())
            return self._json(pipeline.orchestration_info())
        raise KeyError(path)


def main():
    pipeline.init()
    threading.Thread(target=pipeline.warm, daemon=True).start()
    print(f"CitizenOps on port {config.PORT}")
    ThreadingHTTPServer(("0.0.0.0", config.PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
