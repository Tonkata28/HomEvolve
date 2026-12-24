"""„Покана за входа“: the join link of a condominium as a QR code, on the screen and as an A4 poster.

Only the manager gets it, like the join code itself. The code on the poster lets a neighbour ask to
join; the manager (or the owner, for a tenant) still approves every request.
"""

import io
import uuid
from urllib.parse import quote

import segno
from fpdf import FPDF
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Condominium
from app.config import get_settings
from app.errors import ApiError, ErrorCode
from app.meetings.documents import FONTS

INK = (24, 43, 54)
MUTED = (90, 110, 124)
BRAND = (10, 78, 129)
SOFT = (231, 242, 250)
STEPS = (
    "Насочи камерата на телефона към кода.",
    "Влез или си направи безплатен профил.",
    "Избери апартамента си и изпрати заявката.",
)


def qr_svg(db: DbSession, user: User, condominium_id: uuid.UUID) -> bytes:
    out = io.BytesIO()
    # Always dark on white: many phones cannot read a light code on a dark page.
    _qr(_managed(db, user, condominium_id)).save(
        out, kind="svg", scale=8, border=3, dark="#0a4e81", light="#ffffff"
    )
    return out.getvalue()


def poster_pdf(db: DbSession, user: User, condominium_id: uuid.UUID) -> bytes:
    condominium = _managed(db, user, condominium_id)
    building = condominium.building
    pdf = FPDF(format="A4")
    pdf.set_title("Покана за HomEvolve")
    pdf.set_author("HomEvolve")
    pdf.add_font("Sofia", "", str(FONTS / "SofiaSans-Regular.ttf"))
    pdf.add_font("Sofia", "B", str(FONTS / "SofiaSans-SemiBold.ttf"))
    pdf.set_margins(20, 20, 20)
    pdf.set_auto_page_break(False)
    pdf.add_page()

    pdf.set_fill_color(*BRAND)
    pdf.rect(0, 0, pdf.w, 52, style="F")
    pdf.set_y(14)
    _line(pdf, "HomEvolve", 16, (200, 222, 240), 8)
    _line(pdf, "Сградата ни е в телефона", 28, (255, 255, 255), 14)

    where = building.name
    if building.management_mode != "TOGETHER":
        where += " · Вход " + ", ".join(e.name for e in condominium.entrances)
    pdf.set_y(62)
    pdf.set_font("Sofia", "B", 20)
    pdf.set_text_color(*INK)
    # A long name takes a second line instead of running off the page.
    pdf.multi_cell(0, 9, where, align="C", new_x="LMARGIN", new_y="NEXT", max_line_height=9)
    _line(pdf, f"{building.address}, {building.city}", 12, MUTED, 7, bold=False)

    side = 92
    top = pdf.get_y() + 6
    png = io.BytesIO()
    _qr(condominium).save(png, kind="png", scale=20, border=3, dark="#0a4e81", light="#ffffff")
    png.seek(0)
    pdf.image(png, x=(pdf.w - side) / 2, y=top, w=side, h=side)

    pdf.set_y(top + side + 3)
    _line(pdf, "или въведи кода в приложението", 12, MUTED, 7, bold=False)
    pdf.set_fill_color(*SOFT)
    pdf.rect((pdf.w - 80) / 2, pdf.get_y() + 1, 80, 15, style="F", round_corners=True, corner_radius=4)
    pdf.set_y(pdf.get_y() + 2)
    _line(pdf, condominium.join_code, 24, BRAND, 13)

    pdf.ln(7)
    for number, step in enumerate(STEPS, start=1):
        y = pdf.get_y()
        pdf.set_fill_color(*BRAND)
        pdf.ellipse(42, y, 8, 8, style="F")
        pdf.set_xy(42, y)
        pdf.set_font("Sofia", "B", 12)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(8, 8, str(number), align="C")
        pdf.set_xy(54, y)
        pdf.set_font("Sofia", "", 14)
        pdf.set_text_color(*INK)
        pdf.cell(0, 8, step)
        pdf.set_y(y + 11)

    pdf.set_y(-20)
    site = get_settings().app_web_url.split("://", 1)[-1].rstrip("/")
    _line(pdf, f"Всяка заявка се одобрява, преди да бъдеш приет. {site}", 10, MUTED, 6, bold=False)
    return bytes(pdf.output())


def _line(
    pdf: FPDF, text: str, size: float, colour: tuple[int, int, int], height: float, bold: bool = True
) -> None:
    pdf.set_font("Sofia", "B" if bold else "", size)
    pdf.set_text_color(*colour)
    pdf.cell(0, height, text, align="C", new_x="LMARGIN", new_y="NEXT")


def join_link(code: str) -> str:
    """The same address the app shares (apps/mobile/src/config.ts)."""
    return f"{get_settings().app_web_url.rstrip('/')}/join?code={quote(code)}"


def _qr(condominium: Condominium) -> segno.QRCode:
    # „Q“: still readable with a quarter of it dirty or scratched, as a sheet on a door gets.
    return segno.make(join_link(condominium.join_code), error="q", micro=False)


def _managed(db: DbSession, user: User, condominium_id: uuid.UUID) -> Condominium:
    condominium = db.get(Condominium, condominium_id)
    if condominium is None or not access.is_manager(db, user, condominium.id):
        raise ApiError(404, ErrorCode.NOT_FOUND, "Not found")
    return condominium
