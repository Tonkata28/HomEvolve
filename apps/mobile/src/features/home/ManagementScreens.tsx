import { joinLink } from '../../config';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ChevronRight } from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { Skeleton } from '../../components/Skeleton';
import { ApiRequestError } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { overviewKey } from '../buildings/buildings-api';
import { shareOrCopy } from '../buildings/create/create-api';
import { BackButton, Group } from './HelpScreen';
import {
  BuildingHome,
  decideRequest,
  deleteBuilding,
  fetchHome,
  fetchIncoming,
  homeKey,
  incomingKey,
  IncomingRequest,
} from './home-api';

function useHome() {
  const { buildingId = '' } = useParams();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  return { buildingId, home };
}

function managerRole(home: BuildingHome): string {
  const mine = home.management?.entrances.filter((e) => e.managedByMe).map((e) => e.name) ?? [];
  return home.managementMode === 'TOGETHER'
    ? t.extra.managerRole
    : t.extra.managerRoleOf(mine.join(', '));
}

/** "Управление на сградата" (Figma 724:7787). Rows for modules not built yet are left out. */
export function ManagementScreen() {
  const { buildingId, home } = useHome();
  const navigate = useNavigate();
  const [notice, setNotice] = useState<string | null>(null);
  const data = home.data;
  const management = data?.management;
  const disputed = management?.entrances.find((e) => e.status === 'DISPUTED');
  const myCode = management?.entrances.find((e) => e.managedByMe && e.joinCode);

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}`)} />}
      title={t.manage.title}
      description={data ? t.manage.subtitle(data.building.name, managerRole(data)) : undefined}
    >
      {home.isError && <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>}
      {data && !management && <FormMessage kind="error">{errorMessage(null)}</FormMessage>}
      {data && management && (
        <>
          <Group title={t.manage.needsAction}>
            <Row
              to={`/buildings/${buildingId}/manage/requests`}
              label={t.manage.joinRequests}
              value={
                management.pendingRequests
                  ? t.manage.waiting(management.pendingRequests)
                  : t.manage.none
              }
              tone={management.pendingRequests ? 'warning' : 'muted'}
            />
            <Row label={t.manage.unconfirmedOwners} value={String(management.unconfirmedOwners)} />
          </Group>

          <Group title={t.manage.building}>
            <Row
              to={`/buildings/${buildingId}/manage/entrances`}
              label={t.manage.entrances}
              value={disputed ? t.manage.disputed(disputed.name) : undefined}
              tone={disputed ? 'danger' : 'muted'}
            />
            <Row label={t.manage.houseBook} value={t.manage.owners(management.owners)} />
            {management.bankAccount && (
              <Row
                label={t.manage.bankAccount}
                value={t.manage.iban(management.bankAccount.ibanLast4)}
              />
            )}
            {myCode?.joinCode && (
              <Row
                label={t.manage.inviteCode}
                value={t.manage.codeValue(
                  data.managementMode === 'TOGETHER' ? null : myCode.name,
                  myCode.joinCode,
                )}
                onClick={async () => {
                  const how = await shareOrCopy(
                    t.create.shareText(data.building.name, joinLink(myCode.joinCode!)),
                  );
                  setNotice(how === 'copied' ? t.manage.codeCopied : null);
                }}
              />
            )}
          </Group>

          <Group title={t.inviteNeighbours.title}>
            {management.entrances
              .filter(
                (e, i, all) =>
                  e.managedByMe &&
                  e.joinCode &&
                  all.findIndex((x) => x.condominiumId === e.condominiumId) === i,
              )
              .map((e) => (
                <Row
                  key={e.condominiumId}
                  to={`/buildings/${buildingId}/manage/invite?condominium=${e.condominiumId}`}
                  label={
                    data.managementMode === 'TOGETHER'
                      ? t.inviteNeighbours.row
                      : t.inviteNeighbours.rowOf(e.name)
                  }
                />
              ))}
          </Group>

          <Group title={t.cash.book}>
            {management.entrances
              .filter(
                (e, i, all) =>
                  e.managedByMe && all.findIndex((x) => x.condominiumId === e.condominiumId) === i,
              )
              .map((e) => (
                <Row
                  key={e.condominiumId}
                  to={`/buildings/${buildingId}/manage/controller?condominium=${e.condominiumId}`}
                  label={
                    data.managementMode === 'TOGETHER'
                      ? t.cash.controller
                      : t.extra.controllerOf(t.cash.controller, e.name)
                  }
                />
              ))}
          </Group>
          {notice && <FormMessage kind="success">{notice}</FormMessage>}

          {management.entrances.every((e) => e.managedByMe) && (
            <Group title={t.manage.dangerZone}>
              <Row
                to={`/buildings/${buildingId}/manage/delete`}
                label={t.deleteBuilding.row}
                destructive
              />
            </Group>
          )}
        </>
      )}
    </AppLayout>
  );
}

/** Deleting (closing) the building. Only someone who manages every entrance gets here. */
export function DeleteBuildingScreen() {
  const { buildingId, home } = useHome();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const d = t.deleteBuilding;
  const building = home.data?.building.name ?? '';
  const remove = useMutation({
    mutationFn: () => deleteBuilding(buildingId, password),
    onSuccess: async () => {
      queryClient.removeQueries({ queryKey: homeKey(buildingId) });
      await queryClient.invalidateQueries({ queryKey: overviewKey });
      navigate('/home', { replace: true });
    },
  });
  const typed =
    name.trim().toLocaleLowerCase('bg-BG') === building.trim().toLocaleLowerCase('bg-BG');

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/manage`)} />}
      title={d.title}
      description={building}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          remove.mutate();
        }}
        className="flex flex-col gap-4"
      >
        <p className="type-body-strong text-text">{d.intro}</p>
        <section>
          <h2 className="type-caption-strong text-text-muted">{d.happensTitle}</h2>
          <ul className="type-body mt-1.5 list-disc pl-5 text-text">
            {d.happens.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
        <section>
          <h2 className="type-caption-strong text-text-muted">{d.keptTitle}</h2>
          <ul className="type-body mt-1.5 list-disc pl-5 text-text">
            {d.kept.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
        <TextField
          label={d.typeName(building)}
          value={name}
          onChange={(e) => setName(e.target.value)}
          autoComplete="off"
          required
        />
        <TextField
          label={d.password}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {remove.isError && (
          <FormMessage kind="error">
            {remove.error instanceof ApiRequestError && remove.error.code === 'INVALID_CREDENTIALS'
              ? d.wrongPassword
              : errorMessage(remove.error)}
          </FormMessage>
        )}
        <button
          type="submit"
          disabled={!typed || !password || remove.isPending}
          className="type-body-strong h-12 w-full rounded-pill bg-danger text-action-text disabled:opacity-60"
        >
          {d.submit}
        </button>
      </form>
    </AppLayout>
  );
}

