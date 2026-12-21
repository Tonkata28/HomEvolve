"""Tables for buildings and who belongs to them.

Structure:  building → entrances → units (apartments).
Management: a condominium ("етажна собственост") is the whole building or one or more
            entrances. It has its own managers, join code, money and meetings.
People:     a person may or may not have an account (owners from the house book who never
            registered still pay). Ownerships and occupancies link people to units over time.
"""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Timestamp
from app.db import Base, utcnow


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created_at() -> Mapped[datetime]:
    # Python fills it in UTC. The database default stays for rows written by hand, but PostgreSQL's
    # current_timestamp follows the server's time zone, which is not always UTC.
    return mapped_column(Timestamp, default=utcnow, server_default=func.current_timestamp())


class ManagementMode(enum.StrEnum):
    TOGETHER = "TOGETHER"  # one condominium for the whole building
    SEPARATE = "SEPARATE"  # each entrance is managed on its own


class CondominiumStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    AWAITING_MANAGER = "AWAITING_MANAGER"  # entrance without a manager yet
    DISPUTED = "DISPUTED"  # two people claim to manage it; money is frozen


class MemberRole(enum.StrEnum):
    MANAGER = "MANAGER"
    CONTROLLER = "CONTROLLER"
    CASHIER = "CASHIER"


class OccupancyKind(enum.StrEnum):
    TENANT = "TENANT"
    RESIDENT = "RESIDENT"  # lives there without renting, e.g. a family member


class JoinRole(enum.StrEnum):
    OWNER = "OWNER"
    TENANT = "TENANT"


class RequestStatus(enum.StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class Building(Base):
    __tablename__ = "buildings"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String)
    address: Mapped[str] = mapped_column(String)  # street and number, e.g. "ул. Липа 12"
    city: Mapped[str] = mapped_column(String)
    # One of the 28 regions (app/providers/regions.py); None until known. Picks the „Услуги“ shown.
    region: Mapped[str | None] = mapped_column(String)
    postal_code: Mapped[str | None] = mapped_column(String)
    photo_url: Mapped[str | None] = mapped_column(String)  # "/images/<id>" (app/images)
    photo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    management_mode: Mapped[ManagementMode] = mapped_column(Enum(ManagementMode, name="ManagementMode"))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    # Deleted by its manager: nobody belongs to it any more, but its money and history stay.
    deleted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    deleted_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    entrances: Mapped[list["Entrance"]] = relationship(
        back_populates="building", order_by="Entrance.sort_order"
    )


class Entrance(Base):
    __tablename__ = "entrances"
    __table_args__ = (UniqueConstraint("building_id", "name"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String)  # "А", "Б"
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # The condominium that manages this entrance. One entrance belongs to exactly one.
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="RESTRICT"), index=True
    )

    building: Mapped[Building] = relationship(back_populates="entrances")
    condominium: Mapped["Condominium"] = relationship(back_populates="entrances")
    units: Mapped[list["Unit"]] = relationship(back_populates="entrance", order_by="Unit.sort_order")


class Condominium(Base):
    __tablename__ = "condominiums"

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[CondominiumStatus] = mapped_column(Enum(CondominiumStatus, name="CondominiumStatus"))
    # Residents type this to find the building. Many uses; every request still needs approval.
    join_code: Mapped[str] = mapped_column(String, unique=True)
    # The last cash receipt number given out; the next receipt takes this + 1 (no gaps, FIN10).
    last_receipt_number: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = _created_at()

    building: Mapped[Building] = relationship()
    entrances: Mapped[list[Entrance]] = relationship(
        back_populates="condominium", order_by="Entrance.sort_order"
    )


class Unit(Base):
    """A separately owned part of the building; for now always an apartment."""

    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("entrance_id", "number"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    entrance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("entrances.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[str] = mapped_column(String)  # "12", "12А"
    floor: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # From the book of the condominium (ЗУЕС чл. 7, ал. 2, т. 1-2), entered by the manager.
    # Empty until known: a guess would be worse than nothing, since fees and quorums use them.
    purpose: Mapped[str | None] = mapped_column(String)  # see UnitPurpose in schemas.py
    area_m2: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))  # застроена площ
    ideal_parts: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))  # % of the common parts
    # How the unit is used, for fees split by people (ЗУЕС чл. 51); see UnitUsage.
    usage: Mapped[str] = mapped_column(String, default="LIVED_IN", server_default="LIVED_IN")
    usage_multiplier: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))  # 3-5 for BUSINESS (ал. 5)
    agreements: Mapped[str | None] = mapped_column(String)  # owner and user about common parts (т. 7)

    entrance: Mapped[Entrance] = relationship(back_populates="units")


