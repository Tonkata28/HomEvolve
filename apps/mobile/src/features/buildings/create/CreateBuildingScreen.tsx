import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, FileText, Plus, Search, Upload, X } from 'lucide-react';
import { ReactNode, useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { ChoiceCard, ToggleChip } from '../../../components/ChoiceCard';
import { FormMessage } from '../../../components/FormMessage';
import { StepLayout } from '../../../components/StepLayout';
import { TextField } from '../../../components/TextField';
import { ApiRequestError } from '../../../lib/api-client';
import { errorMessage } from '../../../lib/error-message';
import { MAX_FILE_BYTES, OcrProgress, readHouseBook } from '../../../lib/ocr';
import { locale, t } from '../../../strings';
import { RegionSelect } from '../../services/ServicesScreens';
import { fetchPlaces, placesKey } from '../../services/services-api';
import { overviewKey } from '../buildings-api';
import { createBuilding } from './create-api';
import { parseHouseBook } from './house-book-parser';
import {
  applyBook,
  EntranceDraft,
  emptyWizard,
  entranceIsValid,
  formatIban,
  generateUnits,
  ibanIsValid,
  looksPersonal,
  managedEntrances,
  needsReview,
  nextEntranceName,
  ownerCount,
  reviewCount,
  splitOwners,
  unitsWithOwner,
  toPayload,
  totalUnits,
  WizardState,
} from './create-model';

type Step = 'data' | 'entrances' | 'role' | 'book' | 'bookReview' | 'bank' | 'review';
const ORDER: Step[] = ['data', 'entrances', 'role', 'book', 'bookReview', 'bank', 'review'];
/** "Стъпка N от 5": my entrances belong to step 2 and checking the house book to step 3, as in the design. */
const NUMBER: Record<Step, number> = {
  data: 1,
  entrances: 2,
  role: 2,
  book: 3,
  bookReview: 3,
  bank: 4,
  review: 5,
};

type Errors = Record<string, string>;

/** Server field → the step where it can be fixed. */
function stepOf(field: string): Step {
  if (['name', 'city', 'region', 'address', 'postalCode'].includes(field)) return 'data';
  if (field.startsWith('bankAccount')) return 'bank';
  if (field === 'managedEntrances' || field === 'myUnit') return 'role';
  return 'entrances';
}

/** Creating a building in five steps (Figma row 3: 714:3691 … 714:3811). */
export function CreateBuildingScreen() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [state, setState] = useState<WizardState>(emptyWizard);
  const [step, setStep] = useState<Step>('data');
  const [errors, setErrors] = useState<Errors>({});
  /** After "Промени" on the review the next button returns straight to the review. */
  const [fromReview, setFromReview] = useState(false);

  const update = (change: Partial<WizardState>) =>
    setState((current) => ({ ...current, ...change }));

  const create = useMutation({
    mutationFn: () => createBuilding(toPayload(state)),
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: overviewKey });
      navigate('/buildings/created', { replace: true, state: { created } });
    },
    onError: (error) => {
      // A field the server refused sends the person back to the step where it can be fixed.
      if (error instanceof ApiRequestError && Object.keys(error.fields).length > 0) {
        setErrors(error.fields);
        setStep(stepOf(Object.keys(error.fields)[0]!));
      }
    },
  });

  function go(next: Step) {
    setErrors({});
    setStep(next);
    window.scrollTo(0, 0);
  }

  function back() {
    if (step === 'data') return navigate('/home');
    if (fromReview) return go('review');
    go(ORDER[ORDER.indexOf(step) - 1]!);
  }

  function forward() {
    const problems = validate(step, state);
    setErrors(problems);
    if (Object.keys(problems).length > 0) return;
    if (step === 'review') return create.mutate();
    if (fromReview && step !== 'entrances') return go('review');
    go(ORDER[ORDER.indexOf(step) + 1]!);
  }

  function edit(target: Step) {
    setFromReview(true);
    go(target);
  }

  const common = {
    step: NUMBER[step],
    total: 5,
    onBack: back,
    onAction: forward,
    action: step === 'review' ? t.create.finish : t.create.next,
  };

  switch (step) {
    case 'data':
      return (
        <StepLayout {...common} title={t.create.dataTitle}>
          <DataStep state={state} update={update} errors={errors} />
        </StepLayout>
      );
    case 'entrances':
      return (
        <StepLayout {...common} title={t.create.entrancesTitle}>
          <EntrancesStep state={state} update={update} errors={errors} />
        </StepLayout>
      );
    case 'role':
      return (
        <StepLayout
          {...common}
          title={
            state.mode === 'SEPARATE' ? t.create.roleTitleSeparate : t.create.roleTitleTogether
          }
          description={state.mode === 'SEPARATE' ? t.create.roleText : undefined}
        >
          <RoleStep state={state} update={update} errors={errors} />
        </StepLayout>
      );
    case 'book':
      return (
        <StepLayout {...common} title={t.create.bookTitle}>
          <UploadStep
            state={state}
            setState={setState}
            errors={errors}
            onManual={() => {
              setState((current) => ({ ...current, book: null, flagged: {}, unmatched: [] }));
              go('bookReview');
            }}
          />
        </StepLayout>
      );
    case 'bookReview':
      return (
        <StepLayout {...common} title={state.book ? t.create.reviewBookTitle : t.create.bookTitle}>
          <BookReviewStep state={state} update={update} onReplace={() => go('book')} />
        </StepLayout>
      );
    case 'bank':
      return (
        <StepLayout {...common} title={t.create.bankTitle}>
          <BankStep state={state} update={update} errors={errors} />
        </StepLayout>
      );
    case 'review':
      return (
        <StepLayout {...common} title={t.create.reviewTitle} loading={create.isPending}>
          <ReviewStep state={state} onEdit={edit} />
          {create.isError &&
            !(
              create.error instanceof ApiRequestError && Object.keys(create.error.fields).length
            ) && (
              <div className="mt-4">
                <FormMessage kind="error">{errorMessage(create.error)}</FormMessage>
              </div>
            )}
        </StepLayout>
      );
  }
}

