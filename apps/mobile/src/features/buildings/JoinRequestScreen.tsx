import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronDown,
  House,
  Info,
  KeyRound,
  Plus,
  X,
} from 'lucide-react';
import { FormEvent, ReactNode, useId, useState } from 'react';
import { Navigate, useLocation, useNavigate, useParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { BuildingPhoto } from '../../components/BuildingPhoto';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { RoundButton } from '../../components/RoundButton';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { buildingKey } from '../building/building-api';
import {
  fetchUnitsToAdd,
  JoinRole,
  LookupResult,
  overviewKey,
  sendAddUnits,
  sendJoinRequest,
} from './buildings-api';

interface Pick {
  entranceId: string;
  unitId: string;
}

/** Step 2 of joining: role and apartment (Figma 714:4038 owner, 714:4067 tenant). */
export function JoinRequestScreen() {
  const navigate = useNavigate();
  const state = useLocation().state as { code: string; result: LookupResult } | null;
  // Opened directly (e.g. after a reload) there is no found building: start again.
  if (!state) return <Navigate to="/join" replace />;
  return (
    <JoinRequestForm
      result={state.result}
      onBack={() => navigate('/join')}
      send={(role, unitIds) => sendJoinRequest(state.code, role, unitIds)}
      sentTo="/home"
    />
  );
}

/**
 * „Добави обект“ in the Сграда tab: the same form for someone already in the building, without
 * typing the code again. The server knows the building and offers only units not yet mine.
 */
export function AddUnitScreen() {
  const navigate = useNavigate();
  const { buildingId = '' } = useParams();
  const back = `/buildings/${buildingId}/building`;
  const units = useQuery({
    queryKey: [...buildingKey(buildingId), 'add-units'],
    queryFn: () => fetchUnitsToAdd(buildingId),
  });
  const free = units.data?.entrances.filter((e) => e.units.length > 0) ?? [];

  if (units.data && free.length > 0) {
    return (
      <JoinRequestForm
        result={{ ...units.data, entrances: free }}
        title={t.building.addUnitTitle}
        description={t.building.addUnitDescription}
        onBack={() => navigate(back)}
        send={(role, unitIds) => sendAddUnits(buildingId, role, unitIds)}
        sentTo={back}
        found={false}
      />
    );
  }
  return (
    <AppLayout
      leading={
        <RoundButton label={t.common.back} tone="action" onClick={() => navigate(back)}>
          <ArrowLeft size={22} strokeWidth={2} />
        </RoundButton>
      }
      title={t.building.addUnitTitle}
    >
      {units.isError && <FormMessage kind="error">{errorMessage(units.error)}</FormMessage>}
      {units.data && (
        <p className="type-body rounded-xl bg-surface p-4 text-text-muted">
          {t.building.nothingToAdd}
        </p>
      )}
    </AppLayout>
  );
}

function JoinRequestForm({
  result,
  title = t.join.requestTitle,
  description = t.join.requestDescription,
  onBack,
  send: sendRequest,
  sentTo,
  found = true,
}: {
  result: LookupResult;
  title?: string;
  description?: string;
  onBack: () => void;
  send: (role: JoinRole, unitIds: string[]) => Promise<unknown>;
  /** Where to go once the request is sent. */
  sentTo: string;
  /** „Сградата е намерена“: only after typing a code. */
  found?: boolean;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const firstEntrance = result.entrances[0]?.id ?? '';
  const [role, setRole] = useState<JoinRole>('OWNER');
  const [picks, setPicks] = useState<Pick[]>([{ entranceId: firstEntrance, unitId: '' }]);
  const [showErrors, setShowErrors] = useState(false);

  // A tenant asks for exactly one apartment; extra rows only make sense for an owner.
  const visiblePicks = role === 'OWNER' ? picks : picks.slice(0, 1);
  const unitIds = visiblePicks.map((pick) => pick.unitId);
  const complete = unitIds.every(Boolean);

  const send = useMutation({
    mutationFn: () => sendRequest(role, [...new Set(unitIds)]),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: overviewKey });
      // „Моите обекти“ shows the new request as waiting.
      await queryClient.invalidateQueries({ queryKey: ['building'] });
      navigate(sentTo, { replace: true });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    setShowErrors(true);
    if (complete) send.mutate();
  }

  function update(index: number, change: Partial<Pick>) {
    setPicks((current) => current.map((pick, i) => (i === index ? { ...pick, ...change } : pick)));
  }

  return (
    <AppLayout
      leading={
        <RoundButton label={t.common.back} tone="action" onClick={onBack}>
          <ArrowLeft size={22} strokeWidth={2} />
        </RoundButton>
      }
      title={title}
      description={description}
    >
      <form noValidate onSubmit={submit} className="rounded-xl bg-surface p-5">
        <div className="flex items-center gap-3.5 rounded-lg bg-action-soft p-3">
          <BuildingPhoto url={result.building.photoUrl} size={64} />
          <div className="min-w-0">
            <p className="type-title-3 text-text">{result.building.name}</p>
            <p className="type-caption mt-0.5 text-text-muted">
              {t.buildings.address(result.building.address, result.building.city)}
            </p>
            {found && (
              <p className="type-caption-strong mt-1 flex items-center gap-1 text-success">
                <Check size={14} strokeWidth={2.5} aria-hidden="true" />
                {t.join.found}
              </p>
            )}
          </div>
        </div>

        <fieldset className="mt-5">
          <legend className="type-title-2 text-text">{t.join.roleQuestion}</legend>
          <div className="mt-3 flex flex-col gap-3">
            <RoleOption
              selected={role === 'OWNER'}
              onSelect={() => setRole('OWNER')}
              icon={<House size={22} strokeWidth={1.6} />}
              title={t.join.ownerTitle}
              text={t.join.ownerText}
            />
            <RoleOption
              selected={role === 'TENANT'}
              onSelect={() => setRole('TENANT')}
              icon={<KeyRound size={22} strokeWidth={1.6} />}
              title={t.join.tenantTitle}
              text={t.join.tenantText}
            />
          </div>
        </fieldset>

        <div className="mt-4 flex flex-col gap-3">
          {visiblePicks.map((pick, index) => (
            <UnitPicker
              key={index}
              result={result}
              pick={pick}
              showError={showErrors && !pick.unitId}
              hideLabels={index > 0}
              onChange={(change) => update(index, change)}
              onRemove={
                index > 0
                  ? () => setPicks((current) => current.filter((_, i) => i !== index))
                  : undefined
              }
            />
          ))}
        </div>

        {role === 'OWNER' ? (
          picks.length < 10 && (
            <button
              type="button"
              onClick={() =>
                setPicks((current) => [...current, { entranceId: firstEntrance, unitId: '' }])
              }
              className="type-link mt-4 flex items-center gap-2 text-action"
            >
              <Plus size={18} strokeWidth={2} aria-hidden="true" />
              {t.join.addUnit}
            </button>
          )
        ) : (
          <p className="type-link mt-4 flex items-center gap-2 text-action">
            {t.join.ownerConfirms}
            <span title={t.join.ownerConfirmsInfo} className="inline-flex">
              <Info size={18} strokeWidth={1.8} aria-label={t.join.ownerConfirmsInfo} />
            </span>
          </p>
        )}

        <p className="type-body mt-4 rounded-lg bg-action-soft px-4 py-3 text-action">
          {role === 'OWNER' ? t.join.toManager : t.join.toOwner}
        </p>

        {send.isError && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(send.error)}</FormMessage>
          </div>
        )}

        <Button type="submit" size="regular" className="mt-4" loading={send.isPending}>
          {t.join.send}
          <ArrowRight size={22} strokeWidth={2} aria-hidden="true" />
        </Button>
      </form>
    </AppLayout>
  );
}

