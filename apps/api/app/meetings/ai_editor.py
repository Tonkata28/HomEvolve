"""AI editor for the protocol (MEET06): it rewords notes the manager already wrote, nothing more.

What makes it safe enough for a legal-ish document:
1. Only the free texts go out (summary, proposal, follow-up, notes). Names of people, the
   attendance and the votes are never sent and never come back.
2. Names inside those texts are replaced by tokens before sending (⟦1⟧, ⟦2⟧...) and put back
   after. Google never sees who said what, and the model cannot change a name.
3. Every suggestion is checked here, not trusted:
   - no number may appear that was not in the original (no invented dates, sums, votes);
   - every name token must survive, none may be added;
   - on an item without a vote, no "decision" words may appear that were not already there
     (MEET04: a discussion never becomes a decision);
   - an empty field stays empty, and a suggestion may not balloon in length.
   A suggestion that fails is dropped and counted, so the manager sees that it happened.
4. Nothing is saved. The manager sees original and suggestion side by side, accepts field by
   field, and then saves the draft as usual (a new version, with their name).
"""

import json
import re
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import Entrance, Membership, Occupancy, Ownership, Person, Unit
from app.config import get_settings
from app.errors import ApiError, ErrorCode
from app.meetings.models import Meeting
from app.meetings.schemas import AiSuggestionOut, AiSuggestionsOut, ProtocolIn
from app.rate_limit import limiter, limiter_enabled

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
CALLS_PER_MINUTE = 6
# Heroku cuts every request at 30 s (H12) and shows its own error page instead of ours. Gemini
# sometimes hangs on one request and answers the next in a few seconds, so two short tries fit
# where one long wait did not; the deadline keeps both together under the router's limit.
TIMEOUT_SECONDS = 12
ATTEMPTS = 2
DEADLINE_SECONDS = 25

INSTRUCTIONS = """Ти си редактор на протоколи от общи събрания на етажна собственост в България.
Получаваш JSON списък с бележки, които домоуправителят вече е написал. Върни същия списък със
същите "id", като за всяко "text" дадеш по-ясна, граматически правилна и официална формулировка
на книжовен български език.

Строги правила:
- Не добавяй факти, хора, суми, дати, срокове, гласове, решения или правни изводи, които ги
  няма в текста.
- Ако текстът не казва, че нещо е прието или решено, не пиши, че е прието или решено.
- Запази всяко ⟦число⟧ точно както е (това са имена на хора). Не добавяй нови.
- Запази всички числа точно както са.
- Не съкращавай смисъла и не пиши повече, отколкото е нужно.
Отговори само с JSON във вида {"items": [{"id": "...", "text": "..."}]}."""

# Word stems that turn a note into a decision. On an item without a vote they may not appear
# in a suggestion unless the manager already used them.
DECISION_STEMS = ("прие", "реши", "решен", "гласува", "одобр", "отхвърл", "утвърд", "задължав")


@dataclass
class _Field:
    key: str  # sent to the model; also how the answer finds its field
    field: str  # "summary" | "proposal" | "followUp" | "notes"
    agenda_item_id: uuid.UUID | None
    original: str
    decided: bool  # the item was voted on (or it is the general notes)


class AiUnavailable(Exception):
    def __init__(self, message: str, retry: bool = False) -> None:
        super().__init__(message)
        self.retry = retry  # True when asking again may help (no answer in time, a server error)


def suggest(db: DbSession, user: User, meeting: Meeting, data: ProtocolIn) -> AiSuggestionsOut:
    settings = get_settings()
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        raise ApiError(503, ErrorCode.INTERNAL, "AI editor off", {"_": "AI редакторът не е настроен"})
    if limiter_enabled() and not limiter.hit(f"ai-editor:{user.id}", CALLS_PER_MINUTE):
        raise ApiError(429, ErrorCode.RATE_LIMITED, "Too many requests")

    fields = _fields(data)
    if not fields:
        return AiSuggestionsOut(suggestions=[], dropped=0)
    names = _names(db, meeting, data)
    masked = {f.key: _mask(f.original, names) for f in fields}

    try:
        answer = _ask_gemini(key, settings.gemini_model, [{"id": k, "text": v} for k, v in masked.items()])
    except AiUnavailable as error:
        raise ApiError(
            502, ErrorCode.INTERNAL, "AI failed", {"_": "AI редакторът не отговори. Опитай пак."}
        ) from error

    by_key = {f.key: f for f in fields}
    suggestions: list[AiSuggestionOut] = []
    dropped = 0
    for entry in answer:
        field = by_key.pop(str(entry.get("id")), None)
        text = entry.get("text")
        if field is None or not isinstance(text, str):
            continue
        text = " ".join(text.split())
        if text == " ".join(masked[field.key].split()):
            continue  # nothing to improve
        if not _acceptable(masked[field.key], text, field.decided):
            dropped += 1
            continue
        suggestions.append(
            AiSuggestionOut(
                field=field.field,
                agenda_item_id=field.agenda_item_id,
                original=field.original,
                suggestion=_unmask(text, names),
            )
        )
    return AiSuggestionsOut(suggestions=suggestions, dropped=dropped)