function validate(step: Step, state: WizardState): Errors {
  const errors: Errors = {};
  if (step === 'data') {
    for (const field of ['name', 'city', 'address'] as const) {
      if (state[field].trim().length < 2) errors[field] = t.create.required;
    }
    if (!state.region) errors.region = t.create.regionPick;
    if (state.postalCode.trim() && !/^\d{4}$/.test(state.postalCode.trim()))
      errors.postalCode = t.extra.postalCode;
  }
  if (step === 'entrances' && !state.entrances.every(entranceIsValid))
    errors.entrances = t.create.countError;
  if (step === 'book' && !state.book) errors.book = t.create.uploadFirst;
  if (step === 'role') {
    if (state.mode === 'SEPARATE' && state.managed.length === 0)
      errors.managedEntrances = t.create.pickManaged;
    if (state.myEntrance && !state.myNumber) errors.myUnit = t.create.pickApartment;
  }
  if (step === 'bank') {
    if (state.holder.trim().length < 2) errors['bankAccount.holder'] = t.create.required;
    if (!ibanIsValid(state.iban)) errors['bankAccount.iban'] = t.create.ibanInvalid;
    if (state.bankName.trim().length < 2) errors['bankAccount.bankName'] = t.create.required;
  }
  return errors;
}

interface StepProps {
  state: WizardState;
  update: (change: Partial<WizardState>) => void;
  errors: Errors;
}