function RoleOption(props: {
  selected: boolean;
  onSelect: () => void;
  icon: ReactNode;
  title: string;
  text: string;
}) {
  return (
    <label
      className={`flex cursor-pointer items-center gap-3 rounded-lg p-4 outline -outline-offset-1 ${
        props.selected
          ? 'bg-action-soft outline-2 outline-action'
          : 'outline-1 outline-border-strong'
      }`}
    >
      <span aria-hidden="true" className="text-action">
        {props.icon}
      </span>
      <span className="min-w-0 flex-1">
        <span className="type-title-3 block text-text">{props.title}</span>
        <span className="type-caption mt-0.5 block text-text-muted">{props.text}</span>
      </span>
      <input
        type="radio"
        name="role"
        checked={props.selected}
        onChange={props.onSelect}
        className="size-5 accent-(--color-action)"
      />
    </label>
  );
}

function UnitPicker(props: {
  result: LookupResult;
  pick: Pick;
  showError: boolean;
  /** Extra rows repeat the same labels; screen readers still hear them. */
  hideLabels?: boolean;
  onChange: (change: Partial<Pick>) => void;
  onRemove?: () => void;
}) {
  const entrance =
    props.result.entrances.find((e) => e.id === props.pick.entranceId) ?? props.result.entrances[0];
  return (
    <div className="flex items-end gap-3">
      <Select
        label={t.join.entrance}
        hideLabel={props.hideLabels}
        className="w-[96px]"
        value={props.pick.entranceId}
        // A different entrance has different apartments, so the apartment is chosen again.
        onChange={(value) => props.onChange({ entranceId: value, unitId: '' })}
      >
        {props.result.entrances.map((e) => (
          <option key={e.id} value={e.id}>
            {e.name}
          </option>
        ))}
      </Select>
      <Select
        label={t.join.unit}
        hideLabel={props.hideLabels}
        className="min-w-0 flex-1"
        value={props.pick.unitId}
        invalid={props.showError}
        onChange={(value) => props.onChange({ unitId: value })}
      >
        <option value="" disabled>
          {t.join.choose}
        </option>
        {entrance?.units.map((unit) => (
          <option key={unit.id} value={unit.id}>
            {t.join.unitOption(unit.number, unit.floor)}
          </option>
        ))}
      </Select>
      {props.onRemove && (
        <button
          type="button"
          aria-label={t.join.removeUnit}
          onClick={props.onRemove}
          className="mb-3.5 p-1 text-text-muted"
        >
          <X size={20} strokeWidth={1.8} />
        </button>
      )}
    </div>
  );
}

function Select(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
  className?: string;
  invalid?: boolean;
  hideLabel?: boolean;
}) {
  const id = useId();
  return (
    <div className={`flex flex-col gap-2 ${props.className ?? ''}`}>
      <label htmlFor={id} className={props.hideLabel ? 'sr-only' : 'type-caption-strong text-text'}>
        {props.label}
      </label>
      <div className="relative">
        <select
          id={id}
          value={props.value}
          aria-invalid={props.invalid}
          onChange={(event) => props.onChange(event.target.value)}
          className={`type-body h-(--control-height) w-full appearance-none rounded-md bg-surface pr-9 pl-4 text-text outline -outline-offset-1 ${
            props.invalid
              ? 'outline-2 outline-danger'
              : 'outline-1 outline-border-strong focus:outline-2 focus:outline-action'
          }`}
        >
          {props.children}
        </select>
        <ChevronDown
          size={18}
          strokeWidth={2}
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-text"
        />
      </div>
    </div>
  );
}
