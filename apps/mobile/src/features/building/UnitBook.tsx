import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Maximize2, PieChart, Pencil } from 'lucide-react';
import { FormEvent, useId, useState } from 'react';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BottomSheet } from '../community/ui';
import { areaText, editUnitBook, UnitDetail, UnitPurpose } from './building-api';

/**
 * The data a unit has in the book of the condominium (ЗУЕС чл. 7, ал. 2, т. 1-2): purpose, built-up
 * area and ideal parts. Shown as the two chips of Figma 693:1286; the manager fills them in.
 */

const PURPOSES: UnitPurpose[] = [
  'APARTMENT',
  'STUDIO',
  'OFFICE',
  'SHOP',
  'GARAGE',
  'STORAGE',
  'OTHER',
];

export function BookChips({
  areaM2,
  idealParts,
}: {
  areaM2: number | null;
  idealParts: number | null;
}) {
  if (areaM2 == null && idealParts == null) return null;
  return (
    <div className="flex flex-wrap gap-2">
      {areaM2 != null && (
        <span className="type-caption flex items-center gap-1.5 rounded-pill bg-action-soft px-3 py-1.5 text-text">
          <Maximize2 size={14} className="text-action" aria-hidden="true" />
          {areaText(areaM2)}
        </span>
      )}
      {idealParts != null && (
        <span className="type-caption flex items-center gap-1.5 rounded-pill bg-action-soft px-3 py-1.5 text-text">
          <PieChart size={14} className="text-action" aria-hidden="true" />
          {t.building.idealParts(
            idealParts.toLocaleString(locale, {
              minimumFractionDigits: 2,
              maximumFractionDigits: 3,
            }) + '%',
          )}
        </span>
      )}
    </div>
  );
}

/** On the unit's screen: the chips, the purpose, and for the manager the button to change them. */
export function UnitBookSection({ unit }: { unit: UnitDetail }) {
  const [editing, setEditing] = useState(false);
  const empty = unit.areaM2 == null && unit.idealParts == null && unit.purpose == null;
  if (empty && !unit.canManage) return null;
  return (
    <div className="mt-4 border-t border-border pt-3">
      {unit.purpose && (
        <p className="type-caption mb-2 text-text-muted">
          {t.building.bookPurpose}: {t.building.purpose[unit.purpose]}
        </p>
      )}
      <BookChips areaM2={unit.areaM2} idealParts={unit.idealParts} />
      {unit.canManage && (
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="type-caption-strong mt-2 inline-flex items-center gap-1.5 text-action"
        >
          <Pencil size={14} aria-hidden="true" />
          {empty ? t.building.bookAdd : t.building.bookEdit}
        </button>
      )}
      {editing && <UnitBookSheet unit={unit} onClose={() => setEditing(false)} />}
    </div>
  );
}

/** "68,5" or "68.5" → 68.5; empty → null; anything else → undefined (invalid). */
function parseNumber(text: string): number | null | undefined {
  const clean = text.trim().replace(/\s/g, '').replace(',', '.');
  if (!clean) return null;
  return /^\d+(\.\d+)?$/.test(clean) ? Number(clean) : undefined;
}

function UnitBookSheet({ unit, onClose }: { unit: UnitDetail; onClose: () => void }) {
  const queryClient = useQueryClient();
  const purposeId = useId();
  const [purpose, setPurpose] = useState<UnitPurpose | ''>(unit.purpose ?? '');
  const [area, setArea] = useState(
    unit.areaM2 != null ? String(unit.areaM2).replace('.', ',') : '',
  );
  const [ideal, setIdeal] = useState(
    unit.idealParts != null ? String(unit.idealParts).replace('.', ',') : '',
  );
  const [reason, setReason] = useState('');
  const areaValue = parseNumber(area);
  const idealValue = parseNumber(ideal);
  const save = useMutation({
    mutationFn: () =>
      editUnitBook(unit.id, {
        purpose: purpose || null,
        areaM2: areaValue ?? null,
        idealParts: idealValue ?? null,
        reason: reason.trim() || null,
      }),
    onSuccess: (result) => {
      queryClient.setQueryData(['unit', unit.id], result);
      void queryClient.invalidateQueries({ queryKey: ['building'] });
      onClose();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (areaValue !== undefined && idealValue !== undefined) save.mutate();
  };
  return (
    <BottomSheet label={t.building.bookTitle} onClose={onClose}>
      <form
        onSubmit={submit}
        className="-mx-1 flex max-h-[78dvh] flex-col gap-4 overflow-y-auto px-1"
      >
        <div>
          <h2 className="type-title-3 text-text">{t.building.bookTitle}</h2>
          <p className="type-caption mt-1 text-text-muted">{t.building.bookHint}</p>
        </div>
        <div className="flex flex-col gap-2">
          <label htmlFor={purposeId} className="type-label text-text">
            {t.building.bookPurpose}
          </label>
          <select
            id={purposeId}
            value={purpose}
            onChange={(e) => setPurpose(e.target.value as UnitPurpose | '')}
            className="type-body h-(--control-height) w-full rounded-md bg-surface px-4 text-text outline-1 -outline-offset-1 outline-border-strong focus:outline-2 focus:outline-action"
          >
            <option value="">{t.building.bookNoPurpose}</option>
            {PURPOSES.map((value) => (
              <option key={value} value={value}>
                {t.building.purpose[value]}
              </option>
            ))}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label={t.building.bookArea}
            inputMode="decimal"
            value={area}
            onCard
            onChange={(e) => setArea(e.target.value)}
            error={areaValue === undefined ? t.building.bookInvalid : undefined}
            errorPlacement="below"
          />
          <TextField
            label={t.building.bookIdealParts}
            inputMode="decimal"
            value={ideal}
            onCard
            onChange={(e) => setIdeal(e.target.value)}
            error={idealValue === undefined ? t.building.bookInvalid : undefined}
            errorPlacement="below"
          />
        </div>
        <TextField
          label={t.building.reason}
          placeholder={t.building.reasonPlaceholder}
          value={reason}
          maxLength={300}
          onCard
          onChange={(e) => setReason(e.target.value)}
        />
        {save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>}
        <Button type="submit" size="regular" loading={save.isPending}>
          {t.building.save}
        </Button>
      </form>
    </BottomSheet>
  );
}
