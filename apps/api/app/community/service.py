"""Signals and polls of a building.

Signals (ISSUE01–04): any resident reports a problem; the manager moves it "нов → в работа → решен"
and writes updates; other residents confirm it ("И при мен е така"). The author may ask to withdraw
it with a reason; only the manager decides, and the history keeps every step.

Polls: an informal question for the apartments of a condominium, one vote per apartment, given by an
owner. It is not a vote of the general meeting (MEET07).
"""

import uuid
from collections.abc import Collection
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.auth.models import User
from app.buildings import access
from app.buildings.models import Condominium, Entrance, Ownership, Person, Unit
from app.chat.models import AttachmentKind, ChatAttachment
from app.community.models import (
    Issue,
    IssueConfirmation,
    IssueEvent,
    IssueEventKind,
    IssueStatus,
    IssueWithdrawal,
    Poll,
    PollOption,
    PollVote,
    WithdrawalStatus,
)
from app.community.schemas import (
    IssueEventOut,
    IssueIn,
    IssueOut,
    PollIn,
    PollOptionOut,
    PollOut,
    PollSummaryOut,
    ProtocolDueOut,
    StatusIn,
    SummaryOut,
    WithdrawalOut,
)
from app.db import utcnow
from app.errors import ApiError, ErrorCode
from app.finance.charges import units_of
from app.notifications import service as notifications
from app.notifications.models import Notification
from app.notifications.service import Kind
from app.realtime import hub

ACTIVE = (IssueStatus.NEW, IssueStatus.IN_PROGRESS)


# --- Signals ------------------------------------------------------------------------------------


def issues(db: DbSession, user: User, building_id: uuid.UUID, closed: bool) -> list[IssueOut]:
    _require_building(db, user, building_id)
    wanted = (IssueStatus.RESOLVED, IssueStatus.WITHDRAWN) if closed else ACTIVE
    rows = db.scalars(
        select(Issue)
        .where(Issue.building_id == building_id, Issue.status.in_(wanted))
        .order_by(Issue.updated_at.desc())
    ).all()
    return [_issue_out(db, user, issue, with_history=False) for issue in rows]


def issue(db: DbSession, user: User, issue_id: uuid.UUID) -> IssueOut:
    return _issue_out(db, user, _issue(db, user, issue_id), with_history=True)