class Person(Base):
    """Someone who owns or lives in a unit. Linked to an account only if they registered."""

    __tablename__ = "people"
    __table_args__ = (Index("people_representative_idx", "representative_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), unique=True
    )
    full_name: Mapped[str] = mapped_column(String)
    # First day of the birth month. Only month and year are kept: enough to know who is under 6
    # (ЗУЕС чл. 51, ал. 2) without storing a full date of birth.
    birth_month: Mapped[date | None] = mapped_column(Date)
    # A company that owns a unit (ЗУЕС чл. 7, ал. 2, т. 3): name in full_name, ЕИК/БУЛСТАТ, e-mail.
    kind: Mapped[str] = mapped_column(String, default="PERSON", server_default="PERSON")
    eik: Mapped[str | None] = mapped_column(String)
    email: Mapped[str | None] = mapped_column(String)
    # For a company: the person with an account who acts for it (чл. 14, ал. 2).
    representative_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="SET NULL"), index=False
    )
    created_at: Mapped[datetime] = _created_at()


class Membership(Base):
    """A role in a condominium: manager, controller or cashier."""

    __tablename__ = "memberships"
    __table_args__ = (Index("memberships_person_idx", "person_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="CASCADE")
    )
    role: Mapped[MemberRole] = mapped_column(Enum(MemberRole, name="MemberRole"))
    started_at: Mapped[datetime] = _created_at()
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)  # set when the role ends; history stays

    person: Mapped[Person] = relationship()


class Ownership(Base):
    __tablename__ = "ownerships"
    __table_args__ = (Index("ownerships_person_idx", "person_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="CASCADE")
    )
    # False for an owner who does not live there (rents it out): not counted in fees by people.
    lives_here: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    started_at: Mapped[datetime] = _created_at()
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)

    unit: Mapped[Unit] = relationship()
    person: Mapped[Person] = relationship()


class UnitUsage(enum.StrEnum):
    """ЗУЕС чл. 51: how a unit pays when fees are split by people."""

    LIVED_IN = "LIVED_IN"  # by the people who live there (ал. 1)
    EMPTY = "EMPTY"  # nobody lives there: as one person (ал. 9, т. 1)
    SHORT_STAY = "SHORT_STAY"  # used up to 30 days a year: as one person (ал. 1)
    BUSINESS = "BUSINESS"  # work with outside visitors, short-term rent: 3-5 times (ал. 5)


class AnimalKind(enum.StrEnum):
    DOG = "DOG"
    CAT = "CAT"
    OTHER = "OTHER"


class UnitAnimal(Base):
    """An animal that is walked outside (ЗУЕС чл. 7, ал. 6).

    It counts as one more person in five costs (чл. 51, ал. 7).
    """

    __tablename__ = "unit_animals"
    __table_args__ = (Index("unit_animals_unit_idx", "unit_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String)  # AnimalKind
    name: Mapped[str | None] = mapped_column(String)
    passport: Mapped[str | None] = mapped_column(String)  # optional: many owners do not have it at hand
    created_at: Mapped[datetime] = _created_at()
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)


class Absence(Base):
    """Months in which a person does not use the unit (ЗУЕС чл. 7, ал. 2, т. 5): not counted then."""

    __tablename__ = "absences"
    __table_args__ = (
        CheckConstraint("to_month >= from_month", name="absences_order"),
        Index("absences_unit_idx", "unit_id"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"))
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="CASCADE")
    )
    from_month: Mapped[date] = mapped_column(Date)  # first day of the first month away
    to_month: Mapped[date] = mapped_column(Date)  # first day of the last month away
    created_at: Mapped[datetime] = _created_at()

    person: Mapped[Person] = relationship()


class Occupancy(Base):
    """Someone living in a unit they do not own: a tenant or a family member."""

    __tablename__ = "occupancies"
    __table_args__ = (Index("occupancies_person_idx", "person_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="CASCADE")
    )
    kind: Mapped[OccupancyKind] = mapped_column(Enum(OccupancyKind, name="OccupancyKind"))
    started_at: Mapped[datetime] = _created_at()
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)

    unit: Mapped[Unit] = relationship()
    person: Mapped[Person] = relationship()


class JoinRequest(Base):
    """'I own / rent this unit, let me in.' Decided by the manager or by the unit's owner."""

    __tablename__ = "join_requests"
    __table_args__ = (
        # One open request per person and unit; asking twice is pointless.
        Index(
            "join_requests_one_pending_idx",
            "user_id",
            "unit_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
        Index("join_requests_condominium_status_idx", "condominium_id", "status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE")
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("units.id", ondelete="CASCADE"))
    role: Mapped[JoinRole] = mapped_column(Enum(JoinRole, name="JoinRole"))
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus, name="RequestStatus"))
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = _created_at()

    unit: Mapped[Unit] = relationship()
    condominium: Mapped[Condominium] = relationship()


