import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowRight,
  Building2,
  Check,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Clock,
  DoorOpen,
  FileText,
  Home,
  KeyRound,
  LucideIcon,
  Plus,
  Search,
  Share2,
  ShieldCheck,
  Users,
  Wrench,
  BookUser,
  Camera,
  Download,
} from 'lucide-react';
import { ReactNode, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { BottomNav } from '../../components/BottomNav';
import { BuildingPhoto } from '../../components/BuildingPhoto';
import { PhotoPicker } from '../../components/PhotoPicker';
import { setBuildingPhoto } from '../../lib/photos';
import { BuildingHeader, ViewTabs } from '../../components/BuildingHeader';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { joinLink } from '../../config';
import { errorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { accessKey, fetchAccess } from '../access/access-api';
import { ContactSheet } from '../community/ContactsScreens';
import { Contact, fetchContacts } from '../community/chat-api';
import { fetchLibrary, libraryKey } from '../documents/documents-api';
import { shareOrCopy } from '../buildings/create/create-api';
import { ManagementView } from '../home/BuildingHomeScreen';
import { fetchHome, fetchIncoming, homeKey, incomingKey } from '../home/home-api';
import { BookChips, UnitBookSection } from './UnitBook';
import { openPdf } from '../community/meetings-api';
import {
  buildingKey,
  fetchAbout,
  fetchMyUnits,
  fetchRegister,
  About,
  areaText,
  fetchUnit,
  idealPartsText,
  initials,
  UnitPerson,
} from './building-api';

/**
 * The "Сграда" tab (Figma row 5: 693:1286 my units, 693:1439 a unit, 693:1492 its people,
 * 693:1545 the building, 693:1598 management, 693:1651 the register).
 *
 * Only what the database knows is shown: apartments have a number and a floor, so the area and
 * the ideal parts from the design appear once the house book carries them.
 */

export function BuildingScreen() {
  const { buildingId = '' } = useParams();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const [tab, setTab] = useState<'personal' | 'management' | null>(null);
  const hasPersonal = Boolean(home.data?.roles.some((r) => r.kind !== 'MANAGER'));
  const hasManagement = Boolean(home.data?.management);
  const current = tab ?? (hasPersonal ? 'personal' : 'management');

  return (
    <Section buildingId={buildingId}>
      {home.isError && <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>}
      {home.data && hasPersonal && hasManagement && <ViewTabs value={current} onChange={setTab} />}
      {home.data &&
        (current === 'personal' ? (
          <>
            <PersonalBuilding buildingId={buildingId} buildingName={home.data.building.name} />
            {!hasManagement && <ControllerRegisters buildingId={buildingId} />}
          </>
        ) : (
          <>
            <h1 className="type-title-2 mt-5 text-action">{t.building.manageTitle}</h1>
            <div className="mt-3">
              <ManagementView home={home.data} buildingId={buildingId} />
            </div>
            <Registers buildingId={buildingId} />
          </>
        ))}
    </Section>
  );
}

function PersonalBuilding({
  buildingId,
  buildingName,
}: {
  buildingId: string;
  buildingName: string;
}) {
  const mine = useQuery({
    queryKey: [...buildingKey(buildingId), 'mine'],
    queryFn: () => fetchMyUnits(buildingId),
  });
  const incoming = useQuery({ queryKey: incomingKey, queryFn: fetchIncoming });
  const access = useQuery({
    queryKey: accessKey(buildingId),
    queryFn: () => fetchAccess(buildingId),
  });
  const waiting = incoming.data?.filter((r) => r.buildingId === buildingId).length ?? 0;
  const entrances = access.data?.entrances.map((e) => e.entrance) ?? [];
  const data = mine.data;

  return (
    <>
      <h1 className="type-title-2 mt-5 text-action">{t.building.myUnits}</h1>
      {mine.isError && <FormMessage kind="error">{errorMessage(mine.error)}</FormMessage>}
      {data && data.units.length === 0 && data.pending.length === 0 && (
        <p className="type-body mt-3 rounded-xl bg-surface p-4 text-text-muted">
          {t.building.noUnits}
        </p>
      )}
      <ul className="mt-3 flex flex-col gap-3">
        {data?.units.map((unit) => (
          <li key={unit.id}>
            <Link
              to={`/buildings/${buildingId}/building/units/${unit.id}`}
              className="flex flex-col gap-3 rounded-xl bg-surface p-4"
            >
              <span className="flex items-center gap-3.5">
                <IconTile icon={Home} />
                <span className="min-w-0 flex-1">
                  <span className="type-title-3 block text-text">
                    {unit.purpose && unit.purpose !== 'APARTMENT'
                      ? `${t.building.purpose[unit.purpose]} ${unit.number}`
                      : t.building.apartment(unit.number)}
                  </span>
                  <span className="type-caption block text-text-muted">
                    {t.building.entranceFloor(unit.entrance, unit.floor)} ·{' '}
                    {t.building.relation[unit.relation]}
                  </span>
                </span>
                <Chip tone="success">{t.building.confirmed}</Chip>
                <ChevronRight
                  size={20}
                  strokeWidth={2}
                  className="shrink-0 text-action"
                  aria-hidden="true"
                />
              </span>
              <BookChips areaM2={unit.areaM2} idealParts={unit.idealParts} />
            </Link>
          </li>
        ))}
        {data?.pending.map((request) => (
          <li
            key={request.requestId}
            className="flex items-center gap-3.5 rounded-xl bg-surface p-4"
          >
            <IconTile icon={Home} tone="warning" />
            <div className="min-w-0 flex-1">
              <p className="type-title-3 text-text">{t.building.apartment(request.number)}</p>
              <p className="type-caption text-text-muted">
                {t.building.entranceRow(request.entrance)}
              </p>
            </div>
            <Chip tone="warning">{t.building.pending}</Chip>
          </li>
        ))}
      </ul>

      <Link
        to={`/buildings/${buildingId}/building/add-unit`}
        className="mt-3 flex items-center gap-3.5 rounded-xl border-2 border-dashed border-border-strong p-4"
      >
        <IconTile icon={Plus} />
        <span className="min-w-0 flex-1">
          <span className="type-title-3 block text-action">{t.building.addUnit}</span>
          <span className="type-caption block text-text-muted">{t.building.addUnitText}</span>
        </span>
      </Link>

      <List className="mt-3">
        {waiting > 0 && (
          <Row
            to={`/buildings/${buildingId}/manage/requests`}
            icon={ClipboardCheck}
            title={t.building.accessRequests}
            text={t.building.accessRequestsText(waiting)}
            badge={waiting}
          />
        )}
        {entrances.length > 0 && (
          <Row
            to={`/buildings/${buildingId}/access`}
            icon={KeyRound}
            title={t.building.access}
            text={t.building.accessText(entrances)}
          />
        )}
        <Row
          to={`/buildings/${buildingId}/building/about`}
          icon={Building2}
          title={t.building.about}
          text={data ? t.building.aboutText(buildingName, data.unitCount) : buildingName}
        />
      </List>
    </>
  );
}

/**
 * The controller is not a manager but may read the register and the history (ЗУЕС чл. 7, ал. 4 и
 * чл. 24, ал. 4). The server answers only for a controller; for everyone else nothing is shown.
 */
function ControllerRegisters({ buildingId }: { buildingId: string }) {
  const register = useQuery({
    queryKey: [...buildingKey(buildingId), 'register'],
    queryFn: () => fetchRegister(buildingId),
    retry: false,
  });
  if (!register.data) return null;
  return (
    <>
      <h2 className="type-title-3 mt-5 mb-2 text-text">{t.building.controllerTitle}</h2>
      <List>
        <Row
          to={`/buildings/${buildingId}/building/register`}
          icon={Building2}
          title={t.building.register}
          text={t.building.registerText(register.data.units.length)}
        />
        <Row
          to={`/buildings/${buildingId}/building/history`}
          icon={Clock}
          title={t.building.history}
          text={t.building.historyText}
        />
        <HouseBookRow buildingId={buildingId} />
      </List>
    </>
  );
}

/** „Домова книга (PDF)“: the current state of the house book, made on request (ЗУЕС чл. 7). */
function HouseBookRow({ buildingId }: { buildingId: string }) {
  const [error, setError] = useState<unknown>(null);
  return (
    <li>
      <button
        type="button"
        onClick={() => {
          setError(null);
          openPdf(`/buildings/${buildingId}/house-book.pdf`).catch(setError);
        }}
        className="flex w-full items-center gap-3.5 py-3 text-left"
      >
        <IconTile icon={FileText} />
        <div className="min-w-0 flex-1">
          <p className="type-body-strong text-text">{t.building.houseBook}</p>
          <p className="type-caption truncate text-text-muted">{t.building.houseBookText}</p>
        </div>
        <Download size={20} strokeWidth={2} className="shrink-0 text-action" aria-hidden="true" />
      </button>
      {error != null && <FormMessage kind="error">{errorMessage(error)}</FormMessage>}
    </li>
  );
}

function Registers({ buildingId }: { buildingId: string }) {
  const register = useQuery({
    queryKey: [...buildingKey(buildingId), 'register'],
    queryFn: () => fetchRegister(buildingId),
  });
  return (
    <>
      <h2 className="type-title-3 mt-5 mb-2 text-text">{t.building.registers}</h2>
      <List>
        <Row
          to={`/buildings/${buildingId}/building/register`}
          icon={Building2}
          title={t.building.register}
          text={register.data ? t.building.registerText(register.data.units.length) : ''}
        />
        <Row
          to={`/buildings/${buildingId}/building/people`}
          icon={Users}
          title={t.building.peopleRegister}
          text={t.building.peopleRegisterText}
        />
        <Row
          to={`/buildings/${buildingId}/building/devices`}
          icon={KeyRound}
          title={t.building.devices}
          text={t.building.devicesText}
        />
        <Row
          to={`/buildings/${buildingId}/manage/entrances`}
          icon={DoorOpen}
          title={t.building.entrancesAndManagers}
          text={t.building.entrancesAndManagersText}
        />
        <Row
          to={`/buildings/${buildingId}/building/about`}
          icon={Camera}
          title={t.building.buildingPhoto}
          text={t.building.buildingPhotoText}
        />
        <Row
          to={`/buildings/${buildingId}/building/history`}
          icon={Clock}
          title={t.building.history}
          text={t.building.historyText}
        />
        <HouseBookRow buildingId={buildingId} />
      </List>
    </>
  );
}

/** One apartment (693:1439). Its owners and residents, and the manager, may open it. */
export function UnitScreen() {
  const { buildingId = '', unitId = '' } = useParams();
  const queryClient = useQueryClient();
  const unit = useQuery({ queryKey: ['unit', unitId], queryFn: () => fetchUnit(unitId) });
  const access = useQuery({
    queryKey: accessKey(buildingId),
    queryFn: () => fetchAccess(buildingId),
  });
  const data = unit.data;
  const canOpen = access.data?.entrances.some((e) => e.entrance === data?.entrance);
  // Everyone who lives in the unit: owners who live there too, the household and tenants.
  const living = data
    ? data.owners.filter((p) => p.livesHere).length + data.household.length + data.tenants.length
    : 0;
  const noOwner = data ? data.owners.length === 0 : false;
  const withoutProfile = data?.owners.filter((p) => !p.hasAccount) ?? [];
  const confirmed = data ? !noOwner && withoutProfile.length === 0 : false;
  const [notice, setNotice] = useState<string | null>(null);

  async function inviteOwner() {
    if (!data?.joinCode) return;
    const home = queryClient.getQueryData<{ building: { name: string } }>(homeKey(buildingId));
    const result = await shareOrCopy(
      t.building.inviteOwnerText(
        home?.building.name ?? '',
        data.entrance,
        data.number,
        joinLink(data.joinCode),
      ),
    );
    if (result === 'copied') setNotice(t.building.copied);
  }

  return (
    <Section buildingId={buildingId}>
      <BackTitle
        to={`/buildings/${buildingId}/building`}
        title={data ? t.building.apartment(data.number) : t.common.loading}
      />
      {unit.isError && <FormMessage kind="error">{errorMessage(unit.error)}</FormMessage>}
      {data && (
        <>
          <section className="mt-3 rounded-xl bg-surface p-4">
            <div className="flex items-center gap-3.5">
              <IconTile icon={Home} />
              <div className="min-w-0 flex-1">
                <p className="type-title-3 text-text">
                  {t.building.entranceFloor(data.entrance, data.floor)}
                </p>
                <p className="type-caption text-text-muted">{t.building.unitNumber(data.number)}</p>
              </div>
              {confirmed ? (
                <span
                  className="flex size-7 items-center justify-center rounded-pill bg-success-bg text-success"
                  aria-label={t.building.confirmed}
                >
                  <Check size={16} strokeWidth={2.2} aria-hidden="true" />
                </span>
              ) : (
                <Chip tone="warning">{noOwner ? t.building.toCheck : t.building.noProfile}</Chip>
              )}
            </div>
            <UnitBookSection unit={data} />
            {data.owners.length > 0 && (
              <p className="type-caption mt-4 flex items-center gap-2 border-t border-border pt-3 text-text-muted">
                <Users size={16} strokeWidth={1.8} aria-hidden="true" />
                {t.building.ownership(
                  data.owners.map((p) => (p.me ? t.building.you : p.name)).join(' · '),
                )}
              </p>
            )}
          </section>
          {/* The one thing the manager can do for such a unit: invite its owner. The owner joins
              with the code, the request comes back to the manager, who checks it against the
              house book and approves (BLD03). */}
          {data.canManage && !confirmed && data.joinCode && (
            <section className="mt-3 rounded-xl bg-warning-bg p-4">
              <p className="type-body-strong text-text">
                {noOwner
                  ? t.building.noOwnerTitle
                  : t.building.withoutProfileTitle(withoutProfile.map((p) => p.name).join(', '))}
              </p>
              <p className="type-caption mt-1 text-text-muted">
                {noOwner ? t.building.noOwnerText : t.building.withoutProfileText}
              </p>
              <button
                type="button"
                onClick={() => void inviteOwner()}
                className="type-caption-strong mt-3 inline-flex h-10 items-center gap-2 rounded-pill bg-action px-4 text-action-text"
              >
                <Share2 size={16} aria-hidden="true" />
                {t.building.inviteOwner}
              </button>
              {notice && <p className="type-caption mt-2 text-success">{notice}</p>}
            </section>
          )}
          <List className="mt-3">
            <Row
              to={`/buildings/${buildingId}/building/units/${unitId}/people`}
              icon={Users}
              title={t.building.people}
              text={t.building.peopleText(data.owners.length, living)}
            />
            <Row
              to={`/buildings/${buildingId}/building/units/${unitId}/dossier`}
              icon={BookUser}
              title={t.dossier.rowTitle}
              text={t.dossier.rowText}
            />
            {canOpen && (
              <Row
                to={`/buildings/${buildingId}/access`}
                icon={KeyRound}
                title={t.building.access}
                text={t.building.accessText([data.entrance])}
              />
            )}
          </List>
        </>
      )}
    </Section>
  );
}

/** "Хора · Апартамент 12" (693:1492): owners, household and tenants; an owner can invite. */
export function UnitPeopleScreen() {
  const { buildingId = '', unitId = '' } = useParams();
  const unit = useQuery({ queryKey: ['unit', unitId], queryFn: () => fetchUnit(unitId) });
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const [notice, setNotice] = useState<string | null>(null);
  const data = unit.data;

  async function invite() {
    if (!data?.joinCode || !home.data) return;
    const how = await shareOrCopy(
      t.building.inviteText(
        home.data.building.name,
        data.entrance,
        data.number,
        joinLink(data.joinCode),
      ),
    );
    if (how === 'copied') setNotice(t.building.copied);
  }

  return (
    <Section buildingId={buildingId}>
      <BackTitle
        to={`/buildings/${buildingId}/building/units/${unitId}`}
        title={data ? t.building.peopleTitle(data.number) : t.common.loading}
      />
      {unit.isError && <FormMessage kind="error">{errorMessage(unit.error)}</FormMessage>}
      {data && (
        <>
          <People
            title={t.building.owners}
            people={data.owners}
            line={(p) => t.building.ownerLine(p.hasAccount)}
          />
          <People
            title={t.building.household}
            people={data.household}
            line={(p) => t.building.householdLine(p.hasAccount)}
          />
          <People
            title={t.building.tenants}
            people={data.tenants}
            line={(p) => t.building.tenantSince(new Date(p.since).toLocaleDateString(locale))}
          />
          {data.isOwner && data.joinCode && (
            <div className="mt-5">
              {notice && (
                <div className="mb-3">
                  <FormMessage kind="success">{notice}</FormMessage>
                </div>
              )}
              <button
                type="button"
                onClick={invite}
                className="type-body-strong h-12 w-full rounded-pill bg-action text-action-text"
              >
                {t.building.invite}
              </button>
              <p className="type-caption mt-2 text-center text-text-muted">
                {t.building.inviteHint}
              </p>
            </div>
          )}
        </>
      )}
    </Section>
  );
}

function People({
  title,
  people,
  line,
}: {
  title: string;
  people: UnitPerson[];
  line: (person: UnitPerson) => string;
}) {
  if (people.length === 0) return null;
  return (
    <section className="mt-4">
      <h2 className="type-title-3 mb-2 text-text">{title}</h2>
      <ul className="divide-y divide-border rounded-xl bg-surface px-4">
        {people.map((person) => (
          <li key={`${person.name}-${person.since}`} className="flex items-center gap-3.5 py-3">
            <span
              className="type-caption-strong flex size-10 shrink-0 items-center justify-center rounded-pill bg-action-soft text-action"
              aria-hidden="true"
            >
              {initials(person.name)}
            </span>
            <div className="min-w-0">
              <p className="type-body-strong text-text">
                {person.me ? t.building.you : person.name}
              </p>
              <p className="type-caption text-text-muted">{line(person)}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * "За сградата" (Figma 431:2360): the building with its numbers as pills, the manager's contact,
 * two tiles (Структура, Правила) and the support contacts.
 */
export function AboutScreen() {
  const { buildingId = '' } = useParams();
  const about = useQuery({
    queryKey: [...buildingKey(buildingId), 'about'],
    queryFn: () => fetchAbout(buildingId),
  });
  const library = useQuery({
    queryKey: libraryKey(buildingId),
    queryFn: () => fetchLibrary(buildingId),
  });
  const rules = library.data?.shelves.find((shelf) => shelf.key === 'RULES')?.count ?? 0;
  const data = about.data;
  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building`} title={t.building.about} />
      {about.isError && <FormMessage kind="error">{errorMessage(about.error)}</FormMessage>}
      {data && (
        <>
          <BuildingCard data={data} buildingId={buildingId} />
          {data.managers.length > 0 && (
            <List className="mt-3">
              <ManagerRows buildingId={buildingId} managers={data.managers} />
            </List>
          )}
          <div className="mt-3 grid grid-cols-2 gap-3">
            <Tile
              to={`/buildings/${buildingId}/building/structure`}
              icon={Building2}
              title={t.building.structure}
              text={t.building.structureText}
            />
            <Tile
              to={`/buildings/${buildingId}/documents/shelf/RULES`}
              icon={FileText}
              title={t.building.rules}
              text={t.building.rulesText(rules)}
            />
          </div>
          <List className="mt-3">
            <Row
              to={`/buildings/${buildingId}/building/support`}
              icon={Wrench}
              title={t.building.support}
              text={t.building.supportText}
            />
          </List>
        </>
      )}
    </Section>
  );
}

/** The building's card: icon, name, address and the numbers as three pills. */
export function BuildingCard({ data, buildingId }: { data: About; buildingId?: string }) {
  const queryClient = useQueryClient();
  return (
    <section className="mt-3 rounded-xl bg-surface p-4">
      <div className="flex items-start gap-3.5">
        {data.canManage && buildingId ? (
          // The manager taps the picture itself to change it.
          <PhotoPicker
            hasPhoto={Boolean(data.photoUrl)}
            preview={<BuildingPhoto url={data.photoUrl} size={56} />}
            onSave={async (imageId) => {
              await setBuildingPhoto(buildingId, imageId);
              await queryClient.invalidateQueries();
            }}
          />
        ) : (
          <BuildingPhoto url={data.photoUrl} size={56} />
        )}
        <div className="min-w-0">
          <p className="type-title-3 text-text">{data.name}</p>
          <p className="type-caption text-text-muted">
            {data.address}
            <br />
            {data.city}
          </p>
          {/* The manager sets the building's photo; everyone sees it in the list of buildings. */}
          {data.canManage && buildingId && (
            <PhotoPicker
              hasPhoto={Boolean(data.photoUrl)}
              onSave={async (imageId) => {
                await setBuildingPhoto(buildingId, imageId);
                await queryClient.invalidateQueries();
              }}
            />
          )}
        </div>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-2">
        {[
          t.building.entrancesCount(data.entranceCount),
          t.building.floorsCount(data.floorCount),
          t.building.unitsCount(data.unitCount),
        ].map((text) => (
          <span
            key={text}
            className="type-caption-strong rounded-pill bg-action-soft py-1.5 text-center text-action"
          >
            {text}
          </span>
        ))}
      </div>
    </section>
  );
}

/** A square tile with an icon, an arrow, a title and one line (Figma 439:7269). */
function Tile({
  to,
  icon: Icon,
  title,
  text,
}: {
  to: string;
  icon: LucideIcon;
  title: string;
  text: string;
}) {
  return (
    <Link to={to} className="flex min-h-[94px] flex-col rounded-[20px] bg-surface p-3">
      <span className="flex items-start justify-between">
        <span className="flex size-8 items-center justify-center rounded-[11px] bg-action-soft text-action">
          <Icon size={20} strokeWidth={1.7} aria-hidden="true" />
        </span>
        <ArrowRight size={17} strokeWidth={1.7} className="mt-1 text-action" aria-hidden="true" />
      </span>
      <span className="mt-1.5 text-[16px] leading-5 font-semibold text-action">{title}</span>
      <span className="text-[11px] leading-[14px] text-text-muted">{text}</span>
    </Link>
  );
}

/** "Структура на сградата" (Figma 643:2239): the building, then one tile per entrance. */
export function StructureScreen() {
  const { buildingId = '' } = useParams();
  const about = useQuery({
    queryKey: [...buildingKey(buildingId), 'about'],
    queryFn: () => fetchAbout(buildingId),
  });
  const data = about.data;
  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building/about`} title={t.building.structureTitle} />
      {about.isError && <FormMessage kind="error">{errorMessage(about.error)}</FormMessage>}
      {data && (
        <>
          <BuildingCard data={data} />
          <div className="mt-3 grid grid-cols-2 gap-3">
            {data.entrances.map((entrance) => (
              <section key={entrance.name} className="flex flex-col rounded-[20px] bg-surface p-3">
                <span className="flex size-8 items-center justify-center rounded-[11px] bg-action-soft text-action">
                  <DoorOpen size={20} strokeWidth={1.7} aria-hidden="true" />
                </span>
                <span className="mt-2 text-[16px] leading-5 font-semibold text-action">
                  {t.building.entranceRow(entrance.name)}
                </span>
                <span className="text-[11px] leading-[14px] text-text-muted">
                  {t.building.entranceText(entrance.units, entrance.floors)}
                </span>
                {(entrance.areaM2 ?? 0) > 0 && (
                  <span className="text-[11px] leading-[14px] text-text-muted">
                    {t.building.entranceArea(areaText(entrance.areaM2))}
                  </span>
                )}
                {(entrance.idealParts ?? 0) > 0 && (
                  <span className="text-[11px] leading-[14px] text-text-muted">
                    {t.building.idealParts(idealPartsText(entrance.idealParts))}
                  </span>
                )}
              </section>
            ))}
          </div>
          <p className="type-caption mt-4 flex items-start gap-2.5 rounded-xl bg-action-soft p-4 text-text-muted">
            <ShieldCheck size={18} className="mt-px shrink-0 text-action" aria-hidden="true" />
            {t.building.structureNote}
          </p>
        </>
      )}
    </Section>
  );
}

/**
 * The managers as rows. A row opens the contact card from Общност → Контакти (phone, e-mail,
 * "Пиши"), with only what the manager chose to share. A manager without an account, or me,
 * has no card, so the row is plain text.
 */
export function ManagerRows({
  buildingId,
  managers,
}: {
  buildingId: string;
  managers: { name: string; userId: string | null; entrances: string[] }[];
}) {
  const contacts = useQuery({
    queryKey: ['contacts', buildingId, 'all'],
    queryFn: () => fetchContacts(buildingId),
    enabled: managers.some((manager) => manager.userId),
  });
  const [open, setOpen] = useState<Contact | null>(null);
  return (
    <>
      {managers.map((manager) => {
        const contact = contacts.data?.find((c) => c.userId === manager.userId);
        const body = (
          <>
            <span
              className="type-caption-strong flex size-11 shrink-0 items-center justify-center rounded-pill bg-action-soft text-action"
              aria-hidden="true"
            >
              {initials(manager.name)}
            </span>
            <div className="min-w-0 flex-1 text-left">
              <p className="type-body-strong text-text">{manager.name}</p>
              <p className="type-caption text-text-muted">
                {t.building.managerOf(manager.entrances)}
              </p>
            </div>
          </>
        );
        return (
          <li key={`${manager.name}-${manager.userId ?? ''}`}>
            {contact ? (
              <button
                type="button"
                onClick={() => setOpen(contact)}
                className="flex w-full items-center gap-3.5 py-3"
              >
                {body}
                <ChevronRight
                  size={20}
                  strokeWidth={2}
                  className="shrink-0 text-action"
                  aria-hidden="true"
                />
              </button>
            ) : (
              <div className="flex items-center gap-3.5 py-3">{body}</div>
            )}
          </li>
        );
      })}
      {open && (
        <ContactSheet buildingId={buildingId} contact={open} onClose={() => setOpen(null)} />
      )}
    </>
  );
}

type Filter = 'all' | 'check' | 'unconfirmed' | `entrance:${string}`;

/** "Регистър на обектите" (693:1651), for the manager: search, entrance and "to check" filters. */
export function UnitRegisterScreen() {
  const { buildingId = '' } = useParams();
  const register = useQuery({
    queryKey: [...buildingKey(buildingId), 'register'],
    queryFn: () => fetchRegister(buildingId),
  });
  const [query, setQuery] = useState('');
  // „Непотвърдени“ on the start screen opens the register already filtered (?filter=unconfirmed).
  const [params] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(
    params.get('filter') === 'unconfirmed' ? 'unconfirmed' : 'all',
  );
  const units = useMemo(() => register.data?.units ?? [], [register.data]);
  const entrances = [...new Set(units.map((u) => u.entrance))];
  const shown = useMemo(() => {
    const words = query.trim().toLocaleLowerCase('bg-BG');
    return units.filter((unit) => {
      if (filter === 'check' && !unit.needsCheck) return false;
      if (filter === 'unconfirmed' && unit.confirmedOwners >= unit.owners.length) return false;
      if (filter.startsWith('entrance:') && unit.entrance !== filter.slice(9)) return false;
      if (!words) return true;
      const haystack = [unit.number, String(unit.floor), ...unit.owners]
        .join(' ')
        .toLocaleLowerCase('bg-BG');
      return words.split(/\s+/).every((word) => haystack.includes(word));
    });
  }, [units, query, filter]);
  const chips: [Filter, string][] = [
    ['all', t.building.all],
    ...(entrances.length > 1
      ? entrances.map((e): [Filter, string] => [`entrance:${e}`, t.building.entranceRow(e)])
      : []),
    ['check', t.building.toCheck],
    ['unconfirmed', t.building.unconfirmedFilter],
  ];

  return (
    <Section buildingId={buildingId}>
      <BackTitle to={`/buildings/${buildingId}/building`} title={t.building.register} />
      {register.isError && <FormMessage kind="error">{errorMessage(register.error)}</FormMessage>}
      {Object.entries(register.data?.idealPartsTotals ?? {})
        .filter(([, total]) => Math.abs(total - 100) > 0.01)
        .map(([label, total]) => (
          <p key={label} className="type-caption mt-3 rounded-xl bg-warning-bg p-3 text-warning">
            <span className="type-caption-strong block">
              {t.building.idealTotal(label, idealPartsText(total))}
            </span>
            {t.building.idealTotalHint}
          </p>
        ))}
      <label className="mt-3 flex h-12 items-center gap-3 rounded-pill bg-surface px-4">
        <Search size={20} strokeWidth={1.8} className="text-text-muted" aria-hidden="true" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t.building.search}
          aria-label={t.building.search}
          className="type-body min-w-0 flex-1 bg-transparent text-text outline-none placeholder:text-text-muted"
        />
      </label>
      <div className="mt-3 flex flex-wrap gap-2">
        {chips.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={filter === value}
            onClick={() => setFilter(value)}
            className="type-caption-strong h-9 rounded-pill bg-surface px-4 text-action aria-pressed:bg-action aria-pressed:text-action-text"
          >
            {label}
          </button>
        ))}
      </div>
      {register.data && shown.length === 0 && (
        <p className="type-body mt-3 rounded-xl bg-surface p-4 text-text-muted">
          {t.building.nothingFound}
        </p>
      )}
      {shown.length > 0 && (
        <List className="mt-3">
          {shown.map((unit) => (
            <li key={unit.id}>
              <Link
                to={`/buildings/${buildingId}/building/units/${unit.id}`}
                className="flex items-center gap-3.5 py-3"
              >
                <IconTile icon={Home} tone={unit.needsCheck ? 'warning' : 'action'} />
                <div className="min-w-0 flex-1">
                  <p className="type-body-strong text-text">{t.building.apartment(unit.number)}</p>
                  <p className="type-caption text-text-muted">
                    {t.building.entranceFloor(unit.entrance, unit.floor)}
                    {unit.idealParts != null && ` · ${idealPartsText(unit.idealParts)}`}
                  </p>
                  <p className="type-caption truncate text-text-muted">
                    {unit.owners.length
                      ? t.building.ownersLine(unit.owners, unit.confirmedOwners)
                      : t.building.noOwner}
                  </p>
                </div>
                {unit.needsCheck && <Chip tone="warning">{t.building.toCheck}</Chip>}
                <ChevronRight
                  size={20}
                  strokeWidth={2}
                  className="shrink-0 text-action"
                  aria-hidden="true"
                />
              </Link>
            </li>
          ))}
        </List>
      )}
      <p className="type-caption mt-4 text-text-muted">{t.building.privacyNote}</p>
    </Section>
  );
}

// ── building blocks ──

export function Section({ buildingId, children }: { buildingId: string; children: ReactNode }) {
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(120px+env(safe-area-inset-bottom))]">
        <BuildingHeader
          building={home.data?.building}
          pathFor={(id) => `/buildings/${id}/building`}
        />
        {children}
      </main>
      <BottomNav buildingId={buildingId} active="building" />
    </div>
  );
}

