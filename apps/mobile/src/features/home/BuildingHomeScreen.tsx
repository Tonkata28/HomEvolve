import { useQuery } from '@tanstack/react-query';
import { Check, ChevronDown, ClipboardList, HelpCircle, Home, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import logo from '../../assets/brand/logo.png';
import { BottomNav, MoreItem } from '../../components/BottomNav';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { ProfileButton } from '../../components/ProfileMenu';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { fetchOverview, overviewKey, Role } from '../buildings/buildings-api';
import { BuildingHome, fetchHome, homeKey } from './home-api';

/**
 * The start screen of one building (Figma 751:2844 personal, 714:3210 management).
 * Cards whose data comes from modules not built yet (payments, polls, events, the fee chart)
 * appear when those modules exist; nothing on this screen shows invented numbers.
 */
export function BuildingHomeScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const [tab, setTab] = useState<'personal' | 'management' | null>(null);

  const data = home.data;
  const personalRoles = data?.roles.filter((role) => role.kind !== 'MANAGER') ?? [];
  const hasPersonal = personalRoles.length > 0;
  const hasManagement = Boolean(data?.management);
  // A manager without an apartment here has nothing personal to see.
  const current = tab ?? (hasPersonal ? 'personal' : 'management');

  const more: MoreItem[] = [
    ...(hasManagement ? [{ label: t.home.manage, icon: SlidersHorizontal, onSelect: () => navigate(`/buildings/${buildingId}/manage`) }] : []),
    { label: t.home.help, icon: HelpCircle, onSelect: () => navigate(`/buildings/${buildingId}/help`) },
  ];

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(120px+env(safe-area-inset-bottom))]">
        <header className="flex items-center justify-between">
          <Link to="/home" aria-label={t.home.allBuildings}>
            <img src={logo} alt="" width={40} height={40} className="size-10" />
          </Link>
          <ProfileButton size="regular" align="right" />
        </header>

        {home.isPending && <p className="type-body mt-6 text-text-muted">{t.common.loading}</p>}
        {home.isError && (
          <div className="mt-6">
            <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>
          </div>
        )}

        {data && (
          <>
            <BuildingSwitcher home={data} />

            {hasPersonal && hasManagement && (
              <div role="tablist" className="mx-3 mt-4 flex rounded-pill bg-action-soft p-1">
                {(['personal', 'management'] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    role="tab"
                    aria-selected={current === value}
                    onClick={() => setTab(value)}
                    className={`type-caption-strong h-[30px] flex-1 rounded-pill ${current === value ? 'bg-surface text-text' : 'text-action'}`}
                  >
                    {value === 'personal' ? t.home.personal : t.home.management}
                  </button>
                ))}
              </div>
            )}

            <div className="mt-4 flex flex-col gap-3.5">
              {current === 'personal' ? <PersonalView roles={personalRoles} /> : <ManagementView home={data} buildingId={buildingId} />}
            </div>
          </>
        )}
      </main>
      <BottomNav more={more} />
    </div>
  );
}

/** Building name and address; opens a list of my other buildings (the chevron in the design). */
function BuildingSwitcher({ home }: { home: BuildingHome }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const overview = useQuery({ queryKey: overviewKey, queryFn: fetchOverview, enabled: open });

  return (
    <div className="relative mt-4">
      <button
        type="button"
        aria-expanded={open}
        aria-label={t.home.switchBuilding}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-3 rounded-lg bg-surface px-3.5 py-3 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="type-title-3 block truncate text-text">{home.building.name}</span>
          <span className="type-micro mt-0.5 block truncate text-text-muted">
            {home.building.address} · {home.building.city}
          </span>
        </span>
        <ChevronDown size={20} strokeWidth={2} className={`text-action transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {open && (
        <ul className="absolute inset-x-0 top-full z-20 mt-2 divide-y divide-border rounded-lg bg-surface px-3.5 shadow-speed-dial">
          {overview.data?.buildings.map((building) => (
            <li key={building.id}>
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  navigate(`/buildings/${building.id}`);
                }}
                className="flex w-full items-center gap-2 py-3 text-left"
              >
                <span className="type-body-strong min-w-0 flex-1 truncate text-text">{building.name}</span>
                {building.id === home.building.id && <Check size={18} className="text-action" aria-hidden="true" />}
              </button>
            </li>
          ))}
          <li>
            <Link to="/home" className="type-link block py-3 text-action">
              {t.home.allBuildings}
            </Link>
          </li>
        </ul>
      )}
    </div>
  );
}

function PersonalView({ roles }: { roles: Role[] }) {
  return (
    <section className="rounded-xl bg-surface p-4">
      <h2 className="type-title-3 flex items-center gap-2 text-text">
        <Home size={20} strokeWidth={1.7} className="text-action" aria-hidden="true" />
        {t.home.myUnits}
      </h2>
      <ul className="mt-2 divide-y divide-border">
        {roles.map((role) => (
          <li key={`${role.kind}-${role.entrance}-${role.unit}`} className="type-body py-2.5 text-text">
            {role.kind === 'OWNER'
              ? t.home.roleOwner(role.unit ?? '', role.entrance ?? '')
              : role.kind === 'TENANT'
                ? t.home.roleTenant(role.unit ?? '', role.entrance ?? '')
                : t.home.roleResident(role.unit ?? '', role.entrance ?? '')}
          </li>
        ))}
      </ul>
    </section>
  );
}

function ManagementView({ home, buildingId }: { home: BuildingHome; buildingId: string }) {
  const management = home.management!;
  return (
    <section className="rounded-xl bg-surface p-4">
      <h2 className="type-title-2 flex items-center gap-2.5 text-text">
        <ClipboardList size={22} strokeWidth={1.7} className="text-warning" aria-hidden="true" />
        {t.home.needsAction}
      </h2>
      <div className="mt-3 grid grid-cols-2 gap-3">
        <Link
          to={`/buildings/${buildingId}/manage/requests`}
          className="flex items-center gap-3 rounded-lg bg-action-soft px-3.5 py-3 text-action"
        >
          <span className="type-title-2">{management.pendingRequests}</span>
          <span className="type-caption-strong">{t.home.requests(management.pendingRequests)}</span>
        </Link>
        <div className="flex items-center gap-3 rounded-lg bg-warning-bg px-3.5 py-3 text-warning">
          <span className="type-title-2">{management.unconfirmedOwners}</span>
          <span className="type-caption-strong">{t.home.unconfirmed}</span>
        </div>
      </div>
    </section>
  );
}
