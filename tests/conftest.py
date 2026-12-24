import io
import re

import pytest
from werkzeug.security import generate_password_hash

from menged import create_app, db


@pytest.fixture
def app(tmp_path):
    return create_app(DATABASE=str(tmp_path / "t.db"), TESTING=True, PUBLIC_URL="http://localhost")


class Person:
    def __init__(self, app):
        self.c = app.test_client()

    def post(self, url, **data):
        self.c.get("/login")
        with self.c.session_transaction() as s:
            data["csrf"] = s.get("csrf", "")
        return self.c.post(url, data=data, follow_redirects=True)

    def get(self, url):
        return self.c.get(url, follow_redirects=True)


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
    p.post("/login", email="s@f.test", password="long-password")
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
    return p.post(f"/case/upload/{doc}", file=(io.BytesIO(data), name))


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
