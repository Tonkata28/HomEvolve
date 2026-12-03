import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { FormMessage } from '../../components/FormMessage';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { BackButton } from '../home/HelpScreen';
import {
  FeeCategory,
  FeePayer,
  feePayersKey,
  fetchFeePayers,
  financeKey,
  saveFeePayers,
} from './finance-api';

const SIDES: FeePayer[] = ['OWNER', 'TENANT'];

/**
 * „Кой какво плаща“ of a rented unit (apps/api/app/finance/payers.py). The owner chooses, per
 * category, who of the two pays it under their lease; the tenant sees the same list read-only.
 * The condominium still charges the unit as a whole, so this changes only "твоят дял".
 */
export function FeePayersScreen() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { buildingId = '' } = useParams();
  const unitId = useSearchParams()[0].get('unit') ?? '';
  const query = useQuery({ queryKey: feePayersKey(unitId), queryFn: () => fetchFeePayers(unitId) });
  const save = useMutation({
    mutationFn: (change: { category: FeeCategory; payer: FeePayer }) =>
      saveFeePayers(unitId, [change]),
    onSuccess: async (data) => {
      queryClient.setQueryData(feePayersKey(unitId), data);
      await queryClient.invalidateQueries({ queryKey: financeKey(buildingId) });
    },
  });
  const data = query.data;

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/finance`)} />}
      title={t.finance.payersTitle}
      description={t.finance.payersDescription}
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {save.isError && <FormMessage kind="error">{errorMessage(save.error)}</FormMessage>}
      {data && !data.applies && (
        <p className="type-body rounded-xl bg-surface p-4 text-text-muted">
          {t.finance.payersNotApplied}
        </p>
      )}
      {data?.applies && (
        <>
          {!data.canEdit && (
            <p className="type-caption mb-3 px-1 text-text-muted">{t.finance.payersReadOnly}</p>
          )}
          <ul className="divide-y divide-border rounded-xl bg-surface px-4">
            {data.payers.map(({ category, payer }) => (
              <li key={category} className="flex items-center justify-between gap-3 py-3">
                <span className="type-body text-text">{t.finance.categories[category]}</span>
                <div
                  role="radiogroup"
                  aria-label={t.finance.categories[category]}
                  className="flex shrink-0 rounded-pill bg-action-soft p-1"
                >
                  {SIDES.map((side) => (
                    <button
                      key={side}
                      type="button"
                      role="radio"
                      aria-checked={payer === side}
                      disabled={!data.canEdit || save.isPending}
                      onClick={() => payer !== side && save.mutate({ category, payer: side })}
                      className={`type-caption-strong rounded-pill px-3 py-1.5 ${
                        payer === side ? 'bg-action text-action-text' : 'text-action'
                      } disabled:cursor-default`}
                    >
                      {t.finance.payerChoice[side]}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
    </AppLayout>
  );
}
