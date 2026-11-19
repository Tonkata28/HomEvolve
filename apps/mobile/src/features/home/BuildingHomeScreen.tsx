import { useQuery } from '@tanstack/react-query';
import { ClipboardList, HelpCircle, Home, Lock, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { BottomNav, MoreItem } from '../../components/BottomNav';
import { BuildingHeader, ViewTabs } from '../../components/BuildingHeader';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { accessKey, fetchAccess } from '../access/access-api';
import { Role } from '../buildings/buildings-api';
import {
  CollectedCard,
  DueAndPoll,
  MySignalsCard,
  SignalsToProcessCard,
  UpcomingCard,
} from './HomeCards';
import { BuildingHome, fetchHome, homeKey } from './home-api';

/**
 * The start screen of one building (Figma 751:2844 personal, 714:3210 management).
 * The cards (HomeCards.tsx) read the same data as Finance and Community and hide themselves
 * when they have nothing to show; nothing on this screen shows invented numbers.
 * The round lock button at the bottom right opens "Моят вход" (unlocking lives on Home only).
 */
export function BuildingHomeScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const [tab, setTab] = useState<'personal' | 'management' | null>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  // The lock button appears only for someone who may open an entrance here.
  const access = useQuery({
    queryKey: accessKey(buildingId),
    queryFn: () => fetchAccess(buildingId),
  });
  const canUnlock = (access.data?.entrances.length ?? 0) > 0;

  const data = home.data;
  const personalRoles = data?.roles.filter((role) => role.kind !== 'MANAGER') ?? [];
  const hasPersonal = personalRoles.length > 0;
  const hasManagement = Boolean(data?.management);
  // A manager without an apartment here has nothing personal to see.
  const current = tab ?? (hasPersonal ? 'personal' : 'management');

  const more: MoreItem[] = [
    ...(hasManagement
      ? [
          {
            label: t.home.manage,
            icon: SlidersHorizontal,
            onSelect: () => navigate(`/buildings/${buildingId}/manage`),
          },
        ]
      : []),
    {
      label: t.home.help,
      icon: HelpCircle,
      onSelect: () => navigate(`/buildings/${buildingId}/help`),
    },
  ];

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(120px+env(safe-area-inset-bottom))]">
        <BuildingHeader building={data?.building} pathFor={(id) => `/buildings/${id}`} />

        {home.isPending && <p className="type-body mt-6 text-text-muted">{t.common.loading}</p>}
        {home.isError && (
          <div className="mt-6">
            <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>
          </div>
        )}

        {data && (
          <>
            {hasPersonal && hasManagement && <ViewTabs value={current} onChange={setTab} />}

            <div className="mt-4 flex flex-col gap-3.5">
              {current === 'personal' ? (
                <>
                  <DueAndPoll buildingId={buildingId} />
                  <UpcomingCard buildingId={buildingId} />
                  <MySignalsCard buildingId={buildingId} />
                  <PersonalView roles={personalRoles} />
                </>
              ) : (
                <>
                  <ManagementView home={data} buildingId={buildingId} />
                  <CollectedCard buildingId={buildingId} />
                  <UpcomingCard buildingId={buildingId} />
                  <SignalsToProcessCard buildingId={buildingId} />
                </>
              )}
            </div>
          </>
        )}
      </main>
      {canUnlock && !moreOpen && (
        <Link
          to={`/buildings/${buildingId}/access`}
          aria-label={t.access.unlockFab}
          className="fixed right-[max(18px,calc((100vw-var(--app-max-width))/2+18px))] bottom-[calc(96px+env(safe-area-inset-bottom))] z-30 flex size-[52px] items-center justify-center rounded-pill bg-action text-action-text shadow-fab"
        >
          <Lock size={22} strokeWidth={1.9} aria-hidden="true" />
        </Link>
      )}
      <BottomNav more={more} buildingId={buildingId} active="home" onOpenChange={setMoreOpen} />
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
          <li
            key={`${role.kind}-${role.entrance}-${role.unit}`}
            className="type-body py-2.5 text-text"
          >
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

export function ManagementView({ home, buildingId }: { home: BuildingHome; buildingId: string }) {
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
