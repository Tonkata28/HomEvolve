"""„Книга на етажната собственост“ as a PDF, made on request from what the app holds (ЗУЕС чл. 7).

The app keeps the current state of the house book (units, owners, households, time away, temporary
residents, animals, agreements). The PDF is a print of that state in the columns of чл. 7, ал. 2, one
table per entrance, landscape A4, with the animals in their own field (ал. 6). Months of birth are not
printed: the law does not ask for them; the app keeps them only for the fees of children under 6.

Who may download it: the manager and the controller (чл. 7, ал. 4). A scan of the paper book can be
kept in the document library next to it.
"""

import uuid
from datetime import datetime

from fpdf import FPDF
from fpdf.fonts import FontFace
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import (
    Absence,
    Building,
    Condominium,
    Entrance,
    Occupancy,
    OccupancyKind,
    Ownership,
    Person,
    Unit,
    UnitAnimal,
)
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.meetings.documents import FONTS, local

PURPOSES = {
    "APARTMENT": "Апартамент",
    "STUDIO": "Ателие",
    "OFFICE": "Офис",
    "SHOP": "Магазин",
    "GARAGE": "Гараж",
    "STORAGE": "Склад",
    "OTHER": "Друго",
}
ANIMALS = {"DOG": "Куче", "CAT": "Котка", "OTHER": "Друго"}
INK = (24, 43, 54)
MUTED = (90, 110, 124)
BRAND = (10, 78, 129)
HEADER_FILL = (230, 239, 247)

COLUMNS = (
    ("Обект", 14),
    ("Предназначение, площ (т. 1)", 26),
    ("Ид. части (т. 2)", 16),
    ("Собственик или ползвател (т. 3)", 46),
    ("Членове на домакинството (т. 4)", 38),
    ("Неползване (т. 5)", 26),
    ("Временни обитатели над 30 дни (т. 6)", 40),
    ("Уговорки (т. 7)", 34),
)