function DataStep({ state, update, errors }: StepProps) {
  const places = useQuery({ queryKey: placesKey, queryFn: fetchPlaces, staleTime: Infinity });
  const towns = places.data?.towns ?? [];
  // A known town fills in its region; the person can still change it (e.g. a village).
  const regionOf = (city: string) => {
    const key = city
      .trim()
      .replace(/^(гр\.?|град|с\.|село)\s*/i, '')
      .toLocaleLowerCase(locale);
    const matches = towns.filter((town) => town.name.toLocaleLowerCase(locale) === key);
    return matches.length === 1 ? matches[0]!.region : null;
  };
  const typeCity = (city: string) => {
    const region = regionOf(city);
    update(region ? { city, region } : { city });
  };
  // The town was typed before the list of towns arrived.
  useEffect(() => {
    if (towns.length && state.city && !state.region) {
      const region = regionOf(state.city);
      if (region) update({ region });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [towns.length]);
  return (
    <div className="flex flex-col gap-4">
      <TextField
        label={t.create.name}
        placeholder={t.create.namePlaceholder}
        value={state.name}
        error={errors.name}
        onChange={(e) => update({ name: e.target.value })}
      />
      <TextField
        label={t.create.city}
        placeholder={t.create.cityPlaceholder}
        value={state.city}
        error={errors.city}
        list="create-building-towns"
        autoComplete="off"
        onChange={(e) => typeCity(e.target.value)}
      />
      <datalist id="create-building-towns">
        {towns.map((town) => (
          <option key={`${town.name}-${town.region}`} value={town.name} />
        ))}
      </datalist>
      <div className="flex flex-col gap-1.5">
        <RegionSelect
          label={t.create.region}
          value={state.region}
          regions={places.data?.regions ?? []}
          onChange={(region) => update({ region })}
        />
        <p className={`type-caption ${errors.region ? 'text-danger' : 'text-text-muted'}`}>
          {errors.region ?? t.create.regionHint}
        </p>
      </div>
      <TextField
        label={t.create.address}
        placeholder={t.create.addressPlaceholder}
        value={state.address}
        error={errors.address}
        onChange={(e) => update({ address: e.target.value })}
      />
      <TextField
        className="w-[172px]"
        label={t.create.postalCode}
        placeholder={t.create.postalCodePlaceholder}
        inputMode="numeric"
        maxLength={4}
        value={state.postalCode}
        error={errors.postalCode}
        errorPlacement="below"
        onChange={(e) => update({ postalCode: e.target.value })}
      />
    </div>
  );
}

function EntrancesStep({ state, update, errors }: StepProps) {
  const setEntrance = (index: number, change: Partial<WizardState['entrances'][number]>) =>
    update({ entrances: state.entrances.map((e, i) => (i === index ? { ...e, ...change } : e)) });

  function remove(index: number) {
    const removed = state.entrances[index]!.name;
    update({
      entrances: state.entrances.filter((_, i) => i !== index),
      managed: state.managed.filter((name) => name !== removed),
      myEntrance: state.myEntrance === removed ? null : state.myEntrance,
    });
  }

  return (
    <div>
      <div className="flex flex-col gap-3">
        {state.entrances.map((entrance, index) => (
          <div key={entrance.name} className="flex items-center gap-3 rounded-xl bg-surface p-4">
            <span className="type-title-3 min-w-0 flex-1 text-text">
              {t.create.entrance(entrance.name)}
            </span>
            <CountBox
              label={t.create.floors}
              value={entrance.floors}
              invalid={Boolean(errors.entrances) && !entranceIsValid(entrance)}
              onChange={(floors) => setEntrance(index, { floors })}
            />
            <CountBox
              label={t.create.units}
              value={entrance.units}
              invalid={Boolean(errors.entrances) && !entranceIsValid(entrance)}
              onChange={(units) => setEntrance(index, { units })}
            />
            {/* Every row keeps the room of the remove button, so the boxes line up. */}
            {state.entrances.length > 1 &&
              (index > 0 ? (
                <button
                  type="button"
                  aria-label={t.create.removeEntrance(entrance.name)}
                  onClick={() => remove(index)}
                  className="-mr-1 w-7 p-1 text-text-muted"
                >
                  <X size={18} strokeWidth={1.8} />
                </button>
              ) : (
                <span className="-mr-1 w-7" aria-hidden="true" />
              ))}
          </div>
        ))}
      </div>
      {errors.entrances && (
        <p role="alert" className="type-caption mt-2 text-danger">
          {errors.entrances}
        </p>
      )}

      <div className="mt-4 flex items-center justify-between gap-3">
        {state.entrances.length < 20 && (
          <button
            type="button"
            onClick={() =>
              update({
                entrances: [
                  ...state.entrances,
                  {
                    name: nextEntranceName(state.entrances.map((e) => e.name)),
                    floors: '',
                    units: '',
                    owners: {},
                  },
                ],
              })
            }
            className="type-link flex items-center gap-1.5 text-action"
          >
            <Plus size={16} strokeWidth={2.2} aria-hidden="true" />
            {t.create.addEntrance}
          </button>
        )}
        <span className="type-caption text-text-muted">
          {t.create.total(state.entrances.length, totalUnits(state.entrances))}
        </span>
      </div>

      <fieldset className="mt-7">
        <legend className="type-title-3 text-text">{t.create.modeQuestion}</legend>
        <div className="mt-3 flex flex-col gap-3">
          <ChoiceCard
            name="mode"
            radio="left"
            selected={state.mode === 'TOGETHER'}
            onSelect={() => update({ mode: 'TOGETHER' })}
            title={t.create.together}
            text={t.create.togetherText}
          />
          <ChoiceCard
            name="mode"
            radio="left"
            selected={state.mode === 'SEPARATE'}
            onSelect={() => update({ mode: 'SEPARATE' })}
            title={t.create.separate}
            text={t.create.separateText}
          />
        </div>
      </fieldset>
      <p className="type-caption mt-4 text-text-muted">{t.create.modeHint}</p>
    </div>
  );
}

function CountBox({
  label,
  value,
  invalid,
  onChange,
}: {
  label: string;
  value: string;
  invalid: boolean;
  onChange: (v: string) => void;
}) {
  return (
    <label
      className={`flex w-[84px] flex-col rounded-md bg-bg px-3 py-2 ${invalid ? 'outline-2 -outline-offset-2 outline-danger' : ''}`}
    >
      <span className="type-micro text-text-muted">{label}</span>
      <input
        inputMode="numeric"
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, '').slice(0, 3))}
        aria-invalid={invalid}
        className="type-title-2 w-full bg-transparent text-text outline-none"
      />
    </label>
  );
}