def report(db: DbSession, user: User, building_id: uuid.UUID, data: IssueIn) -> IssueOut:
    _require_building(db, user, building_id)
    entrance = None
    if data.entrance:
        entrance = db.scalar(
            select(Entrance).where(Entrance.building_id == building_id, Entrance.name == data.entrance)
        )
        if entrance is None:
            raise _invalid("entrance", "Няма такъв вход")
    if data.photo_id:
        photo = db.get(ChatAttachment, data.photo_id)
        if photo is None or photo.uploaded_by_id != user.id or photo.kind != AttachmentKind.IMAGE:
            raise _invalid("photoId", "Снимката не е намерена")
    now = utcnow()
    item = Issue(
        building_id=building_id,
        entrance_id=entrance.id if entrance else None,
        floor=data.floor,
        author_id=user.id,
        author_name=user.full_name,
        title=data.title.strip(),
        description=data.description.strip(),
        photo_id=data.photo_id,
        status=IssueStatus.NEW,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.flush()
    _event(db, item, user, IssueEventKind.CREATED, IssueStatus.NEW)
    notifications.notify(
        db,
        _managers(db, item),
        building_id,
        Kind.ISSUE_CREATED,
        {"issueId": str(item.id), "title": item.title, "author": user.full_name},
        skip=user.id,
    )
    db.commit()
    _nudge(db, building_id)
    return _issue_out(db, user, item, with_history=True)


def confirm(db: DbSession, user: User, issue_id: uuid.UUID, on: bool) -> IssueOut:
    """„И при мен е така“: one confirmation per resident, not by the author."""
    item = _issue(db, user, issue_id)
    if item.author_id == user.id or item.status not in ACTIVE:
        raise ApiError(409, ErrorCode.FORBIDDEN, "Cannot confirm")
    existing = db.scalar(
        select(IssueConfirmation).where(
            IssueConfirmation.issue_id == item.id, IssueConfirmation.user_id == user.id
        )
    )
    if on and existing is None:
        db.add(IssueConfirmation(issue_id=item.id, user_id=user.id))
        # Once per neighbour: taking it back and confirming again does not tell the author twice.
        told = db.scalar(
            select(Notification.id).where(
                Notification.kind == Kind.ISSUE_CONFIRMED.value,
                Notification.params["issueId"].astext == str(item.id),
                Notification.params["byId"].astext == str(user.id),
            )
        )
        if item.author_id and told is None:
            notifications.notify(
                db,
                [item.author_id],
                item.building_id,
                Kind.ISSUE_CONFIRMED,
                {"issueId": str(item.id), "title": item.title, "by": user.full_name, "byId": str(user.id)},
                skip=user.id,
            )
    elif not on and existing is not None:
        db.delete(existing)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # confirmed twice at the same moment: once is enough
    _nudge(db, item.building_id)
    return _issue_out(db, user, item, with_history=True)


def set_status(db: DbSession, user: User, issue_id: uuid.UUID, data: StatusIn) -> IssueOut:
    item = _issue(db, user, issue_id)
    _require_manager(db, user, item)
    if item.status not in ACTIVE:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Closed", {"_": "Сигналът вече е приключил"})
    item.status = IssueStatus(data.status)
    item.updated_at = utcnow()
    if data.note:
        item.last_update = data.note.strip()
    if item.status == IssueStatus.RESOLVED:
        item.closed_at = item.updated_at
    _event(db, item, user, IssueEventKind.STATUS, item.status, data.note)
    if item.author_id:
        notifications.notify(
            db,
            [item.author_id],
            item.building_id,
            Kind.ISSUE_STATUS,
            {"issueId": str(item.id), "title": item.title, "status": item.status.value},
            skip=user.id,
        )
    db.commit()
    _nudge(db, item.building_id)
    return _issue_out(db, user, item, with_history=True)


def add_note(db: DbSession, user: User, issue_id: uuid.UUID, text: str) -> IssueOut:
    """„Последна актуализация“: what the manager tells the residents."""
    item = _issue(db, user, issue_id)
    _require_manager(db, user, item)
    item.last_update = text.strip()
    item.updated_at = utcnow()
    _event(db, item, user, IssueEventKind.NOTE, None, item.last_update)
    if item.author_id:
        notifications.notify(
            db,
            [item.author_id],
            item.building_id,
            Kind.ISSUE_NOTE,
            {"issueId": str(item.id), "title": item.title, "note": item.last_update[:160]},
            skip=user.id,
        )
    db.commit()
    _nudge(db, item.building_id)
    return _issue_out(db, user, item, with_history=True)


def request_withdrawal(db: DbSession, user: User, issue_id: uuid.UUID, reason: str) -> IssueOut:
    """ISSUE02: only the author, only for an active signal, one pending request at a time."""
    item = _issue(db, user, issue_id)
    if item.author_id != user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the author can ask")
    if item.status not in ACTIVE:
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Closed", {"_": "Сигналът вече е приключил"})
    try:
        db.add(
            IssueWithdrawal(
                issue_id=item.id,
                requester_id=user.id,
                requester_name=user.full_name,
                reason=reason,
                status=WithdrawalStatus.PENDING,
            )
        )
        _event(db, item, user, IssueEventKind.WITHDRAWAL_REQUESTED, None, reason)
        notifications.notify(
            db,
            _managers(db, item),
            item.building_id,
            Kind.WITHDRAWAL_REQUESTED,
            {"issueId": str(item.id), "title": item.title, "author": user.full_name, "reason": reason[:160]},
            skip=user.id,
        )
        db.commit()
    except IntegrityError:
        # A request is already waiting (a second tap, or another phone): the database refused it.
        db.rollback()
        raise ApiError(
            409, ErrorCode.VALIDATION_FAILED, "Pending", {"_": "Вече има заявка за оттегляне в преглед"}
        ) from None
    _nudge(db, item.building_id)
    return _issue_out(db, user, item, with_history=True)


def withdrawals(db: DbSession, user: User, building_id: uuid.UUID) -> list[WithdrawalOut]:
    """ISSUE03: every pending request is in the manager's list, whatever the notification settings."""
    pending = db.scalars(
        select(IssueWithdrawal)
        .join(Issue, Issue.id == IssueWithdrawal.issue_id)
        .where(Issue.building_id == building_id, IssueWithdrawal.status == WithdrawalStatus.PENDING)
        .order_by(IssueWithdrawal.created_at)
    ).all()
    return [_withdrawal_out(db, w) for w in pending if _manages(db, user, w.issue)]


def decide_withdrawal(db: DbSession, user: User, withdrawal_id: uuid.UUID, approve: bool) -> WithdrawalOut:
    """ISSUE04. FOR UPDATE: if two managers decide at once, the second finds it already decided."""
    request = db.scalar(select(IssueWithdrawal).where(IssueWithdrawal.id == withdrawal_id).with_for_update())
    if request is None:
        raise _not_found()
    item = request.issue
    if not access.in_building(db, user, item.building_id) or not _manages(db, user, item):
        raise _not_found()
    if request.status != WithdrawalStatus.PENDING:
        db.rollback()
        raise ApiError(409, ErrorCode.REQUEST_NOT_PENDING, "Already decided")
    now = utcnow()
    request.status = WithdrawalStatus.APPROVED if approve else WithdrawalStatus.REJECTED
    request.reviewed_at = now
    request.reviewer_id = user.id
    if approve:
        # The signal moves to „Приключили“ as „Оттеглен“; a rejection leaves its status alone.
        item.status = IssueStatus.WITHDRAWN
        item.closed_at = item.updated_at = now
    kind = IssueEventKind.WITHDRAWAL_APPROVED if approve else IssueEventKind.WITHDRAWAL_REJECTED
    _event(db, item, user, kind, item.status if approve else None, request.reason)
    if request.requester_id:
        notifications.notify(
            db,
            [request.requester_id],
            item.building_id,
            Kind.WITHDRAWAL_DECIDED,
            {"issueId": str(item.id), "title": item.title, "approved": approve},
            skip=user.id,
        )
    db.commit()
    _nudge(db, item.building_id)
    return _withdrawal_out(db, request)


# --- Polls --------------------------------------------------------------------------------------


def polls(db: DbSession, user: User, building_id: uuid.UUID) -> list[PollOut]:
    _require_building(db, user, building_id)
    condominiums = db.scalars(select(Condominium).where(Condominium.building_id == building_id)).all()
    mine = [c.id for c in condominiums if access.is_member(db, user, c.id)]
    rows = db.scalars(
        select(Poll).where(Poll.condominium_id.in_(mine)).order_by(Poll.created_at.desc())
    ).all()
    now = utcnow()
    # Open polls first (soonest deadline first), then closed ones, newest first.
    rows = sorted(
        rows,
        key=lambda p: (_closed(p, now), p.closes_at if not _closed(p, now) else -p.created_at.timestamp()),
    )
    return [_poll_out(db, user, p) for p in rows]


def awaiting_my_vote(db: DbSession, user: User, condominium_ids: Collection[uuid.UUID]) -> list[Poll]:
    """Open polls where I own a unit and have not voted yet, soonest deadline first („Актуално“).

    The same rule as can_vote and my_option_id in _poll_out, for many condominiums in one query.
    """
    owner = exists().where(
        Entrance.condominium_id == Poll.condominium_id,
        Unit.entrance_id == Entrance.id,
        Ownership.unit_id == Unit.id,
        Ownership.ended_at.is_(None),
        Ownership.person_id == Person.id,
        Person.user_id == user.id,
    )
    voted = exists().where(PollVote.poll_id == Poll.id, PollVote.user_id == user.id)
    return list(
        db.scalars(
            select(Poll)
            .where(
                Poll.condominium_id.in_(condominium_ids),
                Poll.closed_at.is_(None),
                Poll.closes_at > utcnow(),
                owner,
                ~voted,
            )
            .order_by(Poll.closes_at)
        )
    )


def create_poll(db: DbSession, user: User, building_id: uuid.UUID, data: PollIn) -> PollOut:
    condominium = _managed_condominium(db, user, building_id, data.condominium_id)
    poll = Poll(
        condominium_id=condominium.id,
        building_id=building_id,
        question=data.question.strip(),
        closes_at=utcnow() + timedelta(days=data.days),
        created_by_id=user.id,
        created_by_name=user.full_name,
    )
    db.add(poll)
    db.flush()
    db.add_all([PollOption(poll_id=poll.id, text=text, position=i) for i, text in enumerate(data.options)])
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, condominium.id),
        building_id,
        Kind.POLL,
        {"pollId": str(poll.id), "question": poll.question, "closesAt": poll.closes_at.isoformat()},
        skip=user.id,
    )
    db.commit()
    _nudge(db, building_id)
    return _poll_out(db, user, poll)