function Row(props: {
  label: string;
  value?: string;
  tone?: 'muted' | 'warning' | 'danger';
  to?: string;
  onClick?: () => void;
  /** An action that cannot be undone: the label itself is red. */
  destructive?: boolean;
}) {
  const color =
    props.tone === 'warning'
      ? 'text-warning'
      : props.tone === 'danger'
        ? 'text-danger'
        : 'text-text-muted';
  const content: ReactNode = (
    <>
      <span
        className={`min-w-0 flex-1 ${props.destructive ? 'type-body-strong text-danger' : 'type-body text-text'}`}
      >
        {props.label}
      </span>
      {props.value && <span className={`type-caption shrink-0 ${color}`}>{props.value}</span>}
      {(props.to || props.onClick) && (
        <ChevronRight
          size={18}
          strokeWidth={2}
          className="shrink-0 text-text-muted"
          aria-hidden="true"
        />
      )}
    </>
  );
  const className = 'flex w-full items-center gap-3 py-4 text-left';
  return (
    <li>
      {props.to ? (
        <Link to={props.to} className={className}>
          {content}
        </Link>
      ) : props.onClick ? (
        <button type="button" onClick={props.onClick} className={className}>
          {content}
        </button>
      ) : (
        <div className={className}>{content}</div>
      )}
    </li>
  );
}