function RoleStep({ state, update, errors }: StepProps) {
  const names = state.entrances.map((e) => e.name);
  const managed = managedEntrances(state);
  const myUnits = state.myEntrance
    ? generateUnits(state.entrances.find((e) => e.name === state.myEntrance)!)
    : [];

  const toggle = (name: string) =>
    update({
      managed: state.managed.includes(name)
        ? state.managed.filter((n) => n !== name)
        : [...state.managed, name],
    });

  return (
    <div>
      {state.mode === 'SEPARATE' && (
        <>
          <div className="flex flex-wrap gap-2">
            {names.map((name) => (
              <ToggleChip
                key={name}
                selected={state.managed.includes(name)}
                onClick={() => toggle(name)}
              >
                {t.create.entrance(name)}
              </ToggleChip>
            ))}
          </div>
          {errors.managedEntrances && (
            <p role="alert" className="type-caption mt-2 text-danger">
              {errors.managedEntrances}
            </p>
          )}
        </>
      )}

      <h2 className={`type-title-3 text-text ${state.mode === 'SEPARATE' ? 'mt-7' : ''}`}>
        {t.create.apartmentQuestion}
      </h2>
      <p className="type-caption mt-1 text-text-muted">{t.create.apartmentHint}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <ToggleChip
          selected={state.myEntrance === null}
          onClick={() => update({ myEntrance: null, myNumber: '' })}
        >
          {t.create.noApartment}
        </ToggleChip>
        {names.map((name) => (
          <ToggleChip
            key={name}
            selected={state.myEntrance === name}
            onClick={() => update({ myEntrance: name, myNumber: '' })}
          >
            {names.length === 1 ? t.create.haveApartment : t.create.inEntrance(name)}
          </ToggleChip>
        ))}
      </div>

      {state.myEntrance && (
        <label className="mt-4 flex flex-col gap-2">
          <span className="type-label text-text">{t.create.apartmentNumber}</span>
          <select
            value={state.myNumber}
            onChange={(e) => update({ myNumber: e.target.value })}
            aria-invalid={Boolean(errors.myUnit)}
            className={`type-input h-(--control-height) rounded-md bg-surface px-4 text-text outline -outline-offset-1 ${
              errors.myUnit ? 'outline-2 outline-danger' : 'outline-1 outline-border-strong'
            }`}
          >
            <option value="" disabled>
              {t.join.choose}
            </option>
            {myUnits.map((unit) => (
              <option key={unit.number} value={unit.number}>
                {t.join.unitOption(unit.number, unit.floor)}
              </option>
            ))}
          </select>
          {errors.myUnit && (
            <span role="alert" className="type-caption text-danger">
              {errors.myUnit}
            </span>
          )}
        </label>
      )}

      <RoleSummary state={state} managed={managed} />
    </div>
  );
}