def vote(db: DbSession, user: User, poll_id: uuid.UUID, option_id: uuid.UUID) -> PollOut:
    """One vote per apartment. My vote counts for each of my apartments that a co-owner has not voted for;
    I may change my own votes until the poll closes."""
    poll = _poll(db, user, poll_id)
    if _closed(poll, utcnow()):
        raise ApiError(409, ErrorCode.VALIDATION_FAILED, "Closed", {"_": "Анкетата е приключила"})
    if option_id not in {o.id for o in poll.options}:
        raise _invalid("optionId", "Няма такъв отговор")
    units = _my_units(db, user, poll.condominium_id)
    if not units:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only owners vote", {"_": "Гласуват собствениците"})
    for unit_id in units:
        existing = db.scalar(select(PollVote).where(PollVote.poll_id == poll.id, PollVote.unit_id == unit_id))
        if existing is None:
            db.add(PollVote(poll_id=poll.id, unit_id=unit_id, option_id=option_id, user_id=user.id))
        elif existing.user_id == user.id:
            existing.option_id = option_id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # a co-owner voted for the same apartment at the same moment; theirs stays
    _nudge(db, poll.building_id)
    return _poll_out(db, user, poll)


def close_poll(db: DbSession, user: User, poll_id: uuid.UUID) -> PollOut:
    poll = _poll(db, user, poll_id)
    if not access.is_manager(db, user, poll.condominium_id):
        raise _not_found()
    if poll.closed_at is None:
        poll.closed_at = utcnow()
        notify_poll_closed(db, poll, skip=user.id)
        db.commit()
        _nudge(db, poll.building_id)
    return _poll_out(db, user, poll)