class BankAccount(Base):
    """Where the residents of a condominium pay. Changing it notifies everyone (later)."""

    __tablename__ = "bank_accounts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    # Exactly as the bank has it: the payer's bank compares it with the IBAN.
    holder: Mapped[str] = mapped_column(String)
    iban: Mapped[str] = mapped_column(String)  # stored without spaces
    bank_name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = _created_at()
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)  # replaced by a newer account


class ManagerInvite(Base):
    """A one-time personal link that makes someone the manager of an entrance without one."""

    __tablename__ = "manager_invites"

    id: Mapped[uuid.UUID] = _uuid_pk()
    condominium_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("condominiums.id", ondelete="CASCADE"), index=True
    )
    # SHA-256 of the secret in the link; the link itself is never stored.
    token_hash: Mapped[str] = mapped_column(String, unique=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    used_at: Mapped[datetime | None] = mapped_column(Timestamp)
    used_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()

    condominium: Mapped[Condominium] = relationship()


class SupportCategory(enum.StrEnum):
    LIFT = "LIFT"  # lift service
    DOORS = "DOORS"  # entrance doors, intercom, locks
    EMERGENCY = "EMERGENCY"  # water, electricity, gas: who to call when something breaks
    OTHER = "OTHER"


class SupportContact(Base):
    """ "Поддръжка и контакти": who to call about the building. The manager enters them."""

    __tablename__ = "support_contacts"

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE"), index=True
    )
    category: Mapped[SupportCategory] = mapped_column(Enum(SupportCategory, name="SupportCategory"))
    name: Mapped[str] = mapped_column(String)  # "Асансьорна поддръжка", a company or a person
    note: Mapped[str] = mapped_column(String, default="", server_default="")  # "Дежурен 24/7"
    phone: Mapped[str | None] = mapped_column(String)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()


class ChangeAction(enum.StrEnum):
    OWNER_CONFIRMED = "OWNER_CONFIRMED"
    TENANT_CONFIRMED = "TENANT_CONFIRMED"
    REQUEST_REJECTED = "REQUEST_REJECTED"
    CONTACT_ADDED = "CONTACT_ADDED"
    CONTACT_CHANGED = "CONTACT_CHANGED"
    CONTACT_REMOVED = "CONTACT_REMOVED"
    MANAGER_INVITED = "MANAGER_INVITED"
    MANAGER_JOINED = "MANAGER_JOINED"
    UNIT_BOOK_CHANGED = "UNIT_BOOK_CHANGED"
    HOUSEHOLD_ADDED = "HOUSEHOLD_ADDED"
    HOUSEHOLD_REMOVED = "HOUSEHOLD_REMOVED"
    PERSON_CHANGED = "PERSON_CHANGED"
    ANIMAL_ADDED = "ANIMAL_ADDED"
    ANIMAL_REMOVED = "ANIMAL_REMOVED"
    ABSENCE_ADDED = "ABSENCE_ADDED"
    ABSENCE_REMOVED = "ABSENCE_REMOVED"
    UNIT_USAGE_CHANGED = "UNIT_USAGE_CHANGED"
    COMPANY_OWNER_ADDED = "COMPANY_OWNER_ADDED"
    REPRESENTATIVE_CHANGED = "REPRESENTATIVE_CHANGED"


class ChangeLog(Base):
    """ "История на промените": who changed what in the registers, when, and why.

    Rows are only ever added. The author's name is copied at the time of the change, so the
    entry still says who did it after the account is renamed or deleted.
    """

    __tablename__ = "change_log"

    id: Mapped[uuid.UUID] = _uuid_pk()
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_name: Mapped[str] = mapped_column(String)
    # Text, not a database enum: a new kind of change needs no migration.
    action: Mapped[str] = mapped_column(String)
    subject: Mapped[str] = mapped_column(String)  # "Ап. 12 · Вход А", "Асансьорна поддръжка"
    reason: Mapped[str | None] = mapped_column(String)  # optional, written by the author
    created_at: Mapped[datetime] = _created_at()
