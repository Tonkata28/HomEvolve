"""The text of a push message, in the person's language.

The bell's list is written by the app (NotificationsScreen.tsx, `describe` and `target`); a push
message is shown by the phone or browser itself, before the app opens, so the server writes the same
sentences here. Keep the two in step when a kind or its wording changes.
"""

from datetime import UTC, date, datetime
from typing import Any

from app.db import SOFIA

MONTHS = {
    "bg": [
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
    ],  # fmt: skip
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],  # fmt: skip
}

MEETING_KINDS = {
    "bg": {
        "GENERAL": "Общо събрание",
        "EXTRAORDINARY": "Извънредно общо събрание",
        "DISCUSSION": "Обсъждане",
    },
    "en": {
        "GENERAL": "General meeting",
        "EXTRAORDINARY": "Extraordinary general meeting",
        "DISCUSSION": "Discussion",
    },
}

TEXT = {
    "bg": {
        "chatMessage": "Ново съобщение от {}",
        "chatAttachment": "Прикачен файл",
        "pollDeadlineTitle": "Анкетата приключва скоро: {}",
        "issueCreated": "Нов сигнал: {}",
        "feeCharged": "Нови начислени такси",
        "poll": "Нова анкета: {}",
        "pollDeadline": "Краен срок: {}",
        "meeting": "Покана за {}",
        "meetingCancelled": "Отменено: {}",
        "protocol": "Публикуван протокол",
        "protocolDetail": "{} от {}",
        "issueInProgress": "Сигналът ти е в процес",
        "issueResolved": "Сигналът ти е решен",
        "withdrawalApproved": "Сигналът ти е оттеглен",
        "withdrawalRejected": "Оттеглянето на сигнала е отказано",
        "joinRequest": "Нова заявка за присъединяване",
        "joinRequestDetail": "{} · ап. {}, вход {} · {}",
        "owner": "собственик",
        "tenant": "наемател",
        "joinApproved": "Заявката ти е одобрена",
        "joinRejected": "Заявката ти е отказана",
        "joinDetail": "Ап. {}, вход {}",
        "announcement": "Обявление от управлението",
        "cashReceipt": "Отчетено плащане в брой",
        "cashReceiptDetail": "{} · разписка {} · въведе {}",
        "payment": "Плащането е прието",
        "buildingDeleted": "{} е изтрита от приложението",
        "buildingDeletedBy": "Изтри я домоуправителят {}",
        "houseBookDue": "Попълни досието на обекта",
        "houseBookDueDetail": (
            "Ап. {} · Вход {}: данните за домовата книга се подават до {} (ЗУЕС чл. 7, ал. 3)"
        ),
        "feeReminder": "Напомняне за неплатени такси",
        "feeReminderDetail": "{} · {} · от {}",
        "feeReminderAuto": "{} · {} · автоматично напомняне",
        "issueNote": "Ново по сигнала ти: {}",
        "issueConfirmed": "{} потвърди сигнала ти",
        "withdrawalRequested": "Заявка за оттегляне на сигнал",
        "pollClosed": "Анкетата приключи: {}",
        "pollResults": "Виж резултатите",
        "meetingSoon": "Скоро започва: {}",
        "online": "онлайн",
        "meetingStarted": "Започна: {}",
        "meetingJoin": "Влез във видеосрещата",
        "expenseAdded": "Нов разход: {}",
        "expenseDisputed": "Оспорен разход: {}",
        "expenseApproved": "Контрольорът одобри разход",
        "expenseRejected": "Контрольорът отхвърли разход",
        "cashCheck": "Проверка на касата",
        "cashCheckOk": "Без нарушения · провери {}",
        "cashCheckViolation": "Установено нарушение · провери {}",
        "controllerAppointed": "Избран си за контрольор",
        "by": "от {}",
        "feeRulesChanged": "Месечните такси се променят",
        "fromMonth": "от {}",
        "documentAdded": "Нов документ: {}",
        "offerTopic": "Събират се оферти: {}",
        "offerAdded": "Нова оферта: {}",
        "offerChosen": "Избрана оферта: {}",
        "groupAdded": "{} те добави в група",
        "chatMention": "{} те спомена",
        "chatReaction": "{} реагира с {} на съобщението ти",
        "fallback": "Ново известие",
    },
    "en": {
        "chatMessage": "New message from {}",
        "chatAttachment": "Attachment",
        "pollDeadlineTitle": "Poll closing soon: {}",
        "issueCreated": "New report: {}",
        "feeCharged": "New fees charged",
        "poll": "New poll: {}",
        "pollDeadline": "Deadline: {}",
        "meeting": "Invitation to {}",
        "meetingCancelled": "Cancelled: {}",
        "protocol": "Minutes published",
        "protocolDetail": "{} of {}",
        "issueInProgress": "Your report is in progress",
        "issueResolved": "Your report is resolved",
        "withdrawalApproved": "Your report was withdrawn",
        "withdrawalRejected": "Withdrawing the report was refused",
        "joinRequest": "New request to join",
        "joinRequestDetail": "{} · apt {}, entrance {} · {}",
        "owner": "owner",
        "tenant": "tenant",
        "joinApproved": "Your request was approved",
        "joinRejected": "Your request was refused",
        "joinDetail": "Apt {}, entrance {}",
        "announcement": "Announcement from the management",
        "cashReceipt": "Cash payment recorded",
        "cashReceiptDetail": "{} · receipt {} · entered by {}",
        "payment": "Payment received",
        "buildingDeleted": "{} was deleted from the app",
        "buildingDeletedBy": "Deleted by the manager {}",
        "houseBookDue": "Fill in the unit dossier",
        "houseBookDueDetail": (
            "Apt {} · Entrance {}: the house book data is due by {} (Condominium Act, art. 7(3))"
        ),
        "feeReminder": "Reminder about unpaid fees",
        "feeReminderDetail": "{} · {} · from {}",
        "feeReminderAuto": "{} · {} · automatic reminder",
        "issueNote": "Update on your report: {}",
        "issueConfirmed": "{} confirmed your report",
        "withdrawalRequested": "Request to withdraw a report",
        "pollClosed": "Poll closed: {}",
        "pollResults": "See the results",
        "meetingSoon": "Starting soon: {}",
        "online": "online",
        "meetingStarted": "Started: {}",
        "meetingJoin": "Join the video meeting",
        "expenseAdded": "New expense: {}",
        "expenseDisputed": "Expense disputed: {}",
        "expenseApproved": "The controller approved an expense",
        "expenseRejected": "The controller rejected an expense",
        "cashCheck": "Cash check",
        "cashCheckOk": "No issues found · checked by {}",
        "cashCheckViolation": "A violation was found · checked by {}",
        "controllerAppointed": "You were made the controller",
        "by": "by {}",
        "feeRulesChanged": "The monthly fees are changing",
        "fromMonth": "from {}",
        "documentAdded": "New document: {}",
        "offerTopic": "Collecting offers: {}",
        "offerAdded": "New offer: {}",
        "offerChosen": "Offer chosen: {}",
        "groupAdded": "{} added you to a group",
        "chatMention": "{} mentioned you",
        "chatReaction": "{} reacted {} to your message",
        "fallback": "New notification",
    },
}