def notify_poll_closed(db: DbSession, poll: Poll, skip: uuid.UUID | None = None) -> None:
    """The results are in: everyone who could vote hears it. The caller commits."""
    notifications.notify(
        db,
        notifications.condominium_user_ids(db, poll.condominium_id),
        poll.building_id,
        Kind.POLL_CLOSED,
        {"pollId": str(poll.id), "question": poll.question},
        skip=skip,
    )


# --- The manager's overview ----------------------------------------------------------------------


def summary(db: DbSession, user: User, building_id: uuid.UUID) -> SummaryOut:
    from app.chat import service as chat
    from app.meetings.models import Meeting, Protocol, ProtocolStatus

    if not chat.manages_building(db, user, building_id):
        raise _not_found()
    active = db.scalars(select(Issue).where(Issue.building_id == building_id, Issue.status.in_(ACTIVE))).all()
    mine = [i for i in active if _manages(db, user, i)]
    now = utcnow()
    managed = [
        c
        for c in db.scalars(select(Condominium.id).where(Condominium.building_id == building_id))
        if access.is_manager(db, user, c)
    ]
    open_polls = db.scalars(
        select(Poll).where(Poll.condominium_id.in_(managed), Poll.closed_at.is_(None), Poll.closes_at > now)
    ).all()
    due = []
    for meeting in db.scalars(
        select(Meeting)
        .where(Meeting.condominium_id.in_(managed), Meeting.starts_at <= now, Meeting.cancelled_at.is_(None))
        .order_by(Meeting.starts_at.desc())
    ):
        record = db.scalar(select(Protocol).where(Protocol.meeting_id == meeting.id))
        if record is None or record.status != ProtocolStatus.PUBLISHED:
            due.append(
                ProtocolDueOut(
                    meeting_id=meeting.id,
                    kind=meeting.kind,
                    starts_at=_utc(meeting.starts_at),
                    draft=record is not None,
                )
            )
    conv = chat._building_chat(db, building_id)
    return SummaryOut(
        new_issues=sum(1 for i in mine if i.status == IssueStatus.NEW),
        issues_in_progress=sum(1 for i in mine if i.status == IssueStatus.IN_PROGRESS),
        withdrawals=len(withdrawals(db, user, building_id)),
        polls=[
            PollSummaryOut(
                id=p.id,
                question=p.question,
                voted_units=_poll_out(db, user, p).voted_units,
                total_units=len(units_of(db, p.condominium_id)),
                closes_at=_utc(p.closes_at),
            )
            for p in open_polls
        ],
        protocols=due,
        building_chat_id=conv.id,
        building_chat_members=len(access.building_user_ids(db, building_id)),
    )


