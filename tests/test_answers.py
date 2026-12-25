from tisisir import knowledge, llm


def test_answers_name_a_source_and_unknowns_are_refused(app):
    with app.app_context():
        a = knowledge.answer("What does invalid_assertion mean?")
        assert a["id"] == "invalid_assertion" and a["url"]
        assert knowledge.answer("Who won the football match yesterday?") is None
        assert knowledge.answer("???") is None


def test_every_entry_has_a_known_source():
    for e in knowledge._KB["entries"]:
        assert e["source"] in knowledge.SOURCES, e["id"]


def test_rewording_is_dropped_when_a_detail_changes():
    s = "Set exp to 300 seconds and sign with RS256."
    assert llm.faithful(s, "exp ወደ 300 ሰከንድ ያድርጉ፤ በ RS256 ይፈርሙ።")
    assert not llm.faithful(s, "exp ወደ 3000 ሰከንድ ያድርጉ፤ በ RS256 ይፈርሙ።")
    assert not llm.faithful(s, "ወደ 300 ሰከንድ ያድርጉ፤ በ HS256 ይፈርሙ።")


def test_model_failure_keeps_the_approved_answer(monkeypatch):
    monkeypatch.setenv("TISISIR_LLM_URL", "http://127.0.0.1:9/none")
    monkeypatch.setenv("TISISIR_LLM_MODEL", "x")
    assert llm.reword("Use RS256.", "Amharic") == ("Use RS256.", False)
