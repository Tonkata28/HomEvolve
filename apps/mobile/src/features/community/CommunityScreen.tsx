import { useQuery } from '@tanstack/react-query';
import { HelpCircle, SlidersHorizontal } from 'lucide-react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { BottomNav, MoreItem } from '../../components/BottomNav';
import { BuildingHeader, ViewTabs } from '../../components/BuildingHeader';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings/bg';
import { fetchHome, homeKey } from '../home/home-api';
import { ChatList } from './ChatList';
import { CommunityManagement } from './CommunityManagement';
import { MeetingsTab } from './MeetingsTab';
import { PollsTab } from './PollsTab';
import { SignalsTab } from './SignalsTab';

export type CommunityTab = 'chat' | 'polls' | 'signals' | 'meetings';
const TABS: CommunityTab[] = ['chat', 'polls', 'signals', 'meetings'];

/**
 * „Общност“ (Figma 684:1211 and the other row-7 frames): Чат | Анкети | Сигнали | Събрания.
 * The tab lives in the address (?tab=…), so coming back from a conversation keeps it.
 */
export function CommunityScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const requested = params.get('tab') as CommunityTab | null;
  const tab: CommunityTab = requested && TABS.includes(requested) ? requested : 'chat';
  const hasManagement = Boolean(home.data?.management);
  const management = hasManagement && params.get('view') === 'management';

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
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[calc(110px+env(safe-area-inset-bottom))]">
        <BuildingHeader
          building={home.data?.building}
          pathFor={(id) => `/buildings/${id}/community?tab=${tab}`}
        />
        {home.isError && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>
          </div>
        )}
        {hasManagement && (
          <ViewTabs
            value={management ? 'management' : 'personal'}
            onChange={(value) =>
              setParams(value === 'management' ? { view: 'management' } : { tab }, {
                replace: true,
              })
            }
          />
        )}
        {management ? (
          <CommunityManagement buildingId={buildingId} />
        ) : (
          <>
            <nav className="mt-5 grid grid-cols-4 gap-1.5" aria-label={t.home.nav.community}>
              {TABS.map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-current={tab === value ? 'page' : undefined}
                  onClick={() => setParams({ tab: value }, { replace: true })}
                  className={`type-caption-strong h-8 rounded-pill text-[13px] ${
                    tab === value ? 'bg-action text-action-text' : 'bg-surface text-action'
                  }`}
                >
                  {t.community.tabs[value]}
                </button>
              ))}
            </nav>
            {tab === 'chat' ? (
              <ChatList buildingId={buildingId} />
            ) : tab === 'signals' ? (
              <SignalsTab buildingId={buildingId} />
            ) : tab === 'polls' ? (
              <PollsTab buildingId={buildingId} />
            ) : tab === 'meetings' ? (
              <MeetingsTab buildingId={buildingId} />
            ) : null}
          </>
        )}
      </main>
      <BottomNav more={more} buildingId={buildingId} active="community" />
    </div>
  );
}