def message(kind: str, params: dict[str, Any], building_name: str, lang: str) -> tuple[str, str]:
    """(title, body) for one notification. The building's name ends the body."""
    lang = lang if lang in TEXT else "bg"
    n = TEXT[lang]

    def text(key: str) -> str:
        value = params.get(key)
        return "" if value is None else str(value)

    def kind_name() -> str:
        name = MEETING_KINDS[lang].get(text("kind"), text("kind"))
        return name.lower()

    title, detail = n["fallback"], ""
    match kind:
        case "CHAT_MESSAGE":
            title = n["chatMessage"].format(text("author"))
            detail = text("text") or n["chatAttachment"]
        case "CHAT_MENTION":
            title = n["chatMention"].format(text("author"))
            detail = text("text")
        case "CHAT_REACTION":
            title = n["chatReaction"].format(text("author"), text("emoji"))
            detail = text("text") or n["chatAttachment"]
        case "ISSUE_CREATED":
            title = n["issueCreated"].format(text("title"))
            detail = text("author")
        case "FEE_CHARGED":
            title = n["feeCharged"]
            detail = f"{_euro(_int(params.get('amountCents')), lang)} · {_month_year(text('period'), lang)}"
        case "POLL" | "POLL_DEADLINE":
            title = n["pollDeadlineTitle" if kind == "POLL_DEADLINE" else "poll"].format(text("question"))
            detail = n["pollDeadline"].format(_day_month(text("closesAt"), lang))
        case "MEETING":
            name = kind_name()
            # "an extraordinary ...", "a general ..."
            if lang == "en":
                name = f"{'an' if name[:1] in 'aeiou' else 'a'} {name}"
            title = n["meeting"].format(name)
            detail = f"{_day_month_time(text('startsAt'), lang)} · {text('place')}"
        case "MEETING_CANCELLED":
            title = n["meetingCancelled"].format(kind_name())
            detail = _day_month_time(text("startsAt"), lang)
        case "PROTOCOL":
            title = n["protocol"]
            name = MEETING_KINDS[lang].get(text("kind"), text("kind"))
            detail = n["protocolDetail"].format(name, _day_month(text("startsAt"), lang))
        case "ISSUE_STATUS":
            title = n["issueResolved"] if text("status") == "RESOLVED" else n["issueInProgress"]
            detail = text("title")
        case "WITHDRAWAL_DECIDED":
            title = n["withdrawalApproved"] if params.get("approved") else n["withdrawalRejected"]
            detail = text("title")
        case "JOIN_REQUEST":
            title = n["joinRequest"]
            role = n["owner"] if text("role") == "OWNER" else n["tenant"]
            detail = n["joinRequestDetail"].format(text("name"), text("unit"), text("entrance"), role)
        case "JOIN_DECIDED":
            title = n["joinApproved"] if params.get("approved") else n["joinRejected"]
            detail = n["joinDetail"].format(text("unit"), text("entrance"))
        case "ANNOUNCEMENT":
            title = n["announcement"]
            detail = text("text")
        case "CASH_RECEIPT":
            title = n["cashReceipt"]
            number = f"№ {text('number').zfill(6)}"
            detail = n["cashReceiptDetail"].format(
                _euro(_int(params.get("amountCents")), lang), number, text("receivedBy")
            )
        case "PAYMENT":
            title = n["payment"]
            detail = _euro(_int(params.get("amountCents")), lang)
        case "BUILDING_DELETED":
            title = n["buildingDeleted"].format(text("buildingName"))
            detail = n["buildingDeletedBy"].format(text("by"))
        case "HOUSE_BOOK_DUE":
            title = n["houseBookDue"]
            detail = n["houseBookDueDetail"].format(text("unit"), text("entrance"), _date(text("due"), lang))
        case "FEE_REMINDER":
            title = n["feeReminder"]
            due = _euro(_int(params.get("dueCents")), lang)
            if params.get("automatic"):
                detail = n["feeReminderAuto"].format(text("unitLabel"), due)
            else:
                detail = n["feeReminderDetail"].format(text("unitLabel"), due, text("managerName"))
        case "ISSUE_NOTE":
            title = n["issueNote"].format(text("title"))
            detail = text("note")
        case "ISSUE_CONFIRMED":
            title = n["issueConfirmed"].format(text("by"))
            detail = text("title")
        case "WITHDRAWAL_REQUESTED":
            title = n["withdrawalRequested"]
            detail = f"{text('title')} · {text('author')}"
        case "POLL_CLOSED":
            title = n["pollClosed"].format(text("question"))
            detail = n["pollResults"]
        case "MEETING_SOON":
            title = n["meetingSoon"].format(kind_name())
            place = n["online"] if params.get("online") and not text("place") else text("place")
            detail = f"{_day_month_time(text('startsAt'), lang)} · {place}"
        case "MEETING_STARTED":
            title = n["meetingStarted"].format(kind_name())
            detail = n["meetingJoin"]
        case "EXPENSE_ADDED":
            title = n["expenseAdded"].format(text("supplier"))
            detail = _euro(_int(params.get("amountCents")), lang)
        case "EXPENSE_DISPUTED":
            title = n["expenseDisputed"].format(text("supplier"))
            detail = f"{text('author')}: {text('text')}"
        case "EXPENSE_DECIDED":
            title = n["expenseApproved"] if params.get("approved") else n["expenseRejected"]
            detail = f"{text('supplier')} · {_euro(_int(params.get('amountCents')), lang)}"
        case "CASH_CHECK":
            title = n["cashCheck"]
            key = "cashCheckOk" if text("result") == "OK" else "cashCheckViolation"
            detail = n[key].format(text("by"))
        case "CONTROLLER_APPOINTED":
            title = n["controllerAppointed"]
            detail = n["by"].format(text("by"))
        case "FEE_RULES_CHANGED":
            title = n["feeRulesChanged"]
            detail = n["fromMonth"].format(_month_year(text("starts"), lang))
        case "DOCUMENT_ADDED":
            title = n["documentAdded"].format(text("title"))
        case "OFFER_TOPIC":
            title = n["offerTopic"].format(text("title"))
        case "OFFER_ADDED" | "OFFER_CHOSEN":
            title = n["offerAdded" if kind == "OFFER_ADDED" else "offerChosen"].format(text("title"))
            detail = f"{text('company')} · {_euro(_int(params.get('amountCents')), lang)}"
        case "CHAT_GROUP_ADDED":
            title = n["groupAdded"].format(text("author"))
            detail = text("name")
    # A deleted building has its name in the title already.
    body = detail if kind == "BUILDING_DELETED" or not building_name else f"{detail} · {building_name}"
    return title, body.strip(" ·")