/** The explanation card under the choices (741:2308): what the person becomes. */
function RoleSummary({ state, managed }: { state: WizardState; managed: string[] }) {
  if (state.mode === 'SEPARATE' && managed.length === 0) return null;
  const managerLine =
    state.mode === 'TOGETHER'
      ? t.create.summaryManager
      : t.create.summaryManagerOf(managed.join(', '));
  const mine = state.myEntrance;
  const foreign = mine !== null && !managed.includes(mine);

  let text: string = t.create.summaryNoApartment;
  if (mine && !foreign) text = t.create.summaryOwnerManager;
  if (mine && foreign) text = t.create.summaryForeign(mine, managed.join(', '));

  return (
    <div className="mt-6 rounded-xl bg-surface p-4">
      <p className="type-body-strong text-text">
        {managerLine}
        {mine && state.mode === 'SEPARATE' && foreign && ` · ${t.create.summaryOwner(mine)}`}
      </p>
      <p className="type-caption mt-1.5 text-text-muted">{text}</p>
    </div>
  );
}

function UploadStep(props: {
  state: WizardState;
  setState: (change: (current: WizardState) => WizardState) => void;
  errors: Errors;
  onManual: () => void;
}) {
  const { state, setState, errors, onManual } = props;
  const [progress, setProgress] = useState<OcrProgress | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [file, setFile] = useState<{ name: string; size: number } | null>(
    state.book ? { name: state.book.fileName, size: state.book.fileSize } : null,
  );

  async function choose(chosen: File | undefined) {
    if (!chosen) return;
    setProblem(null);
    if (chosen.size > MAX_FILE_BYTES) return setProblem(t.create.fileTooBig);
    setFile({ name: chosen.name, size: chosen.size });
    setProgress({ stage: 'reading', percent: 0 });
    try {
      const text = await readHouseBook(chosen, setProgress);
      const entries = parseHouseBook(
        text,
        state.entrances.map((e) => e.name),
      );
      if (entries.length === 0) {
        setFile(null);
        return setProblem(t.create.nothingRecognized);
      }
      const book = {
        fileName: chosen.name,
        fileSize: chosen.size,
        processedAt: new Date().toISOString(),
      };
      setState((current) => applyBook(current, entries, book));
    } catch {
      setFile(null);
      setProblem(t.create.fileFailed);
    } finally {
      setProgress(null);
    }
  }

  const status = progress
    ? progress.stage === 'reading'
      ? t.create.reading(progress.percent)
      : t.create.recognizing(progress.percent)
    : file && t.create.recognized(fileSize(file.size));

  return (
    <div className="flex h-full flex-col">
      <label
        className={`flex cursor-pointer flex-col items-center rounded-xl border-2 border-dashed px-6 py-8 text-center ${
          errors.book ? 'border-danger bg-danger-bg' : 'border-action/60 bg-action-soft'
        }`}
      >
        <Upload size={30} strokeWidth={1.6} className="text-action" aria-hidden="true" />
        <span className="type-title-3 mt-3 text-action">{t.create.upload}</span>
        <span className="type-caption mt-1 text-text-muted">{t.create.uploadHint}</span>
        {/* On a phone "image/*" also offers the camera. */}
        <input
          type="file"
          accept="application/pdf,image/*"
          className="sr-only"
          aria-label={t.create.upload}
          disabled={progress !== null}
          onChange={(event) => {
            void choose(event.target.files?.[0]);
            event.target.value = '';
          }}
        />
      </label>
      {errors.book && (
        <p role="alert" className="type-caption mt-2 text-danger">
          {errors.book}
        </p>
      )}

      {file && (
        <div className="mt-4 flex items-center gap-3 rounded-xl bg-surface p-3.5">
          <span
            className="flex size-11 shrink-0 items-center justify-center rounded-md bg-danger-bg text-danger"
            aria-hidden="true"
          >
            <FileText size={22} strokeWidth={1.7} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="type-body-strong truncate text-text">{file.name}</p>
            <p className="type-caption mt-0.5 text-text-muted" role="status">
              {status}
            </p>
          </div>
          {!progress && (
            <button
              type="button"
              aria-label={t.create.removeFile}
              className="p-1 text-text-muted"
              onClick={() => {
                setFile(null);
                setState((current) => ({
                  ...current,
                  book: null,
                  flagged: {},
                  unmatched: [],
                  entrances: current.entrances.map((e) => ({ ...e, owners: {} })),
                }));
              }}
            >
              <X size={20} strokeWidth={1.8} />
            </button>
          )}
        </div>
      )}
      {problem && (
        <div className="mt-4">
          <FormMessage kind="error">{problem}</FormMessage>
        </div>
      )}

      <p className="type-caption mt-4 text-text-muted">{t.create.bookExplain}</p>
      <p className="type-caption mt-2 text-text-muted">{t.create.photoTips}</p>

      <button type="button" onClick={onManual} className="type-link mt-8 self-center text-action">
        {t.create.manual}
      </button>
    </div>
  );
}