# ── what goes out ──


def _fields(data: ProtocolIn) -> list[_Field]:
    out: list[_Field] = []
    for index, item in enumerate(data.items):
        decided = item.voted and item.result in ("ACCEPTED", "REJECTED")
        for name, value in (
            ("summary", item.summary),
            ("proposal", item.proposal),
            ("followUp", item.follow_up),
        ):
            if value and value.strip():
                # A proposal is the text that was voted on: it may say "приема се" only if it already did.
                out.append(_Field(f"{index}.{name}", name, item.agenda_item_id, value.strip(), decided))
    if data.notes and data.notes.strip():
        out.append(_Field("notes", "notes", None, data.notes.strip(), False))
    return out


def _names(db: DbSession, meeting: Meeting, data: ProtocolIn) -> list[str]:
    """People who could appear in the notes: everyone linked to the condominium, chair, secretary."""
    unit_ids = (
        select(Unit.id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.condominium_id == meeting.condominium_id)
    )
    people = set(
        db.scalars(
            select(Person.full_name)
            .join(Ownership, Ownership.person_id == Person.id)
            .where(Ownership.unit_id.in_(unit_ids))
        )
    )
    people |= set(
        db.scalars(
            select(Person.full_name)
            .join(Occupancy, Occupancy.person_id == Person.id)
            .where(Occupancy.unit_id.in_(unit_ids))
        )
    )
    people |= set(
        db.scalars(
            select(Person.full_name)
            .join(Membership, Membership.person_id == Person.id)
            .where(Membership.condominium_id == meeting.condominium_id)
        )
    )
    people |= {data.chair, data.secretary}
    names: set[str] = set()
    for full in people:
        full = " ".join(full.split())
        if len(full) >= 3:
            names.add(full)
            # "Мария вика техник": first names and surnames alone are masked too.
            names.update(part for part in full.split() if len(part) >= 3)
    # Longest first, so "Мария Петрова" becomes one token, not two.
    return sorted(names, key=len, reverse=True)


def _mask(text: str, names: list[str]) -> str:
    for index, name in enumerate(names, start=1):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", f"⟦{index}⟧", text, flags=re.IGNORECASE)
    return text


def _unmask(text: str, names: list[str]) -> str:
    return re.sub(r"⟦(\d+)⟧", lambda m: names[int(m.group(1)) - 1], text)


# ── what comes back ──


def _acceptable(original: str, suggestion: str, decided: bool) -> bool:
    if not suggestion.strip():
        return False
    if len(suggestion) > max(2 * len(original), len(original) + 150):
        return False
    if not set(_numbers(suggestion)) <= set(_numbers(original)):
        return False
    if sorted(re.findall(r"⟦\d+⟧", suggestion)) != sorted(re.findall(r"⟦\d+⟧", original)):
        return False
    if not decided:
        before, after = original.casefold(), suggestion.casefold()
        if any(stem in after and stem not in before for stem in DECISION_STEMS):
            return False
    return True


def _numbers(text: str) -> list[str]:
    """Numbers outside name tokens, with "6,5" and "6.5" counted as the same."""
    plain = re.sub(r"⟦\d+⟧", " ", text)
    return [n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", plain)]


def _ask_gemini(key: str, model: str, items: list[dict]) -> list[dict]:
    """Asks again once if Gemini does not answer in time. A refusal (bad key, bad request) is final."""
    started = time.monotonic()
    for attempt in range(ATTEMPTS):
        left = DEADLINE_SECONDS - (time.monotonic() - started)
        try:
            return _ask_gemini_once(key, model, items, timeout=min(TIMEOUT_SECONDS, left))
        except AiUnavailable as error:
            if not error.retry or attempt == ATTEMPTS - 1 or left < TIMEOUT_SECONDS / 2:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


def _ask_gemini_once(key: str, model: str, items: list[dict], timeout: float) -> list[dict]:
    body = {
        "systemInstruction": {"parts": [{"text": INSTRUCTIONS}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps({"items": items}, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    request = urllib.request.Request(  # noqa: S310 (fixed https URL, never from input)
        GEMINI_URL.format(model=model),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https URL)
            payload = json.load(response)
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        items_out = json.loads(text)["items"]
    except urllib.error.HTTPError as error:
        # 4xx (a wrong key, a bad request) will not change by asking again; 5xx and 429 may.
        raise AiUnavailable(f"HTTP {error.code}", retry=error.code >= 500 or error.code == 429) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise AiUnavailable(str(error), retry=True) from error
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise AiUnavailable(str(error)) from error
    if not isinstance(items_out, list):
        raise AiUnavailable("items is not a list")
    return [entry for entry in items_out if isinstance(entry, dict)]
