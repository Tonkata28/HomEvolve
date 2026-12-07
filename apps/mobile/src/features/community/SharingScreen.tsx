import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { FormMessage } from '../../components/FormMessage';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { BackButton } from '../home/HelpScreen';
import { fetchSharing, saveSharing, Sharing } from './chat-api';

type Key = 'shareEntrance' | 'shareUnit' | 'sharePhone' | 'shareEmail';
const ROWS: [Key, string][] = [
  ['shareEntrance', t.chat.shareEntrance],
  ['shareUnit', t.chat.shareUnit],
  ['sharePhone', t.chat.sharePhone],
  ['shareEmail', t.chat.shareEmail],
];

/** „Видимост за съседите“ (CONTACTS01): everything is private until switched on here. */
export function SharingScreen() {
  const navigate = useNavigate();
  const location = useLocation();
  // Back returns to the profile it came from; pushing /profile again made the profile's own back
  // button return here, round and round.
  const back = () =>
    location.key === 'default' ? navigate('/profile', { replace: true }) : navigate(-1);
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ['sharing'], queryFn: fetchSharing });
  const save = useMutation({
    mutationFn: (next: Sharing) => saveSharing(next),
    onSuccess: (data) => {
      queryClient.setQueryData(['sharing'], data);
      queryClient.invalidateQueries({ queryKey: ['chat'] });
    },
  });
  const data = save.isPending && save.variables ? save.variables : query.data;

  return (
    <AppLayout
      leading={<BackButton onClick={back} />}
      title={t.chat.sharingTitle}
      description={t.chat.sharingHint}
    >
      {query.isError && <FormMessage kind="error">{errorMessage(query.error)}</FormMessage>}
      {data && (
        <ul className="divide-y divide-border rounded-xl bg-surface px-4">
          {ROWS.map(([key, label]) => {
            const blocked = key === 'sharePhone' && !data.phone;
            return (
              <li key={key} className="flex min-h-[60px] items-center justify-between gap-3 py-2">
                <div>
                  <span className="type-body text-text">{label}</span>
                  {blocked && <p className="type-caption text-text-muted">{t.chat.noPhone}</p>}
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-label={label}
                  aria-checked={data[key]}
                  disabled={blocked}
                  onClick={() => save.mutate({ ...data, [key]: !data[key] })}
                  className={`relative h-[26px] w-11 shrink-0 rounded-pill transition-colors disabled:opacity-50 ${
                    data[key] ? 'bg-action' : 'bg-toggle-off'
                  }`}
                >
                  <span
                    className={`absolute top-[3px] size-5 rounded-pill bg-surface transition-[left] ${data[key] ? 'left-[21px]' : 'left-[3px]'}`}
                  />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {save.isError && (
        <div className="mt-4">
          <FormMessage kind="error">{errorMessage(save.error)}</FormMessage>
        </div>
      )}
      {save.isSuccess && (
        <div className="mt-4">
          <FormMessage kind="success">{t.chat.sharingSaved}</FormMessage>
        </div>
      )}
    </AppLayout>
  );
}
