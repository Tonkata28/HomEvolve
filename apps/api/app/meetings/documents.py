"""The protocol and the invitation as documents: an editable Word file (DOCX) and a PDF (MEET05).

Both are built from the same list of paragraphs, made only from the manager's confirmed answers.
Nothing is added or reworded by the program: where there was no vote, the text says so (MEET04).
"""

import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from docx import Document as WordDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from fpdf import FPDF

from app.config import get_settings
from app.meetings import quorum
from app.meetings.models import Meeting, MeetingFormat, MeetingKind, Protocol, ProtocolStatus

SOFIA = ZoneInfo("Europe/Sofia")
FONTS = Path(__file__).parent / "fonts"
MONTHS = (
    "януари",
    "февруари",
    "март",
    "април",
    "май",
    "юни",
    "юли",
    "август",
    "септември",
    "октомври",
    "ноември",
    "декември",
)
KIND_TITLES = {
    MeetingKind.GENERAL: "общо събрание",
    MeetingKind.EXTRAORDINARY: "извънредно общо събрание",
    MeetingKind.DISCUSSION: "обсъждане",
}
FORMATS = {
    MeetingFormat.IN_PERSON: "присъствено",
    MeetingFormat.ONLINE: "дистанционно",
    MeetingFormat.HYBRID: "присъствено и дистанционно",
}


@dataclass
class Line:
    text: str
    style: str = "body"  # title, subtitle, heading, body, note, signature


def local(moment: datetime) -> datetime:
    return moment.replace(tzinfo=ZoneInfo("UTC")).astimezone(SOFIA)


def long_date(moment: datetime) -> str:
    when = local(moment)
    return f"{when.day} {MONTHS[when.month - 1]} {when.year} г."


MODES = {"IN_PERSON": "лично", "PROXY": "чрез пълномощник", "ONLINE": "онлайн"}
VOTES = {"FOR": "за", "AGAINST": "против", "ABSTAIN": "въздържал се"}
MAJORITY_TEXT = {
    "ALL_100": "100 % от всички идеални части (чл. 17, ал. 2, т. 1)",
    "MIN_75": "поне 75 % от всички идеални части (чл. 17, ал. 2, т. 2-4)",
    "MIN_51": "поне 51 % от всички идеални части (чл. 17, ал. 2, т. 5 и 8)",
    "OVER_50_ALL": "повече от 50 % от всички идеални части (чл. 17, ал. 2, т. 6-7)",
    "OVER_50_PRESENT": "повече от 50 % от представените идеални части (чл. 17, ал. 3)",
}


def pct(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".").replace(".", ",") + " %"


