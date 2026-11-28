import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Building2, Info, Lock, LockOpen, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';
import logo from '../../assets/brand/logo.png';
import { FormMessage } from '../../components/FormMessage';
import { RoundButton } from '../../components/RoundButton';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { BottomSheet } from '../community/ui';
import { useHoldToUnlock } from './use-hold-to-unlock';
import {
  accessKey,
  EntranceAccess,
  fetchAccess,
  fetchUnlock,
  unlock,
  UnlockRequest,
  unlockKey,
} from './access-api';

/** The controller confirms after both calibrated movements have completed. */
const RESULT_MS = 2000;

type Phase = 'idle' | 'sending' | 'done' | 'failed' | 'unknown';

/**
 * "Моят вход" (Figma 540:693), opened with the lock button on the building's start screen.
 *
 * One press sends one command with a fresh clientId. While the controller has not answered, the
 * screen asks every second (and the real-time line nudges it sooner). Without a sensor on the
 * door it says the command was carried out, never that the door is open (ACCESS06).
 */
export function UnlockScreen() {
  const { buildingId = '' } = useParams();
  const queryClient = useQueryClient();
  const access = useQuery({
    queryKey: accessKey(buildingId),
    queryFn: () => fetchAccess(buildingId),
    // Refresh presence every second while this screen is visible.
    refetchInterval: 1000,
  });
  const [chosen, setChosen] = useState<string | null>(null);
  const [requestId, setRequestId] = useState<string | null>(null);
  const [infoOpen, setInfoOpen] = useState(false);
  const [waitExpired, setWaitExpired] = useState(false);

  const entrances = access.data?.entrances ?? [];
  const entrance = entrances.find((e) => e.entranceId === chosen) ?? entrances[0];

  const press = useMutation({
    onMutate: () => setWaitExpired(false),
    mutationFn: (entranceId: string) => unlock(entranceId, crypto.randomUUID()),
    onSuccess: (request) => {
      queryClient.setQueryData(unlockKey(request.id), request);
      setRequestId(request.id);
    },
  });
  const request = useQuery({
    queryKey: unlockKey(requestId ?? ''),
    queryFn: () => fetchUnlock(requestId ?? ''),
    enabled: requestId !== null,
    retry: false, // surface connection errors immediately; polling resumes the same GET only
    refetchInterval: (query) => (query.state.data?.status === 'SENT' ? 1000 : false),
  });

  const waiting = press.isPending || (requestId !== null && request.data?.status === 'SENT');
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setTimeout(() => setWaitExpired(true), 35_000);
    return () => window.clearTimeout(timer);
  }, [waiting, requestId]);
  const connectionLost = request.isError || access.isError;
  const uncertain = waiting && (waitExpired || connectionLost);
  const phase: Phase = uncertain
    ? 'unknown'
    : phaseOf(press.isPending, press.isError, requestId ? request.data : undefined);

  // Briefly show confirmation after the complete open/return cycle.
  useEffect(() => {
    if (phase !== 'done') return;
    const timer = window.setTimeout(() => setRequestId(null), RESULT_MS);
    return () => window.clearTimeout(timer);
  }, [phase]);

  function choose(entranceId: string) {
    setChosen(entranceId);
    setRequestId(null);
    press.reset();
    setWaitExpired(false);
  }

  return (
    <div className="app-column flex min-h-dvh flex-col bg-linear-to-b from-bg to-action-soft">
      <main className="flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-[max(24px,calc(env(safe-area-inset-bottom)+16px))]">
        <header className="flex items-center gap-3">
          {/* An arrow says "back" plainly; the logo next to it is only the brand. */}
          <Link
            to={`/buildings/${buildingId}`}
            aria-label={t.common.back}
            className="flex size-10 shrink-0 items-center justify-center rounded-pill bg-surface text-action shadow-sm"
          >
            <ArrowLeft size={22} strokeWidth={2} aria-hidden="true" />
          </Link>
          <img src={logo} alt="" width={36} height={36} className="size-9" />
          <div className="min-w-0 flex-1">
            <h1 className="type-title-2 text-action">{t.access.title}</h1>
            <p className="type-caption text-text-muted">{t.brand}</p>
          </div>
          <RoundButton label={t.access.info} onClick={() => setInfoOpen(true)}>
            <Info size={20} strokeWidth={1.8} />
          </RoundButton>
        </header>

        {access.isPending && <p className="type-body mt-6 text-text-muted">{t.common.loading}</p>}
        {access.isError && (
          <div className="mt-6">
            <FormMessage kind="error">{errorMessage(access.error)}</FormMessage>
          </div>
        )}
        {access.data && !entrance && (
          <p className="type-body mt-6 rounded-xl bg-surface p-4 text-text-muted">
            {t.access.none}
          </p>
        )}

        {access.data && entrance && (
          <>
            <section className="mt-5 flex items-center gap-3 rounded-xl bg-surface px-4 py-3.5">
              <div className="min-w-0 flex-1">
                <h2 className="type-title-3 truncate text-text">{access.data.buildingName}</h2>
                <p className="type-caption mt-1 text-text-muted">
                  {t.access.entrance(entrance.entrance, entrance.deviceName)}
                </p>
              </div>
              <Building2 size={22} strokeWidth={1.6} className="text-action" aria-hidden="true" />
            </section>

            {entrances.length > 1 && (
              <div
                role="group"
                aria-label={t.access.chooseEntrance}
                className="mt-3 flex flex-wrap gap-2"
              >
                {entrances.map((e) => (
                  <button
                    key={e.entranceId}
                    type="button"
                    aria-pressed={e.entranceId === entrance.entranceId}
                    onClick={() => choose(e.entranceId)}
                    className="type-caption-strong h-9 rounded-pill bg-surface px-4 text-action aria-pressed:bg-action aria-pressed:text-action-text"
                  >
                    {t.access.entrance(e.entrance, null)}
                  </button>
                ))}
              </div>
            )}

            <div className="mt-4 flex flex-col items-center gap-2.5">
              <Chip>
                <ShieldCheck
                  size={18}
                  strokeWidth={1.8}
                  className="text-action"
                  aria-hidden="true"
                />
                {t.access.relation[entrance.relation]}
              </Chip>
              <Chip>
                <span
                  aria-hidden="true"
                  className={`size-2.5 rounded-pill ${entrance.online ? 'bg-success' : 'bg-text-muted'}`}
                />
                {entrance.deviceName === null
                  ? t.access.noDevice
                  : entrance.online
                    ? t.access.online
                    : t.access.offline}
              </Chip>
            </div>

            <UnlockButton
              key={entrance.entranceId}
              phase={phase}
              // An offline controller cannot get the command: the button says so by being off,
              // instead of letting the person hold it and wait for a failure.
              disabled={
                entrance.deviceName === null ||
                !entrance.online ||
                phase === 'sending' ||
                phase === 'done' ||
                phase === 'unknown'
              }
              onPress={() => press.mutate(entrance.entranceId)}
            />

            <div aria-live="polite" className="text-center">
              <p className="type-title-2 text-text">
                {phase === 'unknown' && connectionLost
                  ? t.access.connectionLostTitle
                  : titleOf(phase)}
              </p>
              <p className="type-body mt-2 text-text-muted">
                {phase === 'unknown'
                  ? t.access.unknownText
                  : entrance.deviceName === null
                    ? t.access.reasons.NO_DEVICE
                    : !entrance.online && phase === 'idle'
                      ? t.access.reasons.DEVICE_OFFLINE
                      : textOf(
                          phase,
                          request.data,
                          press.isError ? errorMessage(press.error) : null,
                        )}
              </p>
            </div>

            {phase === 'unknown' && requestId && (
              <button
                type="button"
                className="type-link mt-4 text-action"
                disabled={request.isFetching}
                onClick={() => void request.refetch()}
              >
                {t.access.checkStatus}
              </button>
            )}
            <div className="flex-1" />
            <RelationCard entrance={entrance} />
          </>
        )}

        <p className="type-caption mt-6 text-center text-text-muted">{t.access.footer}</p>
      </main>

      {infoOpen && (
        <BottomSheet label={t.access.infoTitle} onClose={() => setInfoOpen(false)}>
          <h2 className="type-title-3 text-text">{t.access.infoTitle}</h2>
          <p className="type-body mt-2 text-text-muted">{t.access.infoText}</p>
          <button
            type="button"
            onClick={() => setInfoOpen(false)}
            className="type-body-strong mt-5 h-12 w-full rounded-pill bg-action text-action-text"
          >
            {t.access.infoClose}
          </button>
        </BottomSheet>
      )}
    </div>
  );
}

