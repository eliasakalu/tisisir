"""Entry point for Vercel and for `python app.py` on your own computer."""
from tisisir import create_app

app = create_app()

if __name__ == "__main__":
    app.run(port=8000)
