import { useQuery } from '@tanstack/react-query';
import { ClipboardList, Lock } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { BottomNav } from '../../components/BottomNav';
import { BuildingHeader, ViewTabs } from '../../components/BuildingHeader';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { Skeleton } from '../../components/Skeleton';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { accessKey, fetchAccess } from '../access/access-api';
import { FirstSteps } from './FirstSteps';
import {
  CollectedCard,
  DueAndPoll,
  MonthlyFeeCard,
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

  return (
    <div className="app-column app-wide flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(120px+env(safe-area-inset-bottom))]">
        <BuildingHeader building={data?.building} pathFor={(id) => `/buildings/${id}`} />

        {home.isPending && <Skeleton className="mt-6" />}
        {home.isError && (
          <div className="mt-6">
            <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>
          </div>
        )}

        {data && (
          <>
            {hasPersonal && hasManagement && <ViewTabs value={current} onChange={setTab} />}

            <div className="cards-flow mt-4 flex flex-col gap-3.5">
              {/* The keys keep the two „Първи стъпки“ apart: without them hiding one follows the tab. */}
              {current === 'personal' ? (
                <>
                  <div className="cards-full">
                    <DueAndPoll buildingId={buildingId} />
                  </div>
                  <FirstSteps key="personal" buildingId={buildingId} home={data} view="personal" />
                  <UpcomingCard buildingId={buildingId} always />
                  <MonthlyFeeCard buildingId={buildingId} />
                </>
              ) : (
                <>
                  <ManagementView home={data} buildingId={buildingId} />
                  <FirstSteps
                    key="management"
                    buildingId={buildingId}
                    home={data}
                    view="management"
                  />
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
          className="fixed right-[max(18px,calc((100vw-var(--sidebar-width)-var(--app-max-width))/2+18px))] bottom-[calc(96px+env(safe-area-inset-bottom))] z-30 flex size-[52px] items-center justify-center rounded-pill bg-action text-action-text shadow-fab"
        >
          <Lock size={22} strokeWidth={1.9} aria-hidden="true" />
        </Link>
      )}
      <BottomNav buildingId={buildingId} active="home" onOpenChange={setMoreOpen} />
    </div>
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
        <Link
          to={`/buildings/${buildingId}/building/register?filter=unconfirmed`}
          className="flex items-center gap-3 rounded-lg bg-warning-bg px-3.5 py-3 text-warning"
        >
          <span className="type-title-2">{management.unconfirmedOwners}</span>
          <span className="type-caption-strong">{t.home.unconfirmed}</span>
        </Link>
      </div>
    </section>
  );
}
