import { useQuery } from '@tanstack/react-query';
import { Check, ChevronRight, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router';
import { t } from '../../strings';
import { useAuth } from '../auth/auth-context';
import { fetchManagement, financeKey } from '../finance/finance-api';
import { usePushDevice } from '../notifications/push-ui';
import { BuildingHome } from './home-api';

/** The places the first steps lead to. A step is done once its place has been opened. */
type Place = 'finance' | 'unit' | 'community' | 'invite' | 'support';
const PLACES: [RegExp, Place][] = [
  [/^\/finance/, 'finance'],
  [/^\/building\/support/, 'support'],
  [/^\/building/, 'unit'],
  [/^\/(community|chat)/, 'community'],
  [/^\/manage\/invite/, 'invite'],
];

const visitedKey = (user: string, building: string) => `homevolve.steps.${user}.${building}`;
const hiddenKey = (user: string, building: string, view: string) =>
  `homevolve.stepsHidden.${user}.${building}.${view}`;

/** Storage can be unavailable (private mode): then the card simply starts over. */
function read(key: string): string[] {
  try {
    return (localStorage.getItem(key) ?? '').split(',').filter(Boolean);
  } catch {
    return [];
  }
}
function write(key: string, values: string[]): void {
  try {
    localStorage.setItem(key, values.join(','));
  } catch {
    // nothing to keep it in
  }
}

/** Lives inside the router for the whole app and notes which places have been opened. */
export function FirstStepsTracker() {
  const { pathname } = useLocation();
  const userId = useAuth().user?.id;
  useEffect(() => {
    const match = /^\/buildings\/([0-9a-f-]{36})(\/.*)$/i.exec(pathname);
    const place = match && PLACES.find(([pattern]) => pattern.test(match[2]!))?.[1];
    if (!userId || !place) return;
    const key = visitedKey(userId, match[1]!);
    const visited = read(key);
    if (!visited.includes(place)) write(key, [...visited, place]);
  }, [pathname, userId]);
  return null;
}

interface Step {
  title: string;
  text: string;
  done: boolean;
  to?: string;
  onClick?: () => void;
}

/**
 * „Първи стъпки“ on the building's start screen: a short list for someone new. It goes away when
 * everything is done or with the X, separately for the personal and the management view.
 */
export function FirstSteps({
  buildingId,
  home,
  view,
}: {
  buildingId: string;
  home: BuildingHome;
  view: 'personal' | 'management';
}) {
  const userId = useAuth().user?.id ?? '';
  const key = hiddenKey(userId, buildingId, view);
  const [hidden, setHidden] = useState(() => read(key).length > 0);
  if (hidden) return null;
  const hide = () => {
    write(key, ['1']);
    setHidden(true);
  };
  const visited = read(visitedKey(userId, buildingId)) as Place[];
  return view === 'personal' ? (
    <PersonalSteps buildingId={buildingId} visited={visited} onHide={hide} />
  ) : (
    <ManagerSteps buildingId={buildingId} home={home} visited={visited} onHide={hide} />
  );
}

function PersonalSteps({
  buildingId,
  visited,
  onHide,
}: {
  buildingId: string;
  visited: Place[];
  onHide: () => void;
}) {
  const device = usePushDevice();
  const base = `/buildings/${buildingId}`;
  const s = t.firstSteps;
  const steps: Step[] = [
    { ...s.fees, to: `${base}/finance`, done: visited.includes('finance') },
    { ...s.unit, to: `${base}/building`, done: visited.includes('unit') },
    { ...s.community, to: `${base}/community`, done: visited.includes('community') },
  ];
  // Offered only where the device can receive them.
  if (device.state === 'off' || device.state === 'on') {
    steps.unshift({
      ...s.notifications,
      onClick: device.busy ? undefined : () => void device.toggle(),
      done: device.state === 'on',
    });
  }
  return <StepsCard steps={steps} onHide={onHide} />;
}

function ManagerSteps({
  buildingId,
  home,
  visited,
  onHide,
}: {
  buildingId: string;
  home: BuildingHome;
  visited: Place[];
  onHide: () => void;
}) {
  const finance = useQuery({
    queryKey: [...financeKey(buildingId), 'manage', undefined],
    queryFn: () => fetchManagement(buildingId),
  });
  const mine = home.management?.entrances.find((e) => e.managedByMe && e.joinCode);
  if (!finance.data) return null;
  const base = `/buildings/${buildingId}`;
  const s = t.firstSteps;
  const steps: Step[] = [
    {
      ...s.rules,
      to: `${base}/finance/rules?condominium=${finance.data.condominiumId}`,
      done: finance.data.hasRules,
    },
    { ...s.support, to: `${base}/building/support`, done: visited.includes('support') },
  ];
  if (mine) {
    steps.unshift({
      ...s.invite,
      to: `${base}/manage/invite?condominium=${mine.condominiumId}`,
      done: visited.includes('invite'),
    });
  }
  return <StepsCard steps={steps} onHide={onHide} />;
}

function StepsCard({ steps, onHide }: { steps: Step[]; onHide: () => void }) {
  const done = steps.filter((step) => step.done).length;
  if (done === steps.length) return null;
  return (
    <section className="rounded-xl bg-surface p-4" aria-labelledby="first-steps">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 id="first-steps" className="type-title-3 text-text">
            {t.firstSteps.title}
          </h2>
          <p className="type-caption mt-0.5 text-text-muted">
            {t.firstSteps.progress(done, steps.length)}
          </p>
        </div>
        <button
          type="button"
          aria-label={t.firstSteps.hide}
          onClick={onHide}
          className="-m-2 flex size-10 items-center justify-center text-text-muted"
        >
          <X size={18} strokeWidth={2} />
        </button>
      </div>
      <div className="mt-3 flex gap-1.5" aria-hidden="true">
        {steps.map((step, i) => (
          <span
            key={step.title}
            className={`h-1.5 flex-1 rounded-pill ${i < done ? 'bg-action' : 'bg-action-soft'}`}
          />
        ))}
      </div>
      <ul className="mt-2 divide-y divide-border">
        {steps.map((step) => (
          <StepRow key={step.title} step={step} />
        ))}
      </ul>
    </section>
  );
}

function StepRow({ step }: { step: Step }) {
  const content = (
    <>
      <span
        className={`flex size-7 shrink-0 items-center justify-center rounded-pill ${
          step.done ? 'bg-success-bg text-success' : 'ring-2 ring-border-strong ring-inset'
        }`}
      >
        {step.done && (
          <Check size={16} strokeWidth={2.4} role="img" aria-label={t.firstSteps.done} />
        )}
      </span>
      <span className="min-w-0 flex-1">
        <span className={`type-body-strong block ${step.done ? 'text-text-muted' : 'text-text'}`}>
          {step.title}
        </span>
        {!step.done && <span className="type-caption block text-text-muted">{step.text}</span>}
      </span>
      {!step.done && (
        <ChevronRight
          size={18}
          strokeWidth={2}
          className="shrink-0 text-text-muted"
          aria-hidden="true"
        />
      )}
    </>
  );
  const className = 'flex w-full items-center gap-3 py-3 text-left';
  return (
    <li>
      {step.done ? (
        <div className={className}>{content}</div>
      ) : step.to ? (
        <Link to={step.to} className={className}>
          {content}
        </Link>
      ) : (
        <button type="button" onClick={step.onClick} className={className}>
          {content}
        </button>
      )}
    </li>
  );
}
