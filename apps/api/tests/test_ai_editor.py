"""The AI editor for protocols (MEET06): it may reword, never invent. Gemini is replaced by a fake."""

import io
import json
import urllib.error
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.meetings import ai_editor
from tests.test_meetings import b, plan  # noqa: F401  (the same building, manager and owner)


@pytest.fixture
def gemini(monkeypatch):
    """A fake Gemini. `reply` maps each text to its "reworded" form; `sent` keeps what went out."""
    state = SimpleNamespace(reply=lambda text: text, sent=[])

    def fake(key, model, items):
        state.sent.extend(items)
        return [{"id": item["id"], "text": state.reply(item["text"])} for item in items]

    real = ai_editor.get_settings()
    monkeypatch.setattr(
        ai_editor,
        "get_settings",
        lambda: SimpleNamespace(gemini_api_key=SecretStr("test-key"), gemini_model=real.gemini_model),
    )
    monkeypatch.setattr(ai_editor, "_ask_gemini", fake)
    return state


def draft(meeting, *, summary, proposal=None, voted=False):
    roof, budget, cameras = (item["id"] for item in meeting["agenda"])
    first = {
        "agendaItemId": roof,
        "discussed": True,
        "summary": summary,
        "proposal": proposal,
        "voted": voted,
        "votesFor": 4 if voted else None,
        "votesAgainst": 1 if voted else None,
        "votesAbstain": 0 if voted else None,
        "result": "ACCEPTED" if voted else "NO_DECISION",
    }
    rest = [{"agendaItemId": i, "discussed": False, "result": "NO_DECISION"} for i in (budget, cameras)]
    return {
        "chair": "Мария Иванова",
        "secretary": "Георги Петров",
        "present": 12,
        "representedUnits": 5,
        "proxies": False,
        "items": [first, *rest],
    }


def ask(client, b, meeting, body):  # noqa: F811
    return client.post(
        f"/api/meetings/{meeting['id']}/protocol/ai-suggestions", headers=b["manager"], json=body
    )


def test_names_never_leave_and_come_back_unchanged(client, b, gemini):  # noqa: F811
    meeting = plan(client, b).json()
    gemini.reply = lambda text: text.replace("вика техник", "ще покани техник")
    body = draft(meeting, summary="георги петров каза, че Мария вика техник до петък")
    result = ask(client, b, meeting, body).json()

    sent = " ".join(item["text"] for item in gemini.sent)
    assert "Георги" not in sent and "георги" not in sent and "Мария" not in sent
    assert "⟦" in sent
    [suggestion] = result["suggestions"]
    assert suggestion["suggestion"] == "Георги Петров каза, че Мария ще покани техник до петък"
    assert suggestion["original"] == body["items"][0]["summary"]
    # Nothing is saved: the protocol still has no draft.
    protocol = client.get(f"/api/meetings/{meeting['id']}/protocol", headers=b["manager"]).json()
    assert protocol["info"] is None


def test_an_invented_number_is_dropped(client, b, gemini):  # noqa: F811
    meeting = plan(client, b).json()
    gemini.reply = lambda text: "Ремонтът ще струва 5000 евро и ще приключи до 15.03."
    result = ask(client, b, meeting, draft(meeting, summary="обсъдихме ремонта на покрива")).json()
    assert result["suggestions"] == []
    assert result["dropped"] == 1


def test_a_discussion_never_becomes_a_decision(client, b, gemini):  # noqa: F811
    meeting = plan(client, b).json()
    gemini.reply = lambda text: "Общото събрание прие ремонт на покрива."
    result = ask(client, b, meeting, draft(meeting, summary="говорихме за ремонт на покрива")).json()
    assert result["suggestions"] == [] and result["dropped"] == 1


def test_a_voted_proposal_may_be_worded_as_a_decision(client, b, gemini):  # noqa: F811
    meeting = plan(client, b).json()
    gemini.reply = lambda text: "Приема се ремонт на покрива." if "ремонт" in text else text
    body = draft(meeting, summary="три оферти", proposal="ремонт на покрива", voted=True)
    result = ask(client, b, meeting, body).json()
    assert [s["field"] for s in result["suggestions"]] == ["proposal"]


