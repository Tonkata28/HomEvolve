import { useEffect, useState, FormEvent, ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, ChevronRight, Check, Globe } from 'lucide-react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { api, ApiRequestError, dropSession, refreshSession, signOut } from '../../lib/api-client';
import { PhotoBand } from '../../components/PhotoBand';
import { AppLayout } from '../../components/AppLayout';
import { RoundButton } from '../../components/RoundButton';
import { Button } from '../../components/Button';
import { TextField } from '../../components/TextField';
import { useAuth } from '../auth/auth-context';
import './profile.css';

type Building = { id: string; name: string; roles: { kind: string; unit: string | null }[] };
type Profile = {
  fullName: string;
  email: string;
  phone: string | null;
  phoneVerified: boolean;
  passwordChangedAt: string | null;
  buildings: Building[];
};
type Challenge = {
  id: string;
  kind: string;
  target: string;
  expiresAt: string;
  resendAt: string;
  testDelivery: boolean;
};
const profileKey = ['profile'];
function useProfile() {
  const auth = useAuth();
  return useQuery({
    queryKey: [...profileKey, auth.user?.id],
    queryFn: () => api<Profile>('GET', '/profile'),
  });
}
function message(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (Object.keys(error.fields).length)
      return Object.values(error.fields)[0] ?? 'Невалидни данни.';
    const messages: Record<string, string> = {
      INVALID_CREDENTIALS: 'Текущата парола е неправилна.',
      EMAIL_TAKEN: 'Този имейл вече се използва.',
      TOKEN_INVALID:
        'Кодът е грешен, изтекъл или вече използван. След 5 неуспешни опита започни промяната отначало.',
      RATE_LIMITED: 'Изчакай малко преди следващия опит.',
      NETWORK: 'Няма връзка със сървъра. Опитай отново.',
      UNAUTHENTICATED: 'Влез отново в профила си.',
      EMAIL_NOT_VERIFIED: 'Първо потвърди текущия си имейл.',
      INTERNAL:
        'Не успяхме да завършим действието. При изпращане на код провери настройките на доставчика и опитай отново.',
    };
    return messages[error.code] ?? 'Не успяхме да запазим промяната.';
  }
  return 'Възникна грешка. Опитай отново.';
}
function ErrorMessage({ text }: { text: string }) {
  return text ? (
    <p role="alert" className="profile-error">
      {text}
    </p>
  ) : null;
}
/** Back consumes history; it never pushes another copy of the parent screen. */
function useProfileBack(fallback: string) {
  const navigate = useNavigate();
  const location = useLocation();
  return () => {
    if (location.key === 'default') navigate(fallback, { replace: true });
    else navigate(-1);
  };
}
function Layout({ title, children }: { title: string; children: ReactNode }) {
  const back = useProfileBack('/profile');
  return (
    <AppLayout
      title={title}
      leading={
        <RoundButton label="Назад" onClick={back}>
          <ArrowLeft size={22} />
        </RoundButton>
      }
    >
      {children}
    </AppLayout>
  );
}
function Row({
  label,
  value,
  to,
  onClick,
}: {
  label: string;
  value?: string;
  to?: string;
  onClick?: () => void;
}) {
  const contents = (
    <>
      <span>{label}</span>
      <span className="profile-row-value">{value}</span>
      <ChevronRight size={16} aria-hidden="true" />
    </>
  );
  return to ? (
    <Link className="profile-row" to={to}>
      {contents}
    </Link>
  ) : (
    <button type="button" className="profile-row" onClick={onClick}>
      {contents}
    </button>
  );
}
function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="profile-group">
      <h2>{title}</h2>
      <div className="profile-card">{children}</div>
    </section>
  );
}