def protocol_lines(
    meeting: Meeting,
    protocol: Protocol,
    building: str,
    unit_total: int,
    units: dict[str, tuple[str, float]] | None = None,  # unit id → ("Ап. 2 · Вход А", ideal parts)
    dominant: bool = False,
) -> list[Line]:
    a = protocol.answers
    when = local(meeting.starts_at)
    discussion = meeting.kind == MeetingKind.DISCUSSION
    lines = [
        Line("ПРОТОКОЛ", "title"),
        Line(f"от {KIND_TITLES[meeting.kind]} на етажната собственост", "subtitle"),
        Line(building, "subtitle"),
        Line(
            f"Днес, {long_date(meeting.starts_at)}, от {when:%H:%M} ч., {FORMATS[meeting.format]}, "
            f"на място: {meeting.place}, се проведе {KIND_TITLES[meeting.kind]}."
        ),
    ]
    if discussion:
        lines.append(
            Line("Това обсъждане не е общо събрание по смисъла на ЗУЕС и не съдържа решения.", "note")
        )
    lines += [
        Line(f"Председател: {a['chair']}"),
        Line(f"Протоколчик: {a['secretary']}"),
        Line(
            f"Присъстват {a['present']} лица, които представляват {a['represented_units']} "
            f"от общо {unit_total} самостоятелни обекта."
        ),
        Line(
            f"Пълномощни: {a['proxies_count']} бр."
            + (f" {a['proxies_note']}" if a.get("proxies_note") else "")
            if a["proxies"]
            else "Пълномощни: няма."
        ),
    ]
    attendance = {row["unit_id"]: row["mode"] for row in a.get("attendance") or []}
    shares = {uid: share for uid, (_, share) in (units or {}).items()}
    if attendance and units:
        q = quorum.quorum(shares, list(attendance), a.get("round", "FIRST"), dominant)
        lines.append(
            Line(
                f"Представени са {pct(q.represented)} от идеалните части; необходим кворум {pct(q.needed)} "
                f"(чл. 15 ЗУЕС). Кворумът {'е налице' if q.reached else 'не е налице'}."
            )
        )
        lines.append(Line("Присъствие по обекти (чл. 16, ал. 5)", "heading"))
        for uid, mode in attendance.items():
            label, share = units.get(uid, ("Обект", 0.0))
            lines.append(Line(f"{label} — {pct(share)} — {MODES.get(mode, mode)}"))
    lines += [
        Line("Дневен ред", "heading"),
    ]
    lines += [Line(f"{i}. {item.title}") for i, item in enumerate(meeting.agenda, start=1)]
    answers = {item["agenda_item_id"]: item for item in a["items"]}
    for i, item in enumerate(meeting.agenda, start=1):
        answer = answers.get(str(item.id))
        lines.append(Line(f"По точка {i}: {item.title}", "heading"))
        if answer is None or not answer["discussed"]:
            lines.append(
                Line(
                    "Точката не е разгледана."
                    if answer is None or answer["result"] != "POSTPONED"
                    else "Точката е отложена."
                )
            )
            continue
        if answer.get("summary"):
            lines.append(Line(f"Обсъждане: {answer['summary']}"))
        if answer.get("proposal"):
            lines.append(Line(f"Предложение: {answer['proposal']}"))
        if answer["voted"]:
            lines.append(
                Line(
                    f"Гласуване: „за“ {answer['votes_for']}, „против“ {answer['votes_against']}, "
                    f"„въздържали се“ {answer['votes_abstain']}."
                )
            )
            votes = answer.get("unit_votes") or {}
            if attendance and units and votes:
                majority = answer.get("majority", "OVER_50_PRESENT")
                t = quorum.tally(shares, list(attendance), votes, majority)
                lines.append(
                    Line(
                        f"По идеални части: „за“ {pct(t.for_)}, „против“ {pct(t.against)}, "
                        f"„въздържали се“ {pct(t.abstain)}. Необходимо мнозинство: {MAJORITY_TEXT[majority]}."
                    )
                )
                lines.append(
                    Line(
                        "; ".join(
                            f"{units.get(uid, ('Обект', 0.0))[0]}: {VOTES.get(v, v)}"
                            for uid, v in votes.items()
                        )
                    )
                )
            lines.append(
                Line(
                    "Решението е прието." if answer["result"] == "ACCEPTED" else "Предложението не е прието."
                )
            )
        elif answer["result"] == "POSTPONED":
            lines.append(Line("Решението по точката е отложено."))
        else:
            lines.append(Line("Точката е обсъдена без гласуване и без решение."))
        if answer.get("follow_up"):
            lines.append(Line(f"Последващи действия: {answer['follow_up']}"))
    if a.get("notes"):
        lines += [Line("Бележки", "heading"), Line(a["notes"])]
    lines += [
        Line(f"Председател: ........................ ({a['chair']})", "signature"),
        Line(f"Протоколчик: ........................ ({a['secretary']})", "signature"),
        Line(
            f"Версия {protocol.version}, изготвена от {protocol.author_name} "
            f"на {long_date(protocol.updated_at)} "
            + (
                f"Публикуван на {long_date(protocol.published_at)}"
                if protocol.status == ProtocolStatus.PUBLISHED and protocol.published_at
                else "Проект: не е публикуван."
            )
            + " Документът е съставен само от потвърдените отговори в протоколния асистент на HomEvolve."
            " Правната валидност се проверява отделно.",
            "note",
        ),
    ]
    return lines


