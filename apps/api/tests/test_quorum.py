"""Quorum and majorities by ideal parts (ЗУЕС чл. 15 и 17) in the protocol assistant."""

import io

from docx import Document

from app.meetings.quorum import quorum, tally
from tests.test_meetings import answers, b, plan  # noqa: F401

SHARES = {"a": 40.0, "b": 35.0, "c": 25.0}


def test_quorum_at_the_hour_after_an_hour_and_the_next_day():
    assert quorum(SHARES, ["a"], "FIRST", False).reached is False  # 40 % < 51 %
    assert quorum(SHARES, ["a", "c"], "FIRST", False).reached is True  # 65 %
    assert quorum(SHARES, ["a", "c"], "FIRST", True).needed == 75  # one owner over 51 %
    assert quorum(SHARES, ["c"], "AFTER_HOUR", False).reached is False  # 25 % < 26 %
    assert quorum(SHARES, ["a"], "AFTER_HOUR", False).reached is True
    assert quorum(SHARES, [], "NEXT_DAY", False).reached is True


def test_majorities_of_all_and_of_the_represented():
    present = ["a", "c"]  # 65 % represented
    votes = {"a": "FOR", "c": "AGAINST"}
    # 40 of 65 represented is over half; of all ideal parts it is not.
    assert tally(SHARES, present, votes, "OVER_50_PRESENT").passes is True
    assert tally(SHARES, present, votes, "OVER_50_ALL").passes is False
    everyone = tally(SHARES, list(SHARES), {"a": "FOR", "b": "FOR", "c": "FOR"}, "ALL_100")
    assert everyone.passes is True and everyone.for_ == 100
    # A vote from a unit that was not there does not count.
    assert tally(SHARES, ["a"], {"b": "FOR"}, "OVER_50_PRESENT").for_ == 0


def test_the_protocol_lists_units_quorum_and_votes_by_ideal_parts(client, db, b):  # noqa: F811
    meeting = plan(client, b).json()
    url = f"/api/meetings/{meeting['id']}/protocol"
    first = client.put(url, headers=b["manager"], json=answers(meeting)).json()
    units = first["units"]
    assert len(units) == 6 and first["dominantOwner"] is False
    # Ideal parts: 20 % for each of the first five units, nothing yet for the sixth.
    from app.buildings.models import Unit

    for u in units[:5]:
        db.get(Unit, __import__("uuid").UUID(u["id"])).ideal_parts = 20
    db.commit()
    ids = [u["id"] for u in units]
    body = answers(meeting)
    body["attendance"] = [{"unitId": ids[0], "mode": "IN_PERSON"}, {"unitId": ids[1], "mode": "PROXY"}]
    body["attendance"].append({"unitId": ids[2], "mode": "ONLINE"})
    body["items"][0] |= {"majority": "MIN_51", "unitVotes": {ids[0]: "FOR", ids[1]: "FOR", ids[2]: "AGAINST"}}
    saved = client.put(url, headers=b["manager"], json=body).json()
    assert saved["answers"]["attendance"][1]["mode"] == "PROXY"

    docx = client.get(f"{url}.docx", headers=b["manager"])
    text = "\n".join(p.text for p in Document(io.BytesIO(docx.content)).paragraphs)
    assert "Представени са 60 % от идеалните части; необходим кворум 51 %" in text
    assert "Кворумът е налице." in text
    assert "Ап. 2 · Вход А — 20 % — чрез пълномощник" in text
    assert "„за“ 40 %, „против“ 20 %" in text and "поне 51 % от всички идеални части" in text

    # Every member downloads the same published document, including the attendance and shares.
    from tests.test_meetings import to_past

    to_past(db, meeting["id"])
    assert client.post(f"{url}/publish", headers=b["manager"]).status_code == 200
    manager_doc = client.get(f"{url}.docx", headers=b["manager"])
    owner_doc = client.get(f"{url}.docx", headers=b["owner"])
    manager_text = "\n".join(p.text for p in Document(io.BytesIO(manager_doc.content)).paragraphs)
    owner_text = "\n".join(p.text for p in Document(io.BytesIO(owner_doc.content)).paragraphs)
    assert owner_text == manager_text
