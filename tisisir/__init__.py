import os
import secrets
import tempfile
from pathlib import Path

from flask import Flask, g, request, send_file, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db

ROOT = Path(__file__).parent.parent


def _settings(env):
    """Work out where we are running. On Vercel everything comes from its own variables."""
    hosted = bool(env.get("VERCEL"))
    url = env.get("TISISIR_URL")
    if not url and hosted:
        host = env.get("VERCEL_PROJECT_PRODUCTION_URL") if env.get("VERCEL_ENV") == "production" else env.get("VERCEL_URL")
        url = f"https://{host}" if host else None
    database = env.get("DATABASE_URL") or env.get("POSTGRES_URL") or env.get("TISISIR_DB")
    ready = bool(database) or not hosted
    if not database:
        # Vercel keeps no files between requests. The public pages still work; accounts are switched off.
        database = os.path.join(tempfile.gettempdir(), "tisisir.db") if hosted else "data/tisisir.db"
    return hosted, url or "http://localhost:8000", database, ready


def create_app(**over):
    app = Flask(__name__, static_folder=None)
    env = os.environ
    hosted, url, database, ready = _settings(env)
    app.config.update(DATABASE=database, DATABASE_READY=ready, PUBLIC_URL=url, SITE=str(ROOT / "public"),
                      MAX_CONTENT_LENGTH=int(4.4 * 1024 * 1024), SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax", PERMANENT_SESSION_LIFETIME=8 * 3600)
    app.config.update(over)
    app.config["PUBLIC_URL"] = app.config["PUBLIC_URL"].rstrip("/")
    app.config["SESSION_COOKIE_SECURE"] = app.config["PUBLIC_URL"].startswith("https://")
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    if hosted or env.get("TISISIR_BEHIND_PROXY") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    db.init(app.config["DATABASE"])
    with app.app_context():
        app.secret_key = env.get("TISISIR_SECRET") or db.setting("secret", lambda: secrets.token_hex(32))
        g.pop("db").close() if "db" in g else None

    from . import api, sandbox
    app.register_blueprint(sandbox.bp)
    app.register_blueprint(api.bp)

    @app.teardown_appcontext
    def close(_):
        c = g.pop("db", None)
        if c is not None:
            c.close()

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("X-Frame-Options", "DENY")
        r.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/sandbox/"):
            r.headers.setdefault("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        elif request.path.startswith("/api/"):
            r.headers.setdefault("Cache-Control", "no-store")
        return r

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def site(path):
        """The built website. On Vercel the CDN answers for real files before this runs."""
        root = app.config["SITE"]
        if path and (Path(root) / path).is_file():
            r = send_from_directory(root, path)
            if path.startswith("_app/immutable/"):
                r.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return r
        if path.startswith("_app/"):
            return "Not found", 404
        # A copy lives inside the package, because Vercel may leave public/ out of the function.
        return send_file(Path(__file__).parent / "site.html", max_age=0)

    from . import cli
    cli.register(app)
    return app