function fileSize(bytes: number): string {
  return bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
    : `${Math.ceil(bytes / 1024)} KB`;
}

function BookReviewStep({
  state,
  update,
  onReplace,
}: {
  state: WizardState;
  update: StepProps['update'];
  onReplace: () => void;
}) {
  const [query, setQuery] = useState('');
  const [onlyReview, setOnlyReview] = useState(false);
  const units = totalUnits(state.entrances);
  const owners = ownerCount(state.entrances);
  const review = state.book ? reviewCount(state) : units - unitsWithOwner(state);
  const isOpen = (entrance: EntranceDraft, number: string) =>
    state.book
      ? needsReview(state, entrance, number)
      : splitOwners(entrance.owners[number]).length === 0;

  const setOwner = (entranceName: string, number: string, owner: string) =>
    update({
      entrances: state.entrances.map((e) =>
        e.name === entranceName ? { ...e, owners: { ...e.owners, [number]: owner } } : e,
      ),
      // Typing a name means the person has checked this apartment.
      flagged: {
        ...state.flagged,
        [entranceName]: (state.flagged[entranceName] ?? []).filter((n) => n !== number),
      },
    });

  const needle = query.trim().toLowerCase();
  const visible = state.entrances.map((entrance) => ({
    entrance,
    units: generateUnits(entrance).filter((unit) => {
      const owner = (entrance.owners[unit.number] ?? '').trim();
      if (onlyReview && !isOpen(entrance, unit.number)) return false;
      return !needle || unit.number === needle || owner.toLowerCase().includes(needle);
    }),
  }));
  const anything = visible.some((group) => group.units.length > 0);

  return (
    <div>
      {state.book && (
        <div className="mb-4 flex items-center gap-3 rounded-xl bg-surface p-3.5">
          <span
            className="flex size-11 shrink-0 items-center justify-center rounded-md bg-danger-bg text-danger"
            aria-hidden="true"
          >
            <FileText size={22} strokeWidth={1.7} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="type-body-strong truncate text-text">{state.book.fileName}</p>
            <p className="type-caption mt-0.5 text-text-muted">
              {t.create.processed(
                new Date(state.book.processedAt).toLocaleString(locale, {
                  dateStyle: 'short',
                  timeStyle: 'short',
                }),
              )}
            </p>
          </div>
          <button type="button" onClick={onReplace} className="type-link text-action">
            {t.create.replace}
          </button>
        </div>
      )}

      <div className="grid grid-cols-3 gap-2">
        <Stat value={units} label={t.create.statUnits} />
        <Stat value={owners} label={t.create.statOwners} />
        <Stat
          value={review}
          label={state.book ? t.create.statReview : t.create.statMissing}
          warning={review > 0}
        />
      </div>

      {state.unmatched.length > 0 && (
        <div
          className="type-caption mt-4 rounded-md bg-warning-bg px-4 py-3 text-warning"
          role="status"
        >
          <p className="type-caption-strong">{t.create.unmatchedTitle}</p>
          <ul className="mt-1 list-disc pl-4">
            {state.unmatched.map((row) => (
              <li key={row}>{row}</li>
            ))}
          </ul>
        </div>
      )}

      <label className="mt-4 flex h-(--control-height) items-center gap-2 rounded-lg bg-surface px-4">
        <Search size={20} strokeWidth={1.8} className="text-text-muted" aria-hidden="true" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t.create.search}
          aria-label={t.create.search}
          className="type-body min-w-0 flex-1 bg-transparent text-text outline-none placeholder:text-text-muted"
        />
      </label>

      <div className="mt-3 flex gap-2">
        <ToggleChip selected={!onlyReview} onClick={() => setOnlyReview(false)}>
          {t.create.filterAll(units)}
        </ToggleChip>
        <ToggleChip selected={onlyReview} onClick={() => setOnlyReview(true)}>
          {state.book ? t.create.filterReview(review) : t.create.filterMissing(review)}
        </ToggleChip>
      </div>

      <div className="mt-4 flex flex-col gap-3">
        {visible.map(({ entrance, units: list }) =>
          list.length === 0 ? null : (
            <section key={entrance.name} className="overflow-hidden rounded-xl bg-surface pt-3">
              <h2 className="type-caption px-4 text-text-muted">
                {t.create.entranceUnits(entrance.name, generateUnits(entrance).length)}
              </h2>
              <ul className="mt-1 divide-y divide-border">
                {list.map((unit) => {
                  const flaggedRow =
                    Boolean(state.book) && needsReview(state, entrance, unit.number);
                  const label = t.create.unitRow(unit.number, unit.floor);
                  return (
                    <li
                      key={unit.number}
                      className={`px-4 py-2.5 ${flaggedRow ? 'bg-warning-bg' : ''}`}
                    >
                      <div className="flex items-center gap-3">
                        <span className="type-body-strong w-[112px] shrink-0 text-text">
                          {label}
                        </span>
                        <input
                          value={entrance.owners[unit.number] ?? ''}
                          onChange={(e) => setOwner(entrance.name, unit.number, e.target.value)}
                          placeholder={t.create.ownerPlaceholder}
                          aria-label={`${label} — ${t.create.ownerPlaceholder}`}
                          className="type-body min-w-0 flex-1 rounded-sm bg-bg px-3 py-2 text-text outline-none placeholder:text-text-muted focus:outline-1 focus:outline-action"
                        />
                      </div>
                      {flaggedRow && (
                        <p className="type-caption mt-1 text-warning">{t.create.notRecognized}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ),
        )}
        {!anything && <p className="type-body text-text-muted">{t.create.nothingFound}</p>}
      </div>
    </div>
  );
}

function Stat({
  value,
  label,
  warning = false,
}: {
  value: number;
  label: string;
  warning?: boolean;
}) {
  return (
    <div
      className={`rounded-lg px-3 py-2.5 ${warning ? 'bg-warning-bg text-warning' : 'bg-action-soft text-action'}`}
    >
      <p className="type-title-2">{value}</p>
      <p className="type-caption-strong mt-0.5">{label}</p>
    </div>
  );
}

function BankStep({ state, update, errors }: StepProps) {
  const personal = looksPersonal(state.holder);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <TextField
          label={t.create.holder}
          placeholder={t.create.holderPlaceholder}
          value={state.holder}
          error={errors['bankAccount.holder']}
          onChange={(e) => update({ holder: e.target.value })}
        />
        {personal && (
          <p
            className="type-caption flex gap-2 rounded-md bg-warning-bg px-4 py-3 text-warning"
            role="status"
          >
            <AlertTriangle size={18} strokeWidth={1.8} className="shrink-0" aria-hidden="true" />
            {t.create.personalWarning}
          </p>
        )}
      </div>
      <TextField
        label={t.create.iban}
        placeholder={t.create.ibanPlaceholder}
        autoCapitalize="characters"
        spellCheck={false}
        value={state.iban}
        error={errors['bankAccount.iban']}
        onChange={(e) => update({ iban: e.target.value })}
        onBlur={() => update({ iban: formatIban(state.iban) })}
      />
      <TextField
        label={t.create.bank}
        placeholder={t.create.bankPlaceholder}
        value={state.bankName}
        error={errors['bankAccount.bankName']}
        onChange={(e) => update({ bankName: e.target.value })}
      />
      <p className="type-caption text-text-muted">{t.create.bankHint}</p>
    </div>
  );
}

function ReviewStep({ state, onEdit }: { state: WizardState; onEdit: (step: Step) => void }) {
  const units = totalUnits(state.entrances);
  const owners = ownerCount(state.entrances);
  const review = state.book ? reviewCount(state) : units - unitsWithOwner(state);
  const address = [state.address.trim(), state.city.trim(), state.postalCode.trim()]
    .filter(Boolean)
    .join(', ');
  return (
    <div className="flex flex-col gap-3">
      <ReviewCard
        label={t.create.reviewBuilding}
        onEdit={() => onEdit('data')}
        title={state.name.trim()}
      >
        {address}
      </ReviewCard>
      <ReviewCard
        label={t.create.reviewEntrances}
        onEdit={() => onEdit('entrances')}
        title={t.create.total(state.entrances.length, units).replace(/^[^:]+: /, '')}
      >
        {state.mode === 'TOGETHER' ? t.create.together : t.create.separate}
      </ReviewCard>
      <ReviewCard
        label={t.create.reviewBook}
        onEdit={() => onEdit('bookReview')}
        title={t.create.ownersSummary(units, owners)}
      >
        {review > 0 && <span className="text-warning">{t.create.missingSummary(review)}</span>}
      </ReviewCard>
      <ReviewCard
        label={t.create.reviewBank}
        onEdit={() => onEdit('bank')}
        title={formatIban(state.iban)}
      >
        {`${state.holder.trim()} · ${state.bankName.trim()}`}
      </ReviewCard>
    </div>
  );
}

function ReviewCard({
  label,
  title,
  children,
  onEdit,
}: {
  label: string;
  title: string;
  children?: ReactNode;
  onEdit: () => void;
}) {
  return (
    <section className="rounded-xl bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="type-caption text-text-muted">{label}</p>
        <button type="button" onClick={onEdit} className="type-link text-action">
          {t.create.change}
        </button>
      </div>
      <p className="type-title-3 mt-1 text-text">{title}</p>
      {children && <p className="type-caption mt-1 text-text-muted">{children}</p>}
    </section>
  );
}
