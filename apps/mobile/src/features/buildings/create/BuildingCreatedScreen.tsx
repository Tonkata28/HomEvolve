import { joinLink } from '../../../config';
import { useMutation } from '@tanstack/react-query';
import { Check, UserPlus } from 'lucide-react';
import { useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router';
import { Button } from '../../../components/Button';
import { FormMessage } from '../../../components/FormMessage';
import { PhotoBand } from '../../../components/PhotoBand';
import { errorMessage } from '../../../lib/error-message';
import { t } from '../../../strings';
import { CreatedBuilding, CreatedEntrance, createManagerInvite, shareOrCopy } from './create-api';

/**
 * "Сградата е създадена" (Figma 741:2366). One component, two modes:
 * together → one row "Цялата сграда"; separate → a row per entrance, with invites for the others.
 */
export function BuildingCreatedScreen() {
  const navigate = useNavigate();
  const created = (useLocation().state as { created?: CreatedBuilding } | null)?.created;
  const [notice, setNotice] = useState<string | null>(null);
  if (!created) return <Navigate to="/home" replace />;

  const together = created.managementMode === 'TOGETHER';
  const mine = created.entrances.filter((e) => e.managedByMe);
  const mineNames = mine.map((e) => e.name).join(', ');
  const first = mine[0];

  async function shareCode() {
    if (!first) return;
    const how = await shareOrCopy(t.create.shareText(created!.name, joinLink(first.joinCode)));
    setNotice(how === 'copied' ? t.create.codeCopied : null);
  }

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-6 pt-[max(120px,calc(env(safe-area-inset-top)+88px))] pb-[max(32px,calc(env(safe-area-inset-bottom)+16px))]">
        <div
          className="mx-auto flex size-16 items-center justify-center rounded-lg bg-success-bg text-success"
          aria-hidden="true"
        >
          <Check size={30} strokeWidth={2.2} />
        </div>
        <h1 className="type-title-1 mt-5 text-center text-text">{t.create.doneTitle}</h1>
        <p className="type-body mt-3 text-center text-text-muted">
          {together ? t.create.doneManagerAll : t.create.doneManagerOf(mineNames)}
        </p>

        <ul className="mt-6 divide-y divide-border rounded-xl bg-surface px-4">
          {created.entrances.map((entrance) => (
            <EntranceRow key={entrance.condominiumId} entrance={entrance} onNotice={setNotice} />
          ))}
        </ul>
        {notice && (
          <div className="mt-3">
            <FormMessage kind="success">{notice}</FormMessage>
          </div>
        )}
        <p className="type-caption mt-4 text-text-muted">{t.create.doneHint}</p>

        <div className="mt-auto flex flex-col gap-3 pt-8">
          <Button onClick={shareCode}>
            {t.create.shareCode(together ? null : (first?.name ?? null))}
          </Button>
          {first && (
            <Button
              variant="secondary"
              onClick={() =>
                navigate(
                  `/buildings/${created.buildingId}/manage/invite?condominium=${first.condominiumId}`,
                )
              }
            >
              {t.inviteNeighbours.title}
            </Button>
          )}
          <Button variant="secondary" onClick={() => navigate('/home', { replace: true })}>
            {t.create.toBuilding}
          </Button>
        </div>
      </main>
    </div>
  );
}

function EntranceRow({
  entrance,
  onNotice,
}: {
  entrance: CreatedEntrance;
  onNotice: (text: string) => void;
}) {
  const invite = useMutation({
    mutationFn: () => createManagerInvite(entrance.condominiumId),
    onSuccess: async ({ url }) => {
      const how = await shareOrCopy(url);
      if (how === 'copied') onNotice(t.create.inviteCopied);
    },
  });
  const whole = entrance.name === '';
  return (
    <li className="py-3.5">
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className={`type-body-strong flex size-10 shrink-0 items-center justify-center rounded-pill ${
            entrance.managedByMe ? 'bg-action-soft text-action' : 'bg-warning-bg text-warning'
          }`}
        >
          {whole ? '✓' : entrance.name}
        </span>
        <div className="min-w-0 flex-1">
          <p className="type-body-strong text-text">
            {whole ? t.create.wholeBuilding : t.create.entrance(entrance.name)}
          </p>
          <p className="type-caption mt-0.5 text-text-muted">
            {entrance.managedByMe
              ? t.create.youManage(entrance.joinCode)
              : t.create.codeForResidents(entrance.joinCode)}
          </p>
          {!entrance.managedByMe && (
            <button
              type="button"
              disabled={invite.isPending}
              onClick={() => invite.mutate()}
              className="type-link mt-2 flex items-center gap-1.5 text-action"
            >
              <UserPlus size={16} strokeWidth={2} aria-hidden="true" />
              {t.create.inviteManager}
            </button>
          )}
          {invite.isError && (
            <p className="type-caption mt-1 text-danger">{errorMessage(invite.error)}</p>
          )}
        </div>
        <span
          className={`type-caption-strong shrink-0 rounded-pill px-2.5 py-1 ${
            entrance.managedByMe ? 'bg-success-bg text-success' : 'bg-warning-bg text-warning'
          }`}
        >
          {entrance.managedByMe ? t.create.ready : t.create.awaitingManager}
        </span>
      </div>
    </li>
  );
}