export function BackTitle({ to, title }: { to: string; title: string }) {
  return (
    <Link
      to={to}
      className="mt-5 flex items-center gap-1.5 text-action"
      aria-label={`${t.common.back}: ${title}`}
    >
      <ChevronLeft size={24} strokeWidth={2} aria-hidden="true" />
      <h1 className="type-title-2">{title}</h1>
    </Link>
  );
}

export function List({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <ul className={`divide-y divide-border rounded-xl bg-surface px-4 ${className}`}>{children}</ul>
  );
}

export function Row({
  to,
  icon,
  title,
  text,
  badge,
}: {
  to: string;
  icon: LucideIcon;
  title: string;
  text: string;
  badge?: number;
}) {
  return (
    <li>
      <Link to={to} className="flex items-center gap-3.5 py-3">
        <IconTile icon={icon} />
        <div className="min-w-0 flex-1">
          <p className="type-body-strong text-text">{title}</p>
          <p className="type-caption truncate text-text-muted">{text}</p>
        </div>
        {badge !== undefined && (
          <span className="type-caption-strong flex size-6 items-center justify-center rounded-pill bg-action text-action-text">
            {badge}
          </span>
        )}
        <ChevronRight
          size={20}
          strokeWidth={2}
          className="shrink-0 text-action"
          aria-hidden="true"
        />
      </Link>
    </li>
  );
}

export function IconTile({
  icon: Icon,
  tone = 'action',
}: {
  icon: LucideIcon;
  tone?: 'action' | 'warning';
}) {
  const palette = tone === 'warning' ? 'bg-warning-bg text-warning' : 'bg-action-soft text-action';
  return (
    <span
      className={`flex size-11 shrink-0 items-center justify-center rounded-lg ${palette}`}
      aria-hidden="true"
    >
      <Icon size={22} strokeWidth={1.7} />
    </span>
  );
}

export function Chip({ tone, children }: { tone: 'success' | 'warning'; children: ReactNode }) {
  const palette = tone === 'success' ? 'bg-success-bg text-success' : 'bg-warning-bg text-warning';
  return (
    <span className={`type-micro shrink-0 rounded-pill px-2.5 py-1 font-semibold ${palette}`}>
      {children}
    </span>
  );
}