/** Pending join requests of this building with "Одобри" / "Откажи" (built from the existing elements). */
export function JoinRequestsScreen() {
  const { buildingId } = useHome();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const incoming = useQuery({ queryKey: incomingKey, queryFn: fetchIncoming });
  const requests = incoming.data?.filter((r) => r.buildingId === buildingId) ?? [];

  const decide = useMutation({
    mutationFn: ({ request, approve }: { request: IncomingRequest; approve: boolean }) =>
      decideRequest(request.id, approve, reasons[request.id]),
    onSuccess: async (_, { request, approve }) => {
      setNotice(
        approve ? t.manage.approved(request.fullName) : t.manage.rejected(request.fullName),
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: incomingKey }),
        queryClient.invalidateQueries({ queryKey: homeKey(buildingId) }),
        queryClient.invalidateQueries({ queryKey: overviewKey }),
      ]);
    },
  });

  return (
    <AppLayout leading={<BackButton onClick={() => navigate(-1)} />} title={t.manage.requestsTitle}>
      {notice && (
        <div className="mb-4">
          <FormMessage kind="success">{notice}</FormMessage>
        </div>
      )}
      {decide.isError && (
        <div className="mb-4">
          <FormMessage kind="error">{errorMessage(decide.error)}</FormMessage>
        </div>
      )}
      {incoming.isPending && <Skeleton />}
      {incoming.data && requests.length === 0 && (
        <p className="type-body rounded-xl bg-surface p-5 text-text-muted">{t.manage.noRequests}</p>
      )}
      <ul className="flex flex-col gap-3">
        {requests.map((request) => (
          <li key={request.id} className="rounded-xl bg-surface p-4">
            <p className="type-title-3 text-text">{request.fullName}</p>
            <p className="type-caption mt-0.5 break-all text-text-muted">{request.email}</p>
            <p className="type-body mt-2 text-text">
              {t.buildings.unitIn(request.unit, request.entrance)} ·{' '}
              {request.role === 'OWNER' ? t.manage.asOwner : t.manage.asTenant}
            </p>
            {request.role === 'OWNER' && <HouseBookCheck request={request} />}
            <input
              type="text"
              value={reasons[request.id] ?? ''}
              maxLength={300}
              onChange={(e) => setReasons({ ...reasons, [request.id]: e.target.value })}
              placeholder={t.manage.reasonPlaceholder}
              aria-label={t.manage.reason}
              className="type-body mt-3 h-11 w-full rounded-md bg-surface px-3 text-text outline-1 -outline-offset-1 outline-border-strong placeholder:text-text-muted focus:outline-2 focus:outline-action"
            />
            <div className="mt-3 grid grid-cols-2 gap-3">
              <Button
                size="regular"
                variant="secondary"
                className="bg-action-soft"
                disabled={decide.isPending}
                onClick={() => decide.mutate({ request, approve: false })}
              >
                {t.manage.reject}
              </Button>
              <Button
                size="regular"
                disabled={decide.isPending}
                onClick={() => decide.mutate({ request, approve: true })}
              >
                {t.manage.approve}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </AppLayout>
  );
}

/** Who the house book lists for the unit, so the manager compares before approving an owner. */
function HouseBookCheck({ request }: { request: IncomingRequest }) {
  const names = request.houseBookOwners.join(', ');
  const [tone, text] =
    request.houseBookOwners.length === 0
      ? ['bg-action-soft text-text-muted', t.manage.houseBookNone]
      : request.matchesHouseBook
        ? ['bg-success-bg text-success', t.manage.houseBookMatch(names)]
        : ['bg-warning-bg text-warning', t.manage.houseBookOther(names)];
  return <p className={`type-caption mt-2 rounded-lg px-3 py-2 ${tone}`}>{text}</p>;
}

/** "Входове и управители" (Figma 745:2579), including the disputed-role explanation. */
export function EntrancesScreen() {
  const { home } = useHome();
  const navigate = useNavigate();
  const data = home.data;
  const entrances = data?.management?.entrances ?? [];
  const disputed = entrances.filter((e) => e.status === 'DISPUTED');

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(-1)} />}
      title={t.manage.entrancesTitle}
      description={
        data
          ? `${data.building.name} · ${data.managementMode === 'TOGETHER' ? t.manage.together : t.manage.separate}`
          : undefined
      }
    >
      <ul className="divide-y divide-border rounded-xl bg-surface px-4">
        {entrances.map((entrance) => {
          const tone =
            entrance.status === 'DISPUTED'
              ? 'bg-danger-bg text-danger'
              : entrance.status === 'AWAITING_MANAGER'
                ? 'bg-warning-bg text-warning'
                : entrance.managedByMe
                  ? 'bg-action-soft text-action'
                  : 'bg-success-bg text-success';
          const status =
            entrance.status === 'DISPUTED'
              ? t.manage.statusDisputed
              : entrance.status === 'AWAITING_MANAGER'
                ? t.manage.statusAwaiting
                : t.manage.statusReady;
          const line = entrance.managedByMe
            ? t.manage.youManage(entrance.unitCount)
            : entrance.status === 'AWAITING_MANAGER'
              ? t.manage.awaiting(entrance.unitCount)
              : t.manage.otherManager(entrance.unitCount);
          return (
            <li key={entrance.name} className="flex items-center gap-3 py-4">
              <span
                className={`type-body-strong flex size-10 shrink-0 items-center justify-center rounded-pill ${tone}`}
                aria-hidden="true"
              >
                {entrance.name}
              </span>
              <div className="min-w-0 flex-1">
                <p className="type-body-strong text-text">{t.create.entrance(entrance.name)}</p>
                <p className="type-caption mt-0.5 text-text-muted">{line}</p>
              </div>
              <span
                className={`type-caption-strong shrink-0 rounded-pill px-2.5 py-1 ${
                  entrance.status === 'ACTIVE' ? 'bg-success-bg text-success' : tone
                }`}
              >
                {status}
              </span>
            </li>
          );
        })}
      </ul>

      {disputed.map((entrance) => (
        <section key={entrance.name} className="mt-4 rounded-xl bg-surface p-4">
          <div className="flex items-start gap-3">
            <span
              className="flex size-10 shrink-0 items-center justify-center rounded-md bg-danger-bg text-danger"
              aria-hidden="true"
            >
              <AlertTriangle size={20} strokeWidth={1.8} />
            </span>
            <div>
              <p className="type-title-3 text-text">{t.manage.disputeTitle(entrance.name)}</p>
              <p className="type-caption mt-0.5 text-danger">{t.manage.disputeFrozen}</p>
            </div>
          </div>
          <p className="type-body mt-3 text-text-muted">{t.manage.disputeText}</p>
        </section>
      ))}
    </AppLayout>
  );
}
