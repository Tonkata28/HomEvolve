"""HTTP endpoints of signals and polls. Each one only calls the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from app.auth.router import CurrentUser
from app.community import service
from app.community.schemas import (
    IssueIn,
    IssueOut,
    NoteIn,
    PollIn,
    PollOut,
    StatusIn,
    SummaryOut,
    VoteIn,
    WithdrawalIn,
    WithdrawalOut,
)
from app.db import get_db

router = APIRouter(tags=["community"])

Db = Annotated[DbSession, Depends(get_db)]


@router.get("/buildings/{building_id}/community/summary")
def summary(building_id: uuid.UUID, user: CurrentUser, db: Db) -> SummaryOut:
    return service.summary(db, user, building_id)


@router.get("/buildings/{building_id}/issues")
def issues(building_id: uuid.UUID, user: CurrentUser, db: Db, closed: bool = False) -> list[IssueOut]:
    return service.issues(db, user, building_id, closed)


@router.post("/buildings/{building_id}/issues", status_code=201)
def report(building_id: uuid.UUID, body: IssueIn, user: CurrentUser, db: Db) -> IssueOut:
    return service.report(db, user, building_id, body)


@router.get("/issues/{issue_id}")
def issue(issue_id: uuid.UUID, user: CurrentUser, db: Db) -> IssueOut:
    return service.issue(db, user, issue_id)


@router.put("/issues/{issue_id}/confirmation")
def confirm(issue_id: uuid.UUID, user: CurrentUser, db: Db) -> IssueOut:
    return service.confirm(db, user, issue_id, True)


@router.delete("/issues/{issue_id}/confirmation")
def unconfirm(issue_id: uuid.UUID, user: CurrentUser, db: Db) -> IssueOut:
    return service.confirm(db, user, issue_id, False)


@router.post("/issues/{issue_id}/status")
def set_status(issue_id: uuid.UUID, body: StatusIn, user: CurrentUser, db: Db) -> IssueOut:
    return service.set_status(db, user, issue_id, body)


@router.post("/issues/{issue_id}/notes")
def add_note(issue_id: uuid.UUID, body: NoteIn, user: CurrentUser, db: Db) -> IssueOut:
    return service.add_note(db, user, issue_id, body.text)


@router.post("/issues/{issue_id}/withdrawals", status_code=201)
def request_withdrawal(issue_id: uuid.UUID, body: WithdrawalIn, user: CurrentUser, db: Db) -> IssueOut:
    return service.request_withdrawal(db, user, issue_id, body.reason)


@router.get("/buildings/{building_id}/withdrawals")
def withdrawals(building_id: uuid.UUID, user: CurrentUser, db: Db) -> list[WithdrawalOut]:
    return service.withdrawals(db, user, building_id)


@router.post("/withdrawals/{withdrawal_id}/approve")
def approve(withdrawal_id: uuid.UUID, user: CurrentUser, db: Db) -> WithdrawalOut:
    return service.decide_withdrawal(db, user, withdrawal_id, True)


@router.post("/withdrawals/{withdrawal_id}/reject")
def reject(withdrawal_id: uuid.UUID, user: CurrentUser, db: Db) -> WithdrawalOut:
    return service.decide_withdrawal(db, user, withdrawal_id, False)


@router.get("/buildings/{building_id}/polls")
def polls(building_id: uuid.UUID, user: CurrentUser, db: Db) -> list[PollOut]:
    return service.polls(db, user, building_id)


@router.post("/buildings/{building_id}/polls", status_code=201)
def create_poll(building_id: uuid.UUID, body: PollIn, user: CurrentUser, db: Db) -> PollOut:
    return service.create_poll(db, user, building_id, body)


@router.post("/polls/{poll_id}/vote")
def vote(poll_id: uuid.UUID, body: VoteIn, user: CurrentUser, db: Db) -> PollOut:
    return service.vote(db, user, poll_id, body.option_id)


@router.post("/polls/{poll_id}/close")
def close_poll(poll_id: uuid.UUID, user: CurrentUser, db: Db) -> PollOut:
    return service.close_poll(db, user, poll_id)
