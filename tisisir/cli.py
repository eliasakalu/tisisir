"""flask --app tisisir <command>"""
import csv

import click
from werkzeug.security import generate_password_hash

from . import db, progress


def register(app):
    @app.cli.command("add-staff")
    @click.argument("email")
    @click.argument("name")
    @click.password_option()
    def add_staff(email, name, password):
        """Create a FaydaVerse reviewer account."""
        if len(password) < 10:
            raise click.ClickException("Use at least 10 characters.")
        db.do("INSERT INTO users(email,name,pw,role) VALUES(?,?,?,'staff')", email.lower(), name, generate_password_hash(password))
        click.echo("Added.")

    @app.cli.command("import-history")
    @click.argument("path", type=click.Path(exists=True))
    def import_history(path):
        """Load past stage durations from a CSV with the columns stage,days."""
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = [(r["stage"], float(r["days"])) for r in csv.DictReader(f)]
        bad = {s for s, _ in rows} - set(progress.LABELS)
        if bad or any(not 0 <= d < 1000 for _, d in rows):
            raise click.ClickException(f"Unknown stages {sorted(bad)} or impossible days. Use: {', '.join(progress.LABELS)}")
        for s, d in rows:
            db.do("INSERT INTO history(stage,days) VALUES(?,?)", s, d)
        click.echo(f"Loaded {len(rows)} records.")