def house_book_pdf(db: DbSession, user: User, building_id: uuid.UUID) -> tuple[bytes, str]:
    building = db.get(Building, building_id)
    if building is None or not access.in_building(db, user, building_id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    condominiums = list(db.scalars(select(Condominium).where(Condominium.building_id == building_id)))
    allowed = {
        c.id
        for c in condominiums
        if access.is_manager(db, user, c.id) or access.is_controller(db, user, c.id)
    }
    if not allowed:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager or the controller")
    entrances = db.scalars(
        select(Entrance)
        .where(Entrance.building_id == building_id, Entrance.condominium_id.in_(allowed))
        .order_by(Entrance.sort_order, Entrance.name)
    ).all()

    pdf = _pdf(building)
    animals_rows: list[tuple[str, str, str, str]] = []
    for entrance in entrances:
        units = sorted(entrance.units, key=lambda u: (u.sort_order, u.number))
        pdf.set_font("Sofia", "B", 12)
        pdf.set_text_color(*BRAND)
        pdf.cell(0, 9, f"Вход {entrance.name}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        pdf.set_font("Sofia", "", 8)
        with pdf.table(
            col_widths=[w for _, w in COLUMNS],
            headings_style=FontFace(emphasis="BOLD", fill_color=HEADER_FILL, color=INK),
            line_height=4.2,
            padding=1.2,
            text_align="LEFT",
            borders_layout="HORIZONTAL_LINES",
        ) as table:
            heading = table.row()
            for title, _ in COLUMNS:
                heading.cell(title)
            for unit in units:
                row = table.row()
                for value in _unit_row(db, unit):
                    row.cell(value)
                animals_rows += [
                    (
                        f"Ап. {unit.number}, вход {entrance.name}",
                        ANIMALS.get(a.kind, a.kind),
                        a.name or "—",
                        a.passport or "—",
                    )
                    for a in db.scalars(
                        select(UnitAnimal).where(UnitAnimal.unit_id == unit.id, UnitAnimal.ended_at.is_(None))
                    )
                ]
        pdf.ln(4)

    pdf.set_font("Sofia", "B", 12)
    pdf.set_text_color(*BRAND)
    pdf.cell(0, 9, "Животни, които се извеждат (чл. 7, ал. 6)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*INK)
    pdf.set_font("Sofia", "", 8.5)
    if animals_rows:
        with pdf.table(
            col_widths=(60, 40, 60, 80),
            headings_style=FontFace(emphasis="BOLD", fill_color=HEADER_FILL, color=INK),
            line_height=4.5,
            padding=1.2,
            text_align="LEFT",
            borders_layout="HORIZONTAL_LINES",
            width=240,
            align="LEFT",
        ) as table:
            heading = table.row()
            for title in ("Обект", "Вид", "Име", "Ветеринарен паспорт (за кучета)"):
                heading.cell(title)
            for values in animals_rows:
                row = table.row()
                for value in values:
                    row.cell(value)
    else:
        pdf.cell(0, 6, "Няма вписани.", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)
    pdf.set_font("Sofia", "", 8)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(
        0,
        4,
        "Справката е създадена в HomEvolve от въведените данни на "
        f"{local(utcnow()):%d.%m.%Y %H:%M} ч. Достъп до данните имат управителят, контрольорът и "
        "собственикът относно своите данни (чл. 7, ал. 4 ЗУЕС).",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    name = f"domova-kniga-{local(utcnow()):%Y-%m-%d}.pdf"
    return bytes(pdf.output()), name


def _pdf(building: Building) -> FPDF:
    pdf = FPDF(orientation="L", format="A4")
    pdf.set_title("Книга на етажната собственост")
    pdf.set_author("HomEvolve")
    pdf.add_font("Sofia", "", str(FONTS / "SofiaSans-Regular.ttf"))
    pdf.add_font("Sofia", "B", str(FONTS / "SofiaSans-SemiBold.ttf"))
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    pdf.set_text_color(*INK)
    pdf.set_font("Sofia", "B", 18)
    pdf.cell(0, 10, "Книга на етажната собственост", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Sofia", "", 11)
    pdf.set_text_color(*MUTED)
    pdf.cell(
        0,
        6,
        f"{building.name} · {building.address}, {building.city}",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        0,
        6,
        "по чл. 7 от Закона за управление на етажната собственост",
        align="C",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_text_color(*INK)
    pdf.ln(4)
    return pdf


def _unit_row(db: DbSession, unit: Unit) -> list[str]:
    purpose = PURPOSES.get(unit.purpose or "", "—")
    area = f"{float(unit.area_m2):.2f}".replace(".", ",") + " м²" if unit.area_m2 is not None else ""
    ideal = f"{float(unit.ideal_parts):.3f}".replace(".", ",") + " %" if unit.ideal_parts is not None else "—"

    owners = db.execute(
        select(Person, Ownership)
        .join(Ownership, Ownership.person_id == Person.id)
        .where(Ownership.unit_id == unit.id, Ownership.ended_at.is_(None))
        .order_by(Ownership.started_at)
    ).all()
    owner_ids = {p.id for p, _ in owners}
    occupants = db.execute(
        select(Person, Occupancy)
        .join(Occupancy, Occupancy.person_id == Person.id)
        .where(Occupancy.unit_id == unit.id)
        .order_by(Occupancy.started_at)
    ).all()

    def owner_text(p: Person) -> str:
        if p.kind == "COMPANY":
            parts = [p.full_name, f"ЕИК {p.eik}" if p.eik else ""]
            return ", ".join(x for x in parts if x) + (f"; {p.email}" if p.email else "")
        return p.full_name + (f"; {p.email}" if p.email else "")

    household = [
        p.full_name
        for p, o in occupants
        if o.kind == OccupancyKind.RESIDENT and o.ended_at is None and p.id not in owner_ids
    ]
    temporary = [
        f"{p.full_name} ({_date(o.started_at)} – {_date(o.ended_at) if o.ended_at else 'досега'})"
        for p, o in occupants
        if o.kind == OccupancyKind.TENANT
    ]
    away = [
        f"{a.person.full_name}: {a.from_month:%m.%Y}"
        + ("" if a.to_month == a.from_month else f" – {a.to_month:%m.%Y}")
        for a in db.scalars(select(Absence).where(Absence.unit_id == unit.id).order_by(Absence.from_month))
    ]
    return [
        f"Ап. {unit.number}\nет. {unit.floor}",
        f"{purpose}\n{area}".strip(),
        ideal,
        "\n".join(owner_text(p) for p, _ in owners) or "—",
        "\n".join(household) or "—",
        "\n".join(away) or "—",
        "\n".join(temporary) or "—",
        unit.agreements or "—",
    ]


def _date(moment: datetime) -> str:
    return f"{local(moment):%d.%m.%Y}"