# --- Helpers ------------------------------------------------------------------------------------


def _issue_out(db: DbSession, user: User, item: Issue, with_history: bool) -> IssueOut:
    entrance = db.get(Entrance, item.entrance_id) if item.entrance_id else None
    confirmations = db.scalar(
        select(func.count()).select_from(IssueConfirmation).where(IssueConfirmation.issue_id == item.id)
    )
    confirmed = bool(
        db.scalar(
            select(IssueConfirmation.id).where(
                IssueConfirmation.issue_id == item.id, IssueConfirmation.user_id == user.id
            )
        )
    )
    mine = item.author_id == user.id
    latest = (
        db.scalar(
            select(IssueWithdrawal)
            .where(IssueWithdrawal.issue_id == item.id, IssueWithdrawal.requester_id == user.id)
            .order_by(IssueWithdrawal.created_at.desc())
        )
        if mine
        else None
    )
    active = item.status in ACTIVE
    history = []
    if with_history:
        events = db.scalars(
            select(IssueEvent).where(IssueEvent.issue_id == item.id).order_by(IssueEvent.created_at)
        )
        history = [
            IssueEventOut(
                kind=e.kind,
                status=e.status,
                text=e.text,
                user_name=e.user_name,
                created_at=_utc(e.created_at),
            )
            for e in events
        ]
    return IssueOut(
        id=item.id,
        title=item.title,
        description=item.description,
        status=item.status,
        entrance=entrance.name if entrance else None,
        floor=item.floor,
        author_name=item.author_name,
        mine=mine,
        photo_id=item.photo_id,
        last_update=item.last_update,
        confirmations=confirmations,
        confirmed_by_me=confirmed,
        withdrawal=latest.status if latest else None,
        can_confirm=active and not mine,
        can_withdraw=active and mine and not (latest and latest.status == WithdrawalStatus.PENDING),
        can_manage=active and _manages(db, user, item),
        created_at=_utc(item.created_at),
        updated_at=_utc(item.updated_at),
        history=history,
    )


def _withdrawal_out(db: DbSession, request: IssueWithdrawal) -> WithdrawalOut:
    return WithdrawalOut(
        id=request.id,
        issue_id=request.issue_id,
        issue_title=request.issue.title,
        requester_name=request.requester_name,
        reason=request.reason,
        status=request.status,
        confirmations=db.scalar(
            select(func.count())
            .select_from(IssueConfirmation)
            .where(IssueConfirmation.issue_id == request.issue_id)
        ),
        created_at=_utc(request.created_at),
    )


