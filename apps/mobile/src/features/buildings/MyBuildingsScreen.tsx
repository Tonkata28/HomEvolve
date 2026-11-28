import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Building2,
  ChevronRight,
  Clock,
  DoorOpen,
  KeyRound,
  MapPin,
  Plus,
  UserRound,
  X,
} from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { BuildingPhoto } from '../../components/BuildingPhoto';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { ProfileButton } from '../../components/ProfileMenu';
import { RoundButton } from '../../components/RoundButton';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import {
  cancelJoinRequest,
  fetchOverview,
  MyBuilding,
  MyRequest,
  overviewKey,
  Role,
} from './buildings-api';

/** The first screen after sign-in: my buildings and my open requests (Figma 745:2473, empty 714:3472). */
export function MyBuildingsScreen() {
  const navigate = useNavigate();
  const overview = useQuery({ queryKey: overviewKey, queryFn: fetchOverview });
  const [addOpen, setAddOpen] = useState(false);

  const isEmpty =
    overview.data && overview.data.buildings.length === 0 && overview.data.requests.length === 0;

  return (
    <AppLayout
      leading={<ProfileButton />}
      title={t.buildings.title}
      trailing={
        overview.data && !isEmpty ? (
          <div className="relative">
            <RoundButton
              label={t.buildings.add}
              size="large"
              aria-expanded={addOpen}
              onClick={() => setAddOpen((open) => !open)}
            >
              <Plus size={28} strokeWidth={1.6} />
            </RoundButton>
            {addOpen && (
              <>
                {/* A tap outside closes the menu. */}
                <button
                  type="button"
                  aria-label={t.chat.close}
                  className="fixed inset-0 z-10 cursor-default"
                  onClick={() => setAddOpen(false)}
                />
                <div
                  role="menu"
                  className="absolute top-full right-0 z-20 mt-2 w-72 overflow-hidden rounded-xl bg-surface p-1.5 shadow-speed-dial"
                >
                  <AddMenuItem
                    icon={KeyRound}
                    title={t.buildings.addMenuJoin}
                    text={t.buildings.addMenuJoinText}
                    onClick={() => navigate('/join')}
                  />
                  <AddMenuItem
                    icon={Building2}
                    title={t.buildings.addMenuCreate}
                    text={t.buildings.addMenuCreateText}
                    onClick={() => navigate('/buildings/new')}
                  />
                </div>
              </>
            )}
          </div>
        ) : undefined
      }
    >
      {overview.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
      {overview.isError && <FormMessage kind="error">{errorMessage(overview.error)}</FormMessage>}

      {isEmpty && (
        <section className="rounded-xl bg-surface p-6">
          <h2 className="type-title-2 text-text">{t.buildings.emptyTitle}</h2>
          <p className="type-body mt-3 text-text-muted">{t.buildings.emptyText}</p>
          <Button size="regular" className="mt-5" onClick={() => navigate('/join')}>
            {t.buildings.joinButton}
          </Button>
          <Button
            size="regular"
            variant="secondary"
            className="mt-3 bg-action-soft"
            onClick={() => navigate('/buildings/new')}
          >
            {t.buildings.createButton}
          </Button>
        </section>
      )}

      {overview.data && overview.data.buildings.length > 0 && (
        <ul className="divide-y divide-border rounded-xl bg-surface px-3.5">
          {overview.data.buildings.map((building) => (
            <BuildingRow key={building.id} building={building} />
          ))}
        </ul>
      )}

      {overview.data && overview.data.requests.length > 0 && (
        <section className={overview.data.buildings.length > 0 ? 'mt-8' : ''}>
          <h2 className="type-title-3 mb-3 text-text">{t.buildings.requestsTitle}</h2>
          <ul className="flex flex-col gap-3">
            {overview.data.requests.map((request) => (
              <RequestCard key={request.id} request={request} />
            ))}
          </ul>
        </section>
      )}
    </AppLayout>
  );
}

function BuildingRow({ building }: { building: MyBuilding }) {
  return (
    <li>
      <Link to={`/buildings/${building.id}`} className="flex items-center gap-3.5 py-3.5">
        <BuildingPhoto url={building.photoUrl} size={80} />
        <div className="min-w-0 flex-1">
          <p className="type-title-3 text-text">{building.name}</p>
          <p className="type-caption mt-1 flex gap-1 text-text-muted">
            <MapPin size={15} strokeWidth={1.6} className="mt-px shrink-0" aria-hidden="true" />
            <span>{t.buildings.address(building.address, building.city)}</span>
          </p>
          <RoleLine roles={building.roles} />
        </div>
        <ChevronRight
          size={20}
          strokeWidth={2}
          className="shrink-0 text-text-muted"
          aria-hidden="true"
        />
      </Link>
    </li>
  );
}

/**
 * "Управител на Вход Б · Ап. 7 във Вход А": the roles in blue, own apartments in amber,
 * as in the design. Each piece of information appears once.
 */
function RoleLine({ roles }: { roles: Role[] }) {
  const managers = roles.filter((role) => role.kind === 'MANAGER');
  const owned = roles.filter((role) => role.kind === 'OWNER');
  const lives = roles.filter((role) => role.kind === 'TENANT' || role.kind === 'RESIDENT');

  const blue: string[] = managers.map((role) =>
    role.entrance ? t.buildings.managerOf(role.entrance) : t.buildings.manager,
  );
  if (managers.length === 0 && owned.length > 0) blue.push(t.buildings.owner);
  if (managers.length === 0 && owned.length === 0 && lives.length > 0) {
    blue.push(
      lives.some((role) => role.kind === 'TENANT') ? t.buildings.tenant : t.buildings.resident,
    );
  }
  const amber = [...owned, ...lives].map((role) =>
    t.buildings.unitIn(role.unit ?? '', role.entrance ?? ''),
  );

  return (
    <p className="type-caption-strong mt-1.5">
      <span className="text-action">{blue.join(' · ')}</span>
      {amber.length > 0 && <span className="text-warning"> · {amber.join(' · ')}</span>}
    </p>
  );
}

function RequestCard({ request }: { request: MyRequest }) {
  const queryClient = useQueryClient();
  const cancel = useMutation({
    mutationFn: () => cancelJoinRequest(request.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: overviewKey }),
  });

  return (
    <li className="rounded-xl bg-surface p-3.5">
      <div className="flex gap-3.5">
        <BuildingPhoto url={request.building.photoUrl} size={64} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <p className="type-title-3 text-text">{request.building.name}</p>
            <button
              type="button"
              aria-label={t.buildings.cancelRequest}
              disabled={cancel.isPending}
              onClick={() => cancel.mutate()}
              className="-m-1 p-1 text-text-muted"
            >
              <X size={20} strokeWidth={1.8} />
            </button>
          </div>
          <span className="type-caption-strong mt-1.5 inline-flex items-center gap-1.5 rounded-pill bg-action-soft px-2.5 py-1 text-action">
            <Clock size={14} strokeWidth={2} aria-hidden="true" />
            {t.buildings.pending}
          </span>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            <Chip icon={<Building2 size={14} strokeWidth={1.8} />}>
              {t.buildings.entranceChip(request.entrance)}
            </Chip>
            <Chip icon={<DoorOpen size={14} strokeWidth={1.8} />}>
              {t.buildings.unitChip(request.unit)}
            </Chip>
            <Chip icon={<UserRound size={14} strokeWidth={1.8} />}>
              {request.role === 'OWNER' ? t.buildings.owner : t.buildings.tenant}
            </Chip>
          </div>
        </div>
      </div>
      {cancel.isError && (
        <div className="mt-3">
          <FormMessage kind="error">{errorMessage(cancel.error)}</FormMessage>
        </div>
      )}
    </li>
  );
}

function Chip({ icon, children }: { icon: ReactNode; children: string }) {
  return (
    <span className="type-caption inline-flex items-center gap-1.5 rounded-sm bg-bg px-2 py-1 text-text">
      <span aria-hidden="true" className="text-text-muted">
        {icon}
      </span>
      {children}
    </span>
  );
}

/** One choice in the „+“ menu: an icon, what it does, and in one line who it is for. */
function AddMenuItem({
  icon: Icon,
  title,
  text,
  onClick,
}: {
  icon: typeof Plus;
  title: string;
  text: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left hover:bg-action-soft focus-visible:bg-action-soft"
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-pill bg-action-soft text-action">
        <Icon size={20} strokeWidth={1.8} aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="type-body-strong block text-text">{title}</span>
        <span className="type-caption block text-text-muted">{text}</span>
      </span>
    </button>
  );
}