function phaseOf(pending: boolean, failed: boolean, request: UnlockRequest | undefined): Phase {
  if (pending || request?.status === 'SENT') return 'sending';
  if (failed) return 'failed';
  if (!request) return 'idle';
  return request.status === 'EXECUTED' ? 'done' : 'failed';
}

function titleOf(phase: Phase): string {
  return {
    idle: t.access.idleTitle,
    sending: t.access.sendingTitle,
    done: t.access.doneTitle,
    failed: t.access.failedTitle,
    unknown: t.access.unknownTitle,
  }[phase];
}

function textOf(phase: Phase, request: UnlockRequest | undefined, error: string | null): string {
  if (phase === 'idle') return t.access.idleText;
  if (phase === 'sending') return t.access.sendingText;
  if (phase === 'unknown') return t.access.unknownText;
  if (phase === 'done') return t.access.doneText;
  if (error) return error;
  return request?.reason ? t.access.reasons[request.reason] : t.errors.unknown;
}

/** The large round button with its rings (Figma 540:693). */
function UnlockButton({
  phase,
  disabled,
  onPress,
}: {
  phase: Phase;
  disabled: boolean;
  onPress: () => void;
}) {
  const { holding, handlers } = useHoldToUnlock(disabled, onPress);
  const label =
    phase === 'unknown'
      ? t.access.unknown
      : phase === 'sending'
        ? t.access.sending
        : phase === 'done'
          ? t.access.unlocked
          : t.access.button;
  return (
    <div className="relative mx-auto my-7 flex size-[272px] items-center justify-center">
      <span
        aria-hidden="true"
        className={`absolute inset-0 rounded-pill border border-action/20 ${phase === 'sending' ? 'motion-safe:animate-ping' : ''}`}
      />
      <span aria-hidden="true" className="absolute inset-3 rounded-pill border border-action/25" />
      <span
        aria-hidden="true"
        className="absolute inset-6 rounded-pill bg-surface/80 shadow-speed-dial"
      />
      <button
        type="button"
        disabled={disabled}
        {...handlers}
        className={`relative flex size-[196px] touch-none select-none flex-col items-center justify-center gap-4 rounded-pill text-action-text shadow-fab transition-[filter] active:brightness-95 disabled:cursor-not-allowed ${
          phase === 'done'
            ? 'bg-success'
            : 'bg-linear-to-b from-action/85 to-action disabled:opacity-60'
        }`}
      >
        {phase === 'done' ? (
          <LockOpen size={56} strokeWidth={1.6} aria-hidden="true" />
        ) : (
          <Lock size={56} strokeWidth={1.6} aria-hidden="true" />
        )}
        <span className="type-caption-strong tracking-wider uppercase">
          {holding ? t.access.holding : label}
        </span>
      </button>
    </div>
  );
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="type-body-strong flex h-9 items-center gap-2.5 rounded-pill bg-surface px-4 text-action">
      {children}
    </span>
  );
}

/** Why this person may open the entrance (the card at the bottom of 540:693). */
function RelationCard({ entrance }: { entrance: EntranceAccess }) {
  return (
    <section className="mt-6 rounded-xl bg-surface p-4">
      <div className="flex items-center gap-3">
        <span
          className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-action-soft text-action"
          aria-hidden="true"
        >
          <ShieldCheck size={20} strokeWidth={1.8} />
        </span>
        <div className="min-w-0">
          <h2 className="type-title-3 text-text">{t.access.relation[entrance.relation]}</h2>
          <p className="type-caption mt-0.5 text-text-muted">
            {t.access.relationDetail(entrance.unit)}
          </p>
        </div>
      </div>
      <p className="type-caption-strong mt-3 text-action">
        {t.access.onlyThisEntrance(entrance.entrance)}
      </p>
    </section>
  );
}