def _poll_out(db: DbSession, user: User, poll: Poll) -> PollOut:
    now = utcnow()
    closed = _closed(poll, now)
    votes = db.execute(
        select(PollVote.option_id, func.count())
        .where(PollVote.poll_id == poll.id)
        .group_by(PollVote.option_id)
    ).all()
    counts = dict(votes)
    my_units = _my_units(db, user, poll.condominium_id)
    my_vote = db.scalar(
        select(PollVote.option_id).where(PollVote.poll_id == poll.id, PollVote.user_id == user.id)
    )
    manager = access.is_manager(db, user, poll.condominium_id)
    show = closed or my_vote is not None or manager
    return PollOut(
        id=poll.id,
        question=poll.question,
        options=[
            PollOptionOut(id=o.id, text=o.text, votes=counts.get(o.id, 0) if show else None)
            for o in poll.options
        ],
        closes_at=_utc(poll.closed_at or poll.closes_at),
        closed=closed,
        voted_units=sum(counts.values()),
        total_units=len(units_of(db, poll.condominium_id)),
        my_units=len(my_units),
        my_option_id=my_vote,
        can_vote=not closed and bool(my_units),
        can_manage=manager and not closed,
        created_by_name=poll.created_by_name,
        created_at=_utc(poll.created_at),
    )


def _my_units(db: DbSession, user: User, condominium_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(Unit.id)
            .join(Entrance, Entrance.id == Unit.entrance_id)
            .join(Ownership, Ownership.unit_id == Unit.id)
            .join(Person, Person.id == Ownership.person_id)
            .where(
                Entrance.condominium_id == condominium_id,
                Ownership.ended_at.is_(None),
                Person.user_id == user.id,
            )
            .distinct()
        )
    )


def _closed(poll: Poll, now: datetime) -> bool:
    return poll.closed_at is not None or poll.closes_at <= now


def _managers(db: DbSession, item: Issue) -> set[uuid.UUID]:
    """Who decides about the signal: the accounts for which `_manages` holds."""
    people = db.scalars(select(User).where(User.id.in_(access.building_user_ids(db, item.building_id))))
    return {person.id for person in people if _manages(db, person, item)}


def _manages(db: DbSession, user: User, item: Issue) -> bool:
    """The manager of the signal's entrance; for the whole building, any of its managers."""
    if item.entrance_id:
        entrance = db.get(Entrance, item.entrance_id)
        return access.is_manager(db, user, entrance.condominium_id)
    condominiums = db.scalars(select(Condominium.id).where(Condominium.building_id == item.building_id))
    return any(access.is_manager(db, user, c) for c in condominiums)


def _managed_condominium(
    db: DbSession, user: User, building_id: uuid.UUID, condominium_id: uuid.UUID | None
) -> Condominium:
    condominiums = db.scalars(
        select(Condominium).where(Condominium.building_id == building_id).order_by(Condominium.created_at)
    ).all()
    for condominium in condominiums:
        if (condominium_id is None or condominium.id == condominium_id) and access.is_manager(
            db, user, condominium.id
        ):
            return condominium
    raise _not_found()


def _issue(db: DbSession, user: User, issue_id: uuid.UUID) -> Issue:
    item = db.get(Issue, issue_id)
    if item is None or not access.in_building(db, user, item.building_id):
        raise _not_found()
    return item


def _poll(db: DbSession, user: User, poll_id: uuid.UUID) -> Poll:
    poll = db.get(Poll, poll_id)
    if poll is None or not access.is_member(db, user, poll.condominium_id):
        raise _not_found()
    return poll


def _require_building(db: DbSession, user: User, building_id: uuid.UUID) -> None:
    if not access.in_building(db, user, building_id):
        raise _not_found()


def _require_manager(db: DbSession, user: User, item: Issue) -> None:
    if not _manages(db, user, item):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the manager")


def _event(
    db: DbSession,
    item: Issue,
    user: User,
    kind: IssueEventKind,
    status: IssueStatus | None,
    text: str | None = None,
) -> None:
    db.add(
        IssueEvent(
            issue_id=item.id, kind=kind, status=status, text=text, user_id=user.id, user_name=user.full_name
        )
    )


def _nudge(db: DbSession, building_id: uuid.UUID) -> None:
    hub.publish(
        access.building_user_ids(db, building_id), {"type": "community", "buildingId": str(building_id)}
    )


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC)


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(400, ErrorCode.VALIDATION_FAILED, "Invalid community request", {field: message})


def _not_found() -> ApiError:
    return ApiError(404, ErrorCode.NOT_FOUND, "Not found")