def test_a_dropped_name_is_refused(client, b, gemini):  # noqa: F811
    meeting = plan(client, b).json()
    gemini.reply = lambda text: "Техникът ще дойде до петък."
    result = ask(client, b, meeting, draft(meeting, summary="Мария вика техник до петък")).json()
    assert result["suggestions"] == [] and result["dropped"] == 1


def test_a_bad_form_says_which_field_in_bulgarian(client, b, gemini):  # noqa: F811
    """Pydantic's "String should have at least 2 characters" never reaches the manager."""
    meeting = plan(client, b).json()
    body = draft(meeting, summary="обсъдихме ремонта")
    body["secretary"] = ""
    body["items"][0]["summary"] = "а" * 2001
    response = ask(client, b, meeting, body)
    assert response.status_code == 400
    fields = response.json()["fields"]
    assert fields["secretary"] == "Кой води протокола: попълни полето"
    assert fields["items.0.summary"] == "Точка 1, какво беше обсъдено: най-много 2000 знака"
    assert gemini.sent == []  # nothing went to Gemini


def test_only_the_manager_and_only_when_set_up(client, b, gemini, monkeypatch):  # noqa: F811
    meeting = plan(client, b).json()
    body = draft(meeting, summary="обсъдихме")
    url = f"/api/meetings/{meeting['id']}/protocol/ai-suggestions"
    assert client.post(url, headers=b["owner"], json=body).status_code in (403, 404)
    monkeypatch.setattr(
        ai_editor, "get_settings", lambda: SimpleNamespace(gemini_api_key=SecretStr(""), gemini_model="x")
    )
    assert client.post(url, headers=b["manager"], json=body).status_code == 503


def test_checks_by_themselves():
    assert ai_editor._acceptable("ремонт за 6,5 хил.", "Ремонт за 6.5 хиляди.", decided=False)
    assert not ai_editor._acceptable("ремонт", "", decided=False)
    assert not ai_editor._acceptable("кратко", "много " * 100, decided=False)
    assert not ai_editor._acceptable("⟦1⟧ говори", "⟦1⟧ и ⟦2⟧ говориха", decided=False)


# ── talking to Gemini: one more try when it does not answer in time ──


class _Answer:
    def __init__(self, items):
        self.body = json.dumps(
            {"candidates": [{"content": {"parts": [{"text": json.dumps({"items": items})}]}}]}
        ).encode()

    def __enter__(self):
        return io.BytesIO(self.body)

    def __exit__(self, *exc):
        return False


def test_a_hang_is_tried_once_more_within_the_deadline(monkeypatch):
    timeouts = []

    def urlopen(request, timeout):
        timeouts.append(timeout)
        if len(timeouts) == 1:
            raise TimeoutError("The read operation timed out")
        return _Answer([{"id": "a", "text": "Ясно."}])

    monkeypatch.setattr(ai_editor.urllib.request, "urlopen", urlopen)
    assert ai_editor._ask_gemini("key", "model", [{"id": "a", "text": "ясно"}]) == [
        {"id": "a", "text": "Ясно."}
    ]
    assert len(timeouts) == 2
    # Both tries together stay under Heroku's 30 s limit, so our own message reaches the user.
    assert sum(timeouts) <= ai_editor.DEADLINE_SECONDS < 30


def test_a_refused_key_is_not_tried_again(monkeypatch):
    calls = []

    def urlopen(request, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", None, None)

    monkeypatch.setattr(ai_editor.urllib.request, "urlopen", urlopen)
    with pytest.raises(ai_editor.AiUnavailable):
        ai_editor._ask_gemini("bad", "model", [{"id": "a", "text": "x"}])
    assert len(calls) == 1


def test_two_hangs_give_up(monkeypatch):
    def urlopen(request, timeout):
        raise TimeoutError("timed out")

    monkeypatch.setattr(ai_editor.urllib.request, "urlopen", urlopen)
    with pytest.raises(ai_editor.AiUnavailable):
        ai_editor._ask_gemini("key", "model", [{"id": "a", "text": "x"}])
