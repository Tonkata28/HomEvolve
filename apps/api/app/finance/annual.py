"""„Годишен отчет“: one year of the condominium's money as a PDF, for the general meeting.

Two different questions, kept apart on the page:
- the money itself: what there was on 1 January, what came in, what was paid out, what is left.
  It counts by the day the money moved.
- the fees: how much was charged for the months of the year and how much of that is paid by now.

Totals only. Which apartment owes money is never printed: every member may download the report,
and residents never see a list of others' debts (REG04).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from fpdf import FPDF
from fpdf.fonts import FontFace
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings.models import Condominium, Entrance, Unit
from app.cash import service as cash
from app.cash.models import Expense, PaidFrom
from app.db import local_today
from app.finance.labels import CATEGORY_NAMES, MONTH_NAMES
from app.finance.models import Charge, FeeCategory, Payment
from app.finance.payments import counted, paid_by_charge
from app.finance.reports import _choice, _member_condominium
from app.meetings.documents import FONTS, local

INK = (24, 43, 54)
MUTED = (90, 110, 124)
BRAND = (10, 78, 129)
SOFT = (231, 242, 250)
PAID_OUT = (214, 160, 74)
WIDTH = 180  # A4 without the 15 mm margins


@dataclass
class Year:
    """The numbers of the report, in cents."""

    opening: int = 0
    received: int = 0
    charged: int = 0
    collected: int = 0
    by_month: dict[int, list[int]] = field(default_factory=lambda: {m: [0, 0] for m in range(1, 13)})
    spent_by_category: dict[FeeCategory, int] = field(default_factory=lambda: defaultdict(int))
    expenses: list[Expense] = field(default_factory=list)

    @property
    def spent(self) -> int:
        return sum(e.amount_cents for e in self.expenses)

    @property
    def closing(self) -> int:
        return self.opening + self.received - self.spent


def year_of(db: DbSession, condominium_id: uuid.UUID, year: int) -> Year:
    result = Year()
    payments = db.execute(
        select(Payment.amount_cents, Payment.confirmed_at)
        .join(Unit, Unit.id == Payment.unit_id)
        .join(Entrance, Entrance.id == Unit.entrance_id)
        .where(Entrance.condominium_id == condominium_id, counted())
    )
    for amount, confirmed_at in payments:
        # By the Bulgarian calendar: a payment at 00:30 on 1 January belongs to the new year.
        paid_in = local(confirmed_at).year
        if paid_in < year:
            result.opening += amount
        elif paid_in == year:
            result.received += amount
    for expense in cash.expenses_of(db, condominium_id):
        if expense.spent_on.year < year:
            result.opening -= expense.amount_cents
        elif expense.spent_on.year == year:
            result.expenses.append(expense)
            result.spent_by_category[expense.category] += expense.amount_cents
    result.expenses.sort(key=lambda e: (e.spent_on, e.created_at))

    charges = db.scalars(
        select(Charge).where(
            Charge.condominium_id == condominium_id,
            Charge.period >= date(year, 1, 1),
            Charge.period <= date(year, 12, 31),
        )
    ).all()
    paid = paid_by_charge(db, [c.id for c in charges])
    for charge in charges:
        collected = min(paid.get(charge.id, 0), charge.amount_cents)
        result.charged += charge.amount_cents
        result.collected += collected
        result.by_month[charge.period.month][0] += charge.amount_cents
        result.by_month[charge.period.month][1] += collected
    return result


def annual_pdf(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID, year: int
) -> bytes:
    condominium = _member_condominium(db, user, building_id, condominium_id)
    data = year_of(db, condominium.id, year)
    today = local_today()
    pdf = _page(condominium, year, today)

    _heading(pdf, "Парите на етажната собственост")
    _tiles(
        pdf,
        (
            (f"Налични на 01.01.{year}", data.opening),
            ("Постъпили", data.received),
            ("Платени разходи", data.spent),
            ("Налични сега" if year >= today.year else f"Налични на 31.12.{year}", data.closing),
        ),
    )
    _note(pdf, "Според записаното в HomEvolve: платените такси и въведените разходи, без сторнираните.")

    _heading(pdf, "Такси по месеци")
    if data.charged:
        share = round(data.collected * 100 / data.charged)
        _text(
            pdf,
            f"Начислени {euro(data.charged)}, от тях платени досега {euro(data.collected)} ({share} %). "
            f"Остават за събиране {euro(data.charged - data.collected)}.",
        )
        _months_chart(pdf, data)
    else:
        _text(pdf, "Няма начислени такси за тази година.")

    _heading(pdf, "За какво са похарчени", needs=30)
    if data.expenses:
        _categories_chart(pdf, data)
        _heading(pdf, "Всички разходи", needs=30)
        _expenses_table(pdf, data)
    else:
        _text(pdf, "Няма записани разходи за тази година.")

    pdf.ln(5)
    _note(pdf, f"Създаден в HomEvolve на {today:%d.%m.%Y}. Задълженията по обекти не се показват.")
    return bytes(pdf.output())


def euro(cents: int) -> str:
    """1234567 → „12 345,67 €“, with a real minus sign."""
    whole, rest = divmod(abs(cents), 100)
    return f"{'−' if cents < 0 else ''}{whole:,}".replace(",", " ") + f",{rest:02d} €"


# ── drawing ──


def _page(condominium: Condominium, year: int, today: date) -> FPDF:
    pdf = FPDF(format="A4")
    pdf.set_title(f"Годишен отчет {year}")
    pdf.set_author("HomEvolve")
    pdf.add_font("Sofia", "", str(FONTS / "SofiaSans-Regular.ttf"))
    pdf.add_font("Sofia", "B", str(FONTS / "SofiaSans-SemiBold.ttf"))
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    building = condominium.building
    _font(pdf, 20, BRAND, bold=True)
    pdf.cell(0, 10, f"Годишен отчет за {year} г.", new_x="LMARGIN", new_y="NEXT")
    _font(pdf, 11, MUTED)
    where = f"{building.name} · {building.address}, {building.city} · {_choice(condominium).label}"
    pdf.multi_cell(0, 5.5, where, new_x="LMARGIN", new_y="NEXT")
    if year >= today.year:
        running = f"Годината още тече: данните са към {today:%d.%m.%Y}."
        pdf.cell(0, 5.5, running, new_x="LMARGIN", new_y="NEXT")
    return pdf


def _font(pdf: FPDF, size: float, colour: tuple[int, int, int], bold: bool = False) -> None:
    pdf.set_font("Sofia", "B" if bold else "", size)
    pdf.set_text_color(*colour)


def _heading(pdf: FPDF, text: str, needs: float = 70) -> None:
    """A section title, on a new page when what follows would not fit under it."""
    if pdf.will_page_break(needs):
        pdf.add_page()
    pdf.ln(6)
    _font(pdf, 13, BRAND, bold=True)
    pdf.cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")


def _text(pdf: FPDF, text: str) -> None:
    _font(pdf, 10.5, INK)
    pdf.multi_cell(0, 5.2, text, new_x="LMARGIN", new_y="NEXT")


def _note(pdf: FPDF, text: str) -> None:
    _font(pdf, 8.5, MUTED)
    pdf.multi_cell(0, 4.4, text, new_x="LMARGIN", new_y="NEXT")


def _tiles(pdf: FPDF, tiles: tuple[tuple[str, int], ...]) -> None:
    gap, height = 4, 20
    width = (WIDTH - gap * (len(tiles) - 1)) / len(tiles)
    top = pdf.get_y() + 1
    for i, (label, cents) in enumerate(tiles):
        left = pdf.l_margin + i * (width + gap)
        pdf.set_fill_color(*SOFT)
        pdf.rect(left, top, width, height, style="F", round_corners=True, corner_radius=2.5)
        _font(pdf, 8.5, MUTED)
        pdf.set_xy(left + 2, top + 3)
        pdf.cell(width - 4, 4, label)
        _font(pdf, 13, BRAND, bold=True)
        pdf.set_xy(left + 2, top + 9)
        pdf.cell(width - 4, 7, euro(cents))
    pdf.set_xy(pdf.l_margin, top + height + 2)


def _months_chart(pdf: FPDF, data: Year) -> None:
    """Two bars a month: charged (light) and paid (dark), on one scale."""
    pdf.ln(2)
    left, top, height = pdf.l_margin, pdf.get_y() + 6, 36
    highest = max(charged for charged, _ in data.by_month.values())
    slot = WIDTH / 12
    bar = slot * 0.34
    base = top + height
    for month, (charged, collected) in data.by_month.items():
        x = left + (month - 1) * slot + slot * 0.14
        for offset, value, colour in ((0, charged, (166, 200, 226)), (bar + 0.6, collected, BRAND)):
            if value:
                tall = value / highest * height
                pdf.set_fill_color(*colour)
                pdf.rect(x + offset, base - tall, bar, tall, style="F")
        if charged:
            _font(pdf, 7, MUTED)
            pdf.set_xy(left + (month - 1) * slot, base - charged / highest * height - 4)
            pdf.cell(slot, 3.5, f"{charged / 100:.0f}", align="C")
        _font(pdf, 8, MUTED)
        pdf.set_xy(left + (month - 1) * slot, base + 1)
        pdf.cell(slot, 4, MONTH_NAMES[month - 1][:3], align="C")
    pdf.set_draw_color(200, 212, 222)
    pdf.line(left, base, left + WIDTH, base)
    y = base + 7.5
    for x, colour, label in (
        (left, (166, 200, 226), "начислени (в евро)"),
        (left + 38, BRAND, "платени от тях"),
    ):
        pdf.set_fill_color(*colour)
        pdf.rect(x, y, 3, 3, style="F")
        _font(pdf, 8.5, MUTED)
        pdf.set_xy(x + 4, y - 0.7)
        pdf.cell(34, 4.4, label)
    pdf.set_xy(left, y + 5)


def _categories_chart(pdf: FPDF, data: Year) -> None:
    rows = sorted(data.spent_by_category.items(), key=lambda row: -row[1])
    highest = rows[0][1]
    name_width, amount_width = 52, 30
    room = WIDTH - name_width - amount_width
    for category, cents in rows:
        y = pdf.get_y()
        _font(pdf, 10, INK)
        pdf.cell(name_width, 7, CATEGORY_NAMES[category])
        pdf.set_fill_color(*PAID_OUT)
        pdf.rect(pdf.l_margin + name_width, y + 1.6, max(room * cents / highest, 0.6), 3.8, style="F")
        pdf.set_x(pdf.l_margin + name_width + room)
        _font(pdf, 10, INK, bold=True)
        pdf.cell(amount_width, 7, euro(cents), align="R", new_x="LMARGIN", new_y="NEXT")


def _expenses_table(pdf: FPDF, data: Year) -> None:
    _font(pdf, 9, INK)
    pdf.set_fill_color(255, 255, 255)  # rows without a colour of their own take the current one
    with pdf.table(
        col_widths=(20, 48, 58, 28, 26),
        headings_style=FontFace(emphasis="BOLD", fill_color=SOFT, color=INK),
        line_height=4.6,
        padding=1.3,
        text_align=("LEFT", "LEFT", "LEFT", "LEFT", "RIGHT"),
        borders_layout="HORIZONTAL_LINES",
    ) as table:
        table.row(("Дата", "Доставчик", "За какво", "Платен", "Сума"))
        for e in data.expenses:
            source = "по сметка" if e.paid_from == PaidFrom.ACCOUNT else "в брой"
            table.row(
                (
                    f"{e.spent_on:%d.%m.%Y}",
                    e.supplier,
                    e.description,
                    source + (", без документ" if e.no_document else ""),
                    euro(e.amount_cents),
                )
            )
