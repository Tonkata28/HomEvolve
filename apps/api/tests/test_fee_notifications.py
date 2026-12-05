"""New charges notify the unit's people once; regenerating does not notify twice."""

from sqlalchemy import select

from app.auth.models import User
from app.finance.charges import generate_month, this_month
from app.notifications.models import Notification
from app.push import sender
from tests.test_finance import add_rule, building  # noqa: F401
from tests.test_push import subscribe


def test_new_fees_notify_the_owner_and_regeneration_is_silent(client, db, building):  # noqa: F811
    owner = db.scalar(select(User).where(User.email == "georgi.fin@example.com"))
    subscribe(client, {"owner": building["owner"]}, "owner")
    assert add_rule(client, building).status_code == 201
    [notice] = list(db.scalars(select(Notification).where(Notification.user_id == owner.id)))
    assert notice.kind == "FEE_CHARGED"
    assert notice.params["unitId"] == building["unit"]
    assert notice.params["amountCents"] == 500
    [push] = sender.outbox
    assert push.payload["url"] == f"/buildings/{building['building_id']}/finance"
    sender.outbox.clear()
    assert generate_month(db, building["condo"].id, this_month()) == 0
    db.commit()
    assert sender.outbox == []
    assert len(list(db.scalars(select(Notification).where(Notification.user_id == owner.id)))) == 1
