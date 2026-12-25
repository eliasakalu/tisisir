"""Optional: a language model may reword an answer in the user's language. Off by default.

The model never decides anything. It receives an answer the rules or the sourced entries have
already produced, and its wording is dropped unless every checkable detail survives.
Set TISISIR_LLM_URL (an OpenAI-compatible /chat/completions address), TISISIR_LLM_KEY and
TISISIR_LLM_MODEL to turn it on. The user's question is never sent, only the approved answer.
"""
import json
import os
import re
import urllib.request

_DETAIL = re.compile(r"https?://\S+|\b\w+_\w+\b|\b(?:RS256|HS256|S256|PKCE|JWT|JSON|OTP|iss|sub|aud|exp|iat|jti)\b|\d+")


def details(t):
    return {x.rstrip(".,;:)") for x in _DETAIL.findall(t)}


def enabled():
    return bool(os.environ.get("TISISIR_LLM_URL") and os.environ.get("TISISIR_LLM_MODEL"))


def faithful(source, text):
    """Same technical details, nothing added, and no wild change in length."""
    return bool(text) and details(source) == details(text) and 0.3 < len(text) / len(source) < 2.5


def reword(source, language):
    """Return (text, reworded). Falls back to the approved wording on any doubt or failure."""
    if not enabled() or language not in ("Amharic", "Afaan Oromo", "Tigrinya"):
        return source, False
    body = {"model": os.environ["TISISIR_LLM_MODEL"], "temperature": 0, "messages": [
        {"role": "system", "content": f"Translate into plain {language}. Keep every code, field name, number, address and "
         "acronym exactly as written, in Latin script. Add nothing and leave nothing out. Reply with the translation only."},
        {"role": "user", "content": source}]}
    req = urllib.request.Request(os.environ["TISISIR_LLM_URL"], json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("TISISIR_LLM_KEY", "")})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            text = json.load(r)["choices"][0]["message"]["content"].strip()
    except Exception:  # any provider fault must leave the approved answer standing
        return source, False
    return (text, True) if faithful(source, text) else (source, False)
