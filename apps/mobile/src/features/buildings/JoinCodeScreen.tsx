import { useMutation } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, Building } from 'lucide-react';
import { FormEvent, useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { RoundButton } from '../../components/RoundButton';
import { TextField } from '../../components/TextField';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { lookupCode } from './buildings-api';

/** Step 1 of joining: type the code from the manager (Figma 714:4002, wrong code 714:4019). */
export function JoinCodeScreen() {
  const navigate = useNavigate();
  // Opened from a shared link (/join?code=…): the code is filled in and looked up at once.
  const [params] = useSearchParams();
  const linked = (params.get('code') ?? '').replace(/\s+/g, '').toUpperCase();
  const [code, setCode] = useState(linked);
  const [missing, setMissing] = useState(false);
  const lookedUp = useRef(false);

  const lookup = useMutation({
    mutationFn: (value: string) => lookupCode(value),
    onSuccess: (result, value) => navigate('/join/request', { state: { code: value, result } }),
  });

  useEffect(() => {
    if (linked && !lookedUp.current) {
      lookedUp.current = true;
      lookup.mutate(linked);
    }
  }, [linked, lookup]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = code.replace(/\s+/g, '').toUpperCase();
    setMissing(value === '');
    if (value) lookup.mutate(value);
  }

  return (
    <AppLayout
      leading={
        <RoundButton label={t.common.back} tone="action" onClick={() => navigate('/home')}>
          <ArrowLeft size={22} strokeWidth={2} />
        </RoundButton>
      }
      title={t.join.title}
      description={t.join.description}
    >
      <form noValidate onSubmit={submit} className="rounded-xl bg-surface p-5">
        <div
          className="flex size-16 items-center justify-center rounded-pill bg-action-soft text-action"
          aria-hidden="true"
        >
          <Building size={28} strokeWidth={1.6} />
        </div>
        <h2 className="type-title-2 mt-4 text-text">{t.join.findTitle}</h2>

        <TextField
          className="mt-5"
          label={t.join.codeLabel}
          placeholder={t.join.codePlaceholder}
          autoCapitalize="characters"
          autoComplete="off"
          spellCheck={false}
          value={code}
          onChange={(event) => setCode(event.target.value)}
          error={missing ? t.join.enterCode : undefined}
          errorPlacement="below"
          onCard
        />

        {lookup.isError && (
          <div className="mt-4">
            <FormMessage kind="error">{errorMessage(lookup.error)}</FormMessage>
          </div>
        )}

        <Button type="submit" size="regular" className="mt-4" loading={lookup.isPending}>
          {t.join.find}
          <ArrowRight size={22} strokeWidth={2} aria-hidden="true" />
        </Button>
        <p className="type-caption mt-4 text-text-muted">{t.join.hint}</p>
      </form>
    </AppLayout>
  );
}