def invitation_lines(meeting: Meeting, building: str, manager: str) -> list[Line]:
    when = local(meeting.starts_at)
    lines = [
        Line("ПОКАНА", "title"),
        Line(f"за {KIND_TITLES[meeting.kind]} на етажната собственост", "subtitle"),
        Line(building, "subtitle"),
        Line(
            f"Каним собствениците и обитателите на {long_date(meeting.starts_at)} от {when:%H:%M} ч. "
            f"({FORMATS[meeting.format]}), на място: {meeting.place}."
        ),
    ]
    if meeting.internal_video:
        link = (
            f"{get_settings().app_web_url}/buildings/{meeting.building_id}"
            f"/community/meetings/{meeting.id}/room"
        )
        lines.append(Line(f"Онлайн участие в HomEvolve: {link}"))
    elif meeting.online_url:
        lines.append(Line(f"Връзка за дистанционно участие: {meeting.online_url}"))
    lines.append(Line("Дневен ред", "heading"))
    lines += [Line(f"{i}. {item.title}") for i, item in enumerate(meeting.agenda, start=1)]
    if meeting.kind == MeetingKind.DISCUSSION:
        lines.append(
            Line(
                "Обсъждането не е общо събрание по смисъла на ЗУЕС и на него не се гласуват решения.", "note"
            )
        )
    lines += [Line(f"Покана от: {manager}", "signature")]
    return lines


def to_docx(lines: list[Line]) -> bytes:
    """An ordinary Word file that anyone can open and edit (AT07)."""
    doc = WordDocument()
    base = doc.styles["Normal"]
    base.font.name = "Times New Roman"
    base.font.size = Pt(12)
    for line in lines:
        if line.style == "heading":
            paragraph = doc.add_heading(line.text, level=2)
        else:
            paragraph = doc.add_paragraph(line.text)
            run = paragraph.runs[0]
            if line.style == "title":
                run.bold = True
                run.font.size = Pt(18)
            elif line.style == "subtitle":
                run.font.size = Pt(13)
            elif line.style == "note":
                run.italic = True
                run.font.size = Pt(10)
            if line.style in ("title", "subtitle"):
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if line.style == "signature":
                paragraph.paragraph_format.space_before = Pt(18)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_pdf(lines: list[Line], title: str) -> bytes:
    """A PDF with Sofia Sans (Cyrillic), the font of the app, for reading and printing."""
    pdf = FPDF(format="A4")
    pdf.set_title(title)
    pdf.set_author("HomEvolve")
    pdf.add_font("Sofia", "", str(FONTS / "SofiaSans-Regular.ttf"))
    pdf.add_font("Sofia", "B", str(FONTS / "SofiaSans-SemiBold.ttf"))
    pdf.set_margins(20, 20, 20)
    pdf.add_page()
    for line in lines:
        if line.style == "title":
            pdf.set_font("Sofia", "B", 20)
            pdf.multi_cell(0, 10, line.text, align="C", new_x="LMARGIN", new_y="NEXT")
        elif line.style == "subtitle":
            pdf.set_font("Sofia", "", 13)
            pdf.multi_cell(0, 7, line.text, align="C", new_x="LMARGIN", new_y="NEXT")
        elif line.style == "heading":
            pdf.ln(3)
            pdf.set_font("Sofia", "B", 13)
            pdf.multi_cell(0, 7, line.text, new_x="LMARGIN", new_y="NEXT")
        elif line.style == "note":
            pdf.ln(2)
            pdf.set_font("Sofia", "", 9.5)
            pdf.set_text_color(90, 110, 124)
            pdf.multi_cell(0, 5, line.text, new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(24, 43, 54)
        elif line.style == "signature":
            pdf.ln(8)
            pdf.set_font("Sofia", "", 11.5)
            pdf.multi_cell(0, 6, line.text, new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.set_font("Sofia", "", 11.5)
            pdf.multi_cell(0, 6, line.text, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
    return bytes(pdf.output())
