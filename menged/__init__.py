import os
import secrets
from datetime import datetime, timezone

from flask import Flask, abort, g, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db, knowledge


def create_app(**over):
    app = Flask(__name__)
    env = os.environ
    app.config.update(DATABASE=env.get("MENGED_DB", "data/menged.db"), PUBLIC_URL=env.get("MENGED_URL", "http://localhost:8000"),
                      MAX_CONTENT_LENGTH=6 * 1024 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      PERMANENT_SESSION_LIFETIME=8 * 3600)
    app.config.update(over)
    app.config["PUBLIC_URL"] = app.config["PUBLIC_URL"].rstrip("/")
    app.config["SESSION_COOKIE_SECURE"] = app.config["PUBLIC_URL"].startswith("https://")
    if env.get("MENGED_BEHIND_PROXY") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    db.init(app.config["DATABASE"])
    with app.app_context():
        app.secret_key = env.get("MENGED_SECRET") or db.setting("secret", lambda: secrets.token_hex(32))

    from . import sandbox, web
    app.register_blueprint(sandbox.bp)
    app.register_blueprint(web.bp)

    @app.teardown_appcontext
    def close(_):
        c = g.pop("db", None)
        if c is not None:
            c.close()

    @app.before_request
    def guard():
        g.user = db.one("SELECT * FROM users WHERE id=?", session["uid"]) if "uid" in session else None
        # The test service is called by other servers, so it has no session to protect.
        if request.method == "POST" and not request.path.startswith("/sandbox/"):
            if not secrets.compare_digest(session.get("csrf", "-"), request.form.get("csrf", "")):
                abort(400, "This page has expired. Go back, reload it and try again.")

    @app.after_request
    def headers(r):
        r.headers.setdefault("X-Content-Type-Options", "nosniff")
        r.headers.setdefault("Referrer-Policy", "same-origin")
        # form-action is left out: browsers apply it to redirects too, and the test sign-in
        # has to send people back to the institution's own site.
        r.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; object-src 'none'; "
                             "base-uri 'none'; frame-ancestors 'none'")
        if g.get("user"):
            r.headers["Cache-Control"] = "no-store"
        return r

    def csrf():
        return session.setdefault("csrf", secrets.token_urlsafe(24))

    app.jinja_env.globals.update(csrf=csrf, user=lambda: g.get("user"), sources=knowledge.SOURCES)
    app.jinja_env.filters["day"] = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%-d %b %Y")
    app.jinja_env.filters["ago"] = ago

    for code in (400, 403, 404, 413, 429):
        app.register_error_handler(code, lambda e: (web.error_page(e), e.code))

    from . import cli
    cli.register(app)
    return app


def ago(t):
    s = max(0, db.now() - t)
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = int(s // size)
            return f"{n} {name}{'s' if n > 1 else ''} ago"
    return "just now"
