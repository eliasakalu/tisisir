import io
import os

import pytest
from werkzeug.security import generate_password_hash

from tisisir import create_app, db

PG = os.environ.get("TEST_DATABASE_URL")


def new_database(tmp_path):
    """A clean database for each test: Postgres when TEST_DATABASE_URL is set, otherwise SQLite."""
    if not PG:
        return str(tmp_path / "t.db")
    c = db.connect(PG)
    c.execute("DROP SCHEMA public CASCADE")
    c.execute("CREATE SCHEMA public")
    c.commit()
    c.close()
    return PG


@pytest.fixture
def app(tmp_path):
    return create_app(DATABASE=new_database(tmp_path), TESTING=True, PUBLIC_URL="http://localhost")


class Person:
    def __init__(self, app):
        self.c = app.test_client()

    def headers(self):
        return {"X-CSRF-Token": self.c.get("/api/session").json["csrf"]}

    def post(self, url, **data):
        return self.c.post("/api" + url, json=data, headers=self.headers())

    def get(self, url):
        return self.c.get("/api" + url)


@pytest.fixture
def make(app):
    def _make(name="Abay Test Bank", kind="bank", email="dev@bank.test"):
        p = Person(app)
        r = p.post("/register", name=name, kind=kind, person="Dev", email=email, password="long-password")
        assert r.status_code == 200, r.text
        with app.app_context():
            p.case_id = db.one("SELECT case_id FROM users WHERE email=?", email)["case_id"]
            p.client_id = db.one("SELECT client_id FROM clients WHERE case_id=? AND sim=0", p.case_id)["client_id"]
        return p
    return _make


@pytest.fixture
def staff(app):
    with app.app_context():
        db.do("INSERT INTO users(email,name,pw,role) VALUES('s@f.test','Reviewer',?,'staff')", generate_password_hash("long-password"))
    p = Person(app)
    assert p.post("/login", email="s@f.test", password="long-password").status_code == 200
    return p


def pdf(*lines):
    from reportlab.pdfgen import canvas
    b = io.BytesIO()
    c = canvas.Canvas(b)
    for i, x in enumerate(lines):
        c.drawString(60, 780 - 20 * i, x)
    c.save()
    return b.getvalue()


def upload(p, doc, data, name="file.pdf"):
    return p.c.post(f"/api/documents/{doc}", data={"file": (io.BytesIO(data), name)}, headers=p.headers())