export function ProfileScreen() {
  const q = useProfile();
  const navigate = useNavigate();
  const back = useProfileBack('/home');
  const [language, setLanguage] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!language) return;
    const listener = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setLanguage(false);
    };
    document.addEventListener('keydown', listener);
    return () => document.removeEventListener('keydown', listener);
  }, [language]);
  const p = q.data;
  if (!p)
    return (
      <Layout title="Моят профил">
        <ErrorMessage text={q.error ? message(q.error) : ''} />
        {q.isPending ? (
          <p role="status">Зареждане…</p>
        ) : (
          <Button onClick={() => q.refetch()}>Опитай отново</Button>
        )}
      </Layout>
    );
  const labels: Record<string, string> = {
    OWNER: 'Собственик',
    MANAGER: 'Домоуправител',
    TENANT: 'Наемател',
    RESIDENT: 'Обитател',
  };
  const roles = [
    ...new Set(p.buildings.flatMap((b) => b.roles.map((r) => labels[r.kind] ?? r.kind))),
  ].join(' · ');
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="profile-main">
        <RoundButton label="Назад" onClick={back}>
          <ArrowLeft size={22} />
        </RoundButton>
        <div className="profile-identity">
          <span className="profile-avatar">
            {p.fullName
              .split(/\s+/)
              .slice(0, 2)
              .map((s) => s[0])
              .join('')}
          </span>
          <div>
            <h1 className="profile-name">{p.fullName}</h1>
            <p>{roles || 'Личен профил'}</p>
          </div>
        </div>
        <Group title="Лични данни">
          <Row label="Име" value={p.fullName} to="/profile/name" />
          <Row label="Имейл" value={p.email} to="/profile/email" />
          <Row
            label="Парола"
            value={
              p.passwordChangedAt
                ? `Сменена на ${new Date(p.passwordChangedAt + 'Z').toLocaleDateString('bg-BG')}`
                : 'Промени паролата'
            }
            to="/profile/password"
          />
          <Row
            label="Телефон"
            value={p.phone ? `${p.phone}${p.phoneVerified ? ' ✓' : ''}` : 'Добави номер'}
            to="/profile/phone"
          />
        </Group>
        <Group title="Предпочитания">
          <Row label="Език" value="Български" onClick={() => setLanguage(true)} />
          <Row label="Известия" value="По сгради" to="/profile/notifications" />
          <Row label="Поверителност и сигурност" to="/privacy" />
        </Group>
        <Group title="Друго">
          <Row label="Условия за ползване" to="/terms" />
          <div className="profile-row">
            Версия<span className="profile-row-value">{__APP_VERSION__}</span>
          </div>
        </Group>
        <ErrorMessage text={error} />
        <Button
          variant="secondary"
          className="profile-logout"
          loading={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await signOut();
              navigate('/login');
            } catch (e) {
              setError(message(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          Изход от профила
        </Button>
        {language && (
          <div className="profile-backdrop" onClick={() => setLanguage(false)}>
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="language-title"
              className="profile-dialog"
              onClick={(e) => e.stopPropagation()}
            >
              <Globe aria-hidden="true" />
              <h2 id="language-title">Език на приложението</h2>
              <p className="profile-language">
                <span>Български</span>
                <Check aria-label="Избран" />
              </p>
              <p>Засега приложението е достъпно само на български.</p>
              <Button autoFocus onClick={() => setLanguage(false)}>
                Разбрах
              </Button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export function EditProfileScreen() {
  const { field = 'name' } = useParams();
  const kind = ['name', 'phone', 'email'].includes(field) ? field : 'name';
  const titles: Record<string, string> = {
    name: 'Промяна на име',
    phone: 'Смяна на телефон',
    email: 'Смяна на имейл',
  };
  const q = useProfile();
  const navigate = useNavigate();
  const [value, setValue] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    setValue(kind === 'name' ? (q.data?.fullName ?? '') : '');
    setPassword('');
    setError('');
  }, [kind, q.data?.fullName]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const challenge = await api<Challenge>('POST', '/profile/changes', { kind, value, password });
      setPassword('');
      sessionStorage.setItem('profile-change', JSON.stringify(challenge));
      navigate('/profile/verify', { state: { profileFlow: true } });
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Layout title={titles[kind] ?? 'Промяна на профила'}>
      <form onSubmit={submit} className="profile-form">
        <TextField
          label={
            kind === 'name'
              ? 'Име и фамилия'
              : kind === 'phone'
                ? 'Нов телефонен номер'
                : 'Нов имейл'
          }
          type={kind === 'email' ? 'email' : kind === 'phone' ? 'tel' : 'text'}
          autoComplete={kind === 'email' ? 'email' : kind === 'phone' ? 'tel' : 'name'}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={
            kind === 'phone'
              ? '+359888123456'
              : kind === 'email'
                ? 'name@example.com'
                : 'Име и фамилия'
          }
          required
          maxLength={kind === 'name' ? 120 : 254}
        />
        <TextField
          label="Текуща парола"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <p className="profile-hint">
          {kind === 'phone'
            ? 'Ще потвърдиш новия номер с код по SMS. Дотогава остава старият.'
            : kind === 'email'
              ? 'Ще изпратим код на новия имейл. Дотогава остава старият.'
              : 'Ще изпратим код на текущия ти потвърден имейл, преди да запазим новото име.'}
        </p>
        {kind === 'phone' && import.meta.env.DEV && (
          <p className="profile-test">
            Локална демонстрация: SMS не се изпраща до телефон. Тестовият код се записва само в
            терминала на бекенда.
          </p>
        )}
        <ErrorMessage text={error} />
        <Button
          type="submit"
          className="profile-submit"
          loading={busy}
          disabled={!value.trim() || !password}
        >
          Изпрати код
        </Button>
      </form>
    </Layout>
  );
}

export function PasswordScreen() {
  const [currentPassword, setCurrent] = useState('');
  const [newPassword, setNew] = useState('');
  const [repeatPassword, setRepeat] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const nav = useNavigate();
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (newPassword !== repeatPassword) {
      setError('Паролите не съвпадат.');
      return;
    }
    setBusy(true);
    try {
      await api('POST', '/profile/password', { currentPassword, newPassword, repeatPassword });
      await dropSession();
      nav('/login', { state: { notice: 'Промяната е запазена. Влез отново с новите данни.' } });
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Layout title="Смяна на парола">
      <form onSubmit={submit} className="profile-form">
        <TextField
          label="Текуща парола"
          type="password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(e) => setCurrent(e.target.value)}
          required
        />
        <TextField
          label="Нова парола"
          type="password"
          autoComplete="new-password"
          minLength={8}
          maxLength={128}
          value={newPassword}
          onChange={(e) => setNew(e.target.value)}
          required
        />
        <TextField
          label="Повтори новата парола"
          type="password"
          autoComplete="new-password"
          value={repeatPassword}
          onChange={(e) => setRepeat(e.target.value)}
          required
        />
        <p className="profile-hint">
          Поне 8 символа. След запазване ще прекратим сесиите и ще трябва да влезеш с новата парола.
        </p>
        <ErrorMessage text={error} />
        <Button
          type="submit"
          className="profile-submit"
          loading={busy}
          disabled={!currentPassword || newPassword.length < 8 || !repeatPassword}
        >
          Запази
        </Button>
      </form>
    </Layout>
  );
}

function readChallenge(): Challenge | null {
  try {
    return JSON.parse(sessionStorage.getItem('profile-change') ?? 'null');
  } catch {
    return null;
  }
}
export function VerifyProfileScreen() {
  const [challenge, setChallenge] = useState<Challenge | null>(readChallenge);
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(Date.now());
  const [success, setSuccess] = useState(false);
  const nav = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  if (!challenge)
    return (
      <Layout title="Въведи кода">
        <p>Няма чакаща промяна. Започни от профила.</p>
        <Link to="/profile">Към профила</Link>
      </Layout>
    );
  const expired = now >= Date.parse(challenge.expiresAt);
  const remaining = Math.max(0, Math.ceil((Date.parse(challenge.resendAt) - now) / 1000));
  async function confirm(e: FormEvent) {
    e.preventDefault();
    if (!challenge) return;
    setBusy(true);
    setError('');
    try {
      const result = await api<{ signInRequired: boolean }>(
        'POST',
        `/profile/changes/${challenge.id}/confirm`,
        { code },
      );
      sessionStorage.removeItem('profile-change');
      qc.removeQueries({ queryKey: profileKey });
      if (result.signInRequired) {
        await dropSession();
        nav('/login', { state: { notice: 'Промяната е запазена. Влез отново с новите данни.' } });
      } else {
        await refreshSession();
        setSuccess(true);
      }
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function resend() {
    if (!challenge) return;
    setBusy(true);
    setError('');
    try {
      const next = await api<Challenge>('POST', `/profile/changes/${challenge.id}/resend`);
      setChallenge(next);
      sessionStorage.setItem('profile-change', JSON.stringify(next));
      setCode('');
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  if (success)
    return (
      <Layout title="Промяната е запазена">
        <div className="profile-success" role="status">
          <Check size={40} />
          <p>
            {challenge.kind === 'phone'
              ? 'Телефонният номер е потвърден и запазен.'
              : 'Името ти е обновено.'}
          </p>
          <Button
            onClick={() =>
              location.state?.profileFlow ? nav(-2) : nav('/profile', { replace: true })
            }
          >
            Към профила
          </Button>
        </div>
      </Layout>
    );
  return (
    <Layout title="Въведи кода">
      <form className="profile-form" onSubmit={confirm}>
        <p className="profile-hint">
          {challenge.testDelivery ? 'Тестова доставка до' : 'Изпратихме 6-цифрен код на'}{' '}
          {challenge.target}.
        </p>
        {challenge.testDelivery && (
          <p className="profile-test">
            Локален тест:{' '}
            {challenge.kind === 'phone'
              ? 'SMS не е изпратен. Кодът е в терминала на бекенда.'
              : 'При липса на настроена поща кодът е в терминала на бекенда.'}
          </p>
        )}
        <div className="profile-code">
          <input
            aria-label="Шестцифрен код"
            autoFocus
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
          />
          <div className="profile-code-cells" aria-hidden="true">
            {Array.from({ length: 6 }, (_, i) => (
              <span key={i} className={i === code.length ? 'active' : ''}>
                {code[i] ?? ''}
              </span>
            ))}
          </div>
        </div>
        <button
          type="button"
          className="profile-resend"
          disabled={remaining > 0 || busy || expired}
          onClick={resend}
        >
          {remaining ? `Изпрати отново след ${remaining} сек.` : 'Изпрати отново'}
        </button>
        {expired && (
          <p role="alert">
            Кодът е изтекъл.{' '}
            <Link to={`/profile/${challenge.kind}`}>Започни промяната отначало.</Link>
          </p>
        )}
        <ErrorMessage text={error} />
        <Button
          className="profile-submit"
          type="submit"
          loading={busy}
          disabled={code.length !== 6 || expired}
        >
          Потвърди
        </Button>
      </form>
    </Layout>
  );
}

type Prefs = {
  chat: boolean;
  polls: boolean;
  meetings: boolean;
  issues: boolean;
  finance: boolean;
  important: true;
  muteChat: boolean;
};
const preferenceLabels: [keyof Prefs, string][] = [
  ['chat', 'Чат и споменавания'],
  ['polls', 'Анкети и срокове'],
  ['meetings', 'Събрания и протоколи'],
  ['issues', 'Сигнали'],
  ['finance', 'Финанси и плащания'],
  ['important', 'Важни съобщения от управлението'],
];
export function NotificationSettingsScreen() {
  const p = useProfile();
  const auth = useAuth();
  const [building, setBuilding] = useState('');
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (p.data?.buildings.length && !building) setBuilding(p.data.buildings[0]!.id);
  }, [p.data, building]);
  const q = useQuery({
    queryKey: ['notification-preferences', auth.user?.id, building],
    refetchOnWindowFocus: false,
    queryFn: () => api<Prefs>('GET', `/profile/notifications/${building}`),
    enabled: !!building,
  });
  useEffect(() => {
    setPrefs(q.data ?? null);
    setDirty(false);
    setSaved(false);
    setError('');
  }, [q.data, building]);
  function toggle(key: keyof Prefs) {
    if (!prefs || key === 'important') return;
    setPrefs({ ...prefs, [key]: !prefs[key] });
    setDirty(true);
    setSaved(false);
  }
  async function save() {
    if (!prefs) return;
    setBusy(true);
    setError('');
    try {
      await api('PUT', `/profile/notifications/${building}`, prefs);
      setDirty(false);
      setSaved(true);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Layout title="Настройки на известията">
      {p.isPending ? (
        <p role="status">Зареждане…</p>
      ) : p.error ? (
        <>
          <ErrorMessage text={message(p.error)} />
          <Button onClick={() => p.refetch()}>Опитай отново</Button>
        </>
      ) : !p.data?.buildings.length ? (
        <p>Настройките ще са достъпни след одобрено присъединяване към сграда.</p>
      ) : (
        <>
          <label className="profile-hint" htmlFor="notification-building">
            Сграда
          </label>
          <select
            id="notification-building"
            className="profile-select"
            value={building}
            disabled={busy}
            onChange={(e) => {
              if (!dirty || window.confirm('Имаш незапазени настройки. Да ги отхвърлим ли?'))
                setBuilding(e.target.value);
            }}
          >
            {p.data.buildings.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
          {q.isPending ? (
            <p role="status">Зареждане…</p>
          ) : q.error ? (
            <>
              <ErrorMessage text={message(q.error)} />
              <Button onClick={() => q.refetch()}>Опитай отново</Button>
            </>
          ) : (
            prefs && (
              <>
                <div className="profile-card">
                  {preferenceLabels.map(([key, label]) => (
                    <Switch
                      key={key}
                      label={label}
                      checked={prefs[key]}
                      disabled={key === 'important' || busy}
                      hint={key === 'important' ? 'Винаги включени' : undefined}
                      onClick={() => toggle(key)}
                    />
                  ))}
                </div>
                <div className="profile-card profile-mute">
                  <Switch
                    label="Заглуши общия чат"
                    hint="Споменаванията продължават да идват"
                    checked={prefs.muteChat}
                    disabled={busy}
                    onClick={() => toggle('muteChat')}
                  />
                </div>
                <p className="profile-hint">Настройките са отделни за всяка сграда.</p>
                <ErrorMessage text={error} />
                {saved && (
                  <p role="status" className="profile-saved">
                    Настройките са запазени.
                  </p>
                )}
                <Button className="mt-6" loading={busy} disabled={!dirty} onClick={save}>
                  Запази
                </Button>
              </>
            )
          )}
        </>
      )}
    </Layout>
  );
}
function Switch({
  label,
  checked,
  onClick,
  disabled,
  hint,
}: {
  label: string;
  checked: boolean;
  onClick: () => void;
  disabled?: boolean;
  hint?: string;
}) {
  return (
    <div className="profile-switch-row">
      <div>
        <span>{label}</span>
        {hint && <p>{hint}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-label={label}
        aria-checked={checked}
        disabled={disabled}
        className={`profile-switch ${checked ? 'on' : ''}`}
        onClick={onClick}
      >
        <span />
      </button>
    </div>
  );
}