def target(kind: str, params: dict[str, Any], building_id: str) -> str:
    """Where tapping the message leads; the same places as the bell's list."""
    building = f"/buildings/{building_id}"
    match kind:
        case "CHAT_MESSAGE" | "CHAT_GROUP_ADDED" | "CHAT_MENTION" | "CHAT_REACTION":
            return f"{building}/chat/{params.get('conversationId', '')}"
        case "ISSUE_NOTE" | "ISSUE_CONFIRMED":
            return f"{building}/community?tab=signals"
        case "WITHDRAWAL_REQUESTED":
            return f"{building}/community/withdrawals"
        case "POLL_CLOSED":
            return f"{building}/community?tab=polls"
        case "MEETING_SOON":
            return f"{building}/community?tab=meetings"
        case "MEETING_STARTED":
            return f"{building}/community/meetings/{params.get('meetingId', '')}/room"
        case "EXPENSE_ADDED" | "EXPENSE_DISPUTED" | "EXPENSE_DECIDED":
            return f"{building}/finance/expenses/{params.get('expenseId', '')}"
        case "CASH_CHECK":
            return f"{building}/finance/cash"
        case "CONTROLLER_APPOINTED" | "FEE_RULES_CHANGED":
            return f"{building}/finance"
        case "DOCUMENT_ADDED":
            return f"{building}/documents"
        case "OFFER_TOPIC" | "OFFER_ADDED" | "OFFER_CHOSEN":
            return f"{building}/documents/offers"
        case "POLL" | "POLL_DEADLINE":
            return f"{building}/community?tab=polls"
        case "MEETING" | "MEETING_CANCELLED" | "PROTOCOL":
            return f"{building}/community?tab=meetings"
        case "ISSUE_CREATED" | "ISSUE_STATUS" | "WITHDRAWAL_DECIDED":
            return f"{building}/community?tab=signals"
        case "JOIN_REQUEST":
            return f"{building}/manage/requests"
        case "JOIN_DECIDED":
            return building if params.get("approved") else "/home"
        case "ANNOUNCEMENT":
            return f"{building}/community"
        case "CASH_RECEIPT":
            return f"{building}/finance/cash/receipts/{params.get('receiptId', '')}"
        case "PAYMENT" | "FEE_REMINDER" | "FEE_CHARGED":
            return f"{building}/finance"
        case "BUILDING_DELETED":
            return "/home"
        case "HOUSE_BOOK_DUE":
            return f"{building}/building/units/{params.get('unitId', '')}/dossier"
    return building


