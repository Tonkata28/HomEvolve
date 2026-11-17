"""Bulgarian names used where the server itself writes text: Stripe's payment page and the CSV export.

The app has its own copy of these names in apps/mobile/src/strings/bg.ts.
"""

from datetime import date

from app.buildings.models import Entrance, Unit
from app.finance.models import Charge, FeeCategory

CATEGORY_NAMES = {
    FeeCategory.CLEANING: "Почистване",
    FeeCategory.ELECTRICITY: "Общ ток",
    FeeCategory.ELEVATOR: "Асансьор",
    FeeCategory.MANAGEMENT: "Управление",
    FeeCategory.MAINTENANCE: "Поддръжка",
    FeeCategory.REPAIR_FUND: "Фонд „Ремонт и обновяване“",
    FeeCategory.EXTRA: "Извънредни разходи",
}

MONTH_NAMES = (
    "Януари",
    "Февруари",
    "Март",
    "Април",
    "Май",
    "Юни",
    "Юли",
    "Август",
    "Септември",
    "Октомври",
    "Ноември",
    "Декември",
)


def month_name(month: date) -> str:
    return f"{MONTH_NAMES[month.month - 1]} {month.year}"


def unit_label(unit: Unit, entrance: Entrance) -> str:
    return f"Ап. {unit.number} · Вход {entrance.name}"


def charge_line(charge: Charge, unit: str) -> str:
    """One line on the payment page, e.g. "Ноември 2026 · Почистване · Ап. 7 · Вход А"."""
    return f"{month_name(charge.period)} · {CATEGORY_NAMES[charge.category]} · {unit}"