def _int(value: object) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def _euro(cents: int, lang: str) -> str:
    """6867 → "68,67 €" in Bulgarian, "68.67 €" in English (as the app's `euro`)."""
    sign = "−" if cents < 0 else ""
    whole, part = divmod(abs(cents), 100)
    groups = f"{whole:,}"
    if lang == "bg":
        # Like bg-BG in the app: no separator in a four-digit number, a no-break space from 10 000.
        groups = str(whole) if whole < 10_000 else groups.replace(",", "\u00a0")
        return f"{sign}{groups},{part:02d} €"
    return f"{sign}{groups}.{part:02d} €"


def _local(iso: str) -> datetime | None:
    """The server stores UTC without a zone; people read Bulgarian time."""
    try:
        moment = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(SOFIA)


def _day_month(iso: str, lang: str) -> str:
    moment = _local(iso)
    if moment is None:
        return iso
    return f"{moment.day} {MONTHS[lang][moment.month - 1]}"


def _day_month_time(iso: str, lang: str) -> str:
    moment = _local(iso)
    if moment is None:
        return iso
    return f"{_day_month(iso, lang)}, {moment:%H:%M}"


def _month_year(iso: str, lang: str) -> str:
    """ "2026-12-01" → "декември 2026" / "December 2026"."""
    try:
        day = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return f"{MONTHS[lang][day.month - 1]} {day.year}"


def _date(iso: str, lang: str) -> str:
    try:
        day = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return f"{day:%d.%m.%Y} г." if lang == "bg" else f"{day:%d/%m/%Y}"
