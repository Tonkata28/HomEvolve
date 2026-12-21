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
import { lang, locale, t } from '../../strings';
import { switchLang, type Lang } from '../../strings/lang';
import { useAuth } from '../auth/auth-context';
import { setSignOutNotice } from '../../lib/return-to';
import { PhotoPicker } from '../../components/PhotoPicker';
import { imageSrc, setProfilePhoto } from '../../lib/photos';
import { usePushDevice } from '../notifications/push-ui';
import { currentTheme, setTheme } from '../../lib/theme';
import './profile.css';

type Building = { id: string; name: string; roles: { kind: string; unit: string | null }[] };
type Profile = {
  fullName: string;
  email: string;
  phone: string | null;
  photoUrl: string | null;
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
      return Object.values(error.fields)[0] ?? t.profile.errors.invalid!;
    return t.profile.errors[error.code] ?? t.profile.errors.fallback!;
  }
  return t.profile.errors.unknown!;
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
function Layout({
  title,
  children,
  onBack,
}: {
  title: string;
  children: ReactNode;
  /** Instead of one step back, e.g. past a form that is already saved. */
  onBack?: () => void;
}) {
  const back = useProfileBack('/profile');
  return (
    <AppLayout
      title={title}
      leading={
        <RoundButton label={t.common.back} onClick={onBack ?? back}>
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
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const back = useProfileBack('/home');
  const [language, setLanguage] = useState(false);
  const [changingLang, setChangingLang] = useState(false);
  const [dark, setDark] = useState(() => currentTheme() === 'dark');

  /** Saves the language on the server too (for emails), then rebuilds the app in it. */
  async function chooseLanguage(code: Lang) {
    if (code === lang) return setLanguage(false);
    setChangingLang(true);
    try {
      await api('PUT', '/profile/language', { language: code });
    } catch {
      /* the app still switches; emails follow the next time it is saved */
    }
    switchLang(code);
  }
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
      <Layout title={t.profile.title}>
        <ErrorMessage text={q.error ? message(q.error) : ''} />
        {q.isPending ? (
          <p role="status">{t.common.loading}</p>
        ) : (
          <Button onClick={() => q.refetch()}>{t.profile.retry}</Button>
        )}
      </Layout>
    );
  const roles = [
    ...new Set(p.buildings.flatMap((b) => b.roles.map((r) => t.profile.roles[r.kind] ?? r.kind))),
  ].join(' · ');
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="profile-main">
        <RoundButton label={t.common.back} onClick={back}>
          <ArrowLeft size={22} />
        </RoundButton>
        <div className="profile-identity">
          {imageSrc(p.photoUrl) ? (
            <img src={imageSrc(p.photoUrl)!} alt="" className="profile-avatar object-cover" />
          ) : (
            <span className="profile-avatar">
              {p.fullName
                .split(/\s+/)
                .slice(0, 2)
                .map((s) => s[0])
                .join('')}
            </span>
          )}
          <div>
            <h1 className="profile-name">{p.fullName}</h1>
            <p>{roles || t.profile.personalFallback}</p>
            <PhotoPicker
              hasPhoto={Boolean(p.photoUrl)}
              onSave={async (imageId) => {
                await setProfilePhoto(imageId);
                await queryClient.invalidateQueries({ queryKey: profileKey });
              }}
            />
          </div>
        </div>
        <Group title={t.profile.personal}>
          <Row label={t.profile.name} value={p.fullName} to="/profile/name" />
          <Row label={t.profile.email} value={p.email} to="/profile/email" />
          <Row
            label={t.profile.password}
            value={
              p.passwordChangedAt
                ? t.profile.passwordChangedOn(
                    new Date(p.passwordChangedAt).toLocaleDateString(locale),
                  )
                : t.profile.changePassword
            }
            to="/profile/password"
          />
          <Row label={t.profile.phone} value={p.phone ?? t.profile.addPhone} to="/profile/phone" />
        </Group>
        <Group title={t.profile.preferences}>
          <Row
            label={t.profile.language}
            value={lang === 'en' ? t.profile.english : t.profile.bulgarian}
            onClick={() => setLanguage(true)}
          />
          <Switch
            label={t.profile.darkTheme}
            checked={dark}
            onClick={() => {
              setTheme(dark ? 'light' : 'dark');
              setDark(!dark);
            }}
          />
          <Row
            label={t.profile.notifications}
            value={t.profile.byBuilding}
            to="/profile/notifications"
          />
          <Row label={t.chat.sharingRow} to="/profile/sharing" />
          <Row label={t.profile.privacy} to="/privacy" />
        </Group>
        <Group title={t.profile.other}>
          <Row label={t.profile.terms} to="/terms" />
          <Row label={t.profile.deleteAccount.row} to="/profile/delete" />
          <div className="profile-row">
            {t.profile.version}
            <span className="profile-row-value">{__APP_VERSION__}</span>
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
          {t.profile.signOut}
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
              <h2 id="language-title">{t.profile.languageTitle}</h2>
              <div role="radiogroup" aria-labelledby="language-title" className="profile-languages">
                {(
                  [
                    ['bg', t.profile.bulgarian],
                    ['en', t.profile.english],
                  ] as [Lang, string][]
                ).map(([code, name]) => (
                  <button
                    key={code}
                    type="button"
                    role="radio"
                    aria-checked={lang === code}
                    lang={code}
                    className="profile-language"
                    disabled={changingLang}
                    onClick={() => void chooseLanguage(code)}
                  >
                    <span>{name}</span>
                    {lang === code && <Check aria-label={t.profile.languageSelected} />}
                  </button>
                ))}
              </div>
              <p>{t.profile.languageHint}</p>
              <Button autoFocus onClick={() => setLanguage(false)}>
                {t.profile.understood}
              </Button>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export function EditProfileScreen() {
  const { field } = useParams();
  const kind = field === 'email' ? 'email' : 'name';
  const text = t.profile.edit[kind];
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
    <Layout title={text.title}>
      <form onSubmit={submit} className="profile-form">
        <TextField
          label={text.label}
          type={kind === 'email' ? 'email' : 'text'}
          autoComplete={kind === 'email' ? 'email' : 'name'}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={text.placeholder}
          required
          maxLength={kind === 'name' ? 120 : 254}
        />
        <TextField
          label={t.profile.currentPassword}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <p className="profile-hint">{text.hint}</p>
        <ErrorMessage text={error} />
        <Button
          type="submit"
          className="profile-submit"
          loading={busy}
          disabled={!value.trim() || !password}
        >
          {t.profile.sendCode}
        </Button>
      </form>
    </Layout>
  );
}

/** The phone is only a contact for neighbours, so the password is enough: no SMS code. */
export function PhoneScreen() {
  const q = useProfile();
  const qc = useQueryClient();
  const back = useProfileBack('/profile');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    setPhone(q.data?.phone ?? '');
  }, [q.data?.phone]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api('PUT', '/profile/phone', { phone, password });
      await qc.invalidateQueries({ queryKey: profileKey });
      back();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Layout title={t.profile.phoneScreen.title}>
      <form onSubmit={submit} className="profile-form">
        <TextField
          label={t.profile.phoneScreen.label}
          type="tel"
          autoComplete="tel"
          inputMode="tel"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder={t.profile.phoneScreen.placeholder}
          maxLength={32}
        />
        <TextField
          label={t.profile.currentPassword}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <p className="profile-hint">{t.profile.phoneScreen.hint}</p>
        <ErrorMessage text={error} />
        <Button type="submit" className="profile-submit" loading={busy} disabled={!password}>
          {t.profile.save}
        </Button>
      </form>
    </Layout>
  );
}

/** Deleting the account (Google Play); what stays and why is in apps/api/app/auth/erasure.py. */
export function DeleteAccountScreen() {
  const q = useProfile();
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const nav = useNavigate();
  const manages = Boolean(q.data?.buildings.some((b) => b.roles.some((r) => r.kind === 'MANAGER')));
  const d = t.profile.deleteAccount;
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await api('DELETE', '/auth/me', { password });
      setSignOutNotice(d.done);
      await dropSession();
      nav('/login', { replace: true, state: { notice: d.done } });
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }
  return (
    <Layout title={d.title}>
      <form onSubmit={submit} className="profile-form">
        <p className="type-body-strong text-text">{d.intro}</p>
        <section>
          <h2 className="type-caption-strong text-text-muted">{d.goneTitle}</h2>
          <ul className="type-body mt-1.5 list-disc pl-5 text-text">
            {d.gone.map((line) => (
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
        {manages && (
          <p role="note" className="type-body rounded-lg bg-warning-bg px-4 py-3 text-warning">
            {d.managerWarning}
          </p>
        )}
        <TextField
          label={d.password}
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <ErrorMessage text={error} />
        <button
          type="submit"
          disabled={!password || busy}
          className="type-body-strong h-12 w-full rounded-pill bg-danger text-action-text disabled:opacity-60"
        >
          {d.submit}
        </button>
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
      setError(t.profile.passwordScreen.mismatch);
      return;
    }
    setBusy(true);
    try {
      await api('POST', '/profile/password', { currentPassword, newPassword, repeatPassword });
      setSignOutNotice(t.profile.signInAgain);
      await dropSession();
      nav('/login', { state: { notice: t.profile.signInAgain } });
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Layout title={t.profile.passwordScreen.title}>
      <form onSubmit={submit} className="profile-form">
        <TextField
          label={t.profile.currentPassword}
          type="password"
          autoComplete="current-password"
          value={currentPassword}
          onChange={(e) => setCurrent(e.target.value)}
          required
        />
        <TextField
          label={t.profile.passwordScreen.newPassword}
          type="password"
          autoComplete="new-password"
          minLength={8}
          maxLength={128}
          value={newPassword}
          onChange={(e) => setNew(e.target.value)}
          required
        />
        <TextField
          label={t.profile.passwordScreen.repeat}
          type="password"
          autoComplete="new-password"
          value={repeatPassword}
          onChange={(e) => setRepeat(e.target.value)}
          required
        />
        <p className="profile-hint">{t.profile.passwordScreen.hint}</p>
        <ErrorMessage text={error} />
        <Button
          type="submit"
          className="profile-submit"
          loading={busy}
          disabled={!currentPassword || newPassword.length < 8 || !repeatPassword}
        >
          {t.profile.save}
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
      <Layout title={t.profile.verify.title}>
        <p>{t.profile.verify.noPending}</p>
        <Link to="/profile" replace>
          {t.profile.verify.toProfile}
        </Link>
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
        setSignOutNotice(t.profile.signInAgain);
        await dropSession();
        nav('/login', { state: { notice: t.profile.signInAgain } });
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
  // After saving, the form behind this screen is done: back skips it and returns to the profile.
  const toProfile = () =>
    location.state?.profileFlow ? nav(-2) : nav('/profile', { replace: true });
  if (success)
    return (
      <Layout title={t.profile.verify.savedTitle} onBack={toProfile}>
        <div className="profile-success" role="status">
          <Check size={40} />
          <p>{t.profile.verify.nameSaved}</p>
          <Button onClick={toProfile}>{t.profile.verify.toProfile}</Button>
        </div>
      </Layout>
    );
  return (
    <Layout title={t.profile.verify.title}>
      <form className="profile-form" onSubmit={confirm}>
        <p className="profile-hint">
          {challenge.testDelivery ? t.profile.verify.testSentTo : t.profile.verify.sentTo}{' '}
          {challenge.target}.
        </p>
        {challenge.testDelivery && <p className="profile-test">{t.profile.verify.testNote}</p>}
        <div className="profile-code">
          <input
            aria-label={t.profile.verify.codeLabel}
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
          {remaining ? t.profile.verify.resendIn(remaining) : t.profile.verify.resend}
        </button>
        {expired && (
          <p role="alert">
            {t.profile.verify.expired}{' '}
            <Link
              to={`/profile/${challenge.kind}`}
              replace
              onClick={(e) => {
                // The form is the step before this screen: go back to it, not forward to a copy.
                if (location.state?.profileFlow) {
                  e.preventDefault();
                  nav(-1);
                }
              }}
            >
              {t.profile.verify.restart}
            </Link>
          </p>
        )}
        <ErrorMessage text={error} />
        <Button
          className="profile-submit"
          type="submit"
          loading={busy}
          disabled={code.length !== 6 || expired}
        >
          {t.profile.verify.confirm}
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
  ['chat', t.profile.prefs.chat],
  ['polls', t.profile.prefs.polls],
  ['meetings', t.profile.prefs.meetings],
  ['issues', t.profile.prefs.issues],
  ['finance', t.profile.prefs.finance],
  ['important', t.profile.prefs.important],
];
export function NotificationSettingsScreen() {
  const queryClient = useQueryClient();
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
      const savedPrefs = await api<Prefs>('PUT', `/profile/notifications/${building}`, prefs);
      queryClient.setQueryData(['notification-preferences', auth.user?.id, building], savedPrefs);
      setDirty(false);
      setSaved(true);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Layout title={t.profile.prefs.title}>
      <PushSettings />
      <h2 className="profile-section-title">{t.profile.prefs.inAppTitle}</h2>
      {p.isPending ? (
        <p role="status">{t.common.loading}</p>
      ) : p.error ? (
        <>
          <ErrorMessage text={message(p.error)} />
          <Button onClick={() => p.refetch()}>{t.profile.retry}</Button>
        </>
      ) : !p.data?.buildings.length ? (
        <p>{t.profile.prefs.noBuildings}</p>
      ) : (
        <>
          <label className="profile-hint" htmlFor="notification-building">
            {t.profile.prefs.building}
          </label>
          <select
            id="notification-building"
            className="profile-select"
            value={building}
            disabled={busy}
            onChange={(e) => {
              if (!dirty || window.confirm(t.profile.prefs.discardConfirm))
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
            <p role="status">{t.common.loading}</p>
          ) : q.error ? (
            <>
              <ErrorMessage text={message(q.error)} />
              <Button onClick={() => q.refetch()}>{t.profile.retry}</Button>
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
                      hint={key === 'important' ? t.profile.prefs.alwaysOn : undefined}
                      onClick={() => toggle(key)}
                    />
                  ))}
                </div>
                <div className="profile-card profile-mute">
                  <Switch
                    label={t.profile.prefs.muteChat}
                    hint={t.profile.prefs.muteChatHint}
                    checked={prefs.muteChat}
                    disabled={busy}
                    onClick={() => toggle('muteChat')}
                  />
                </div>
                <p className="profile-hint">{t.profile.prefs.perBuilding}</p>
                <ErrorMessage text={error} />
                {saved && (
                  <p role="status" className="profile-saved">
                    {t.profile.prefs.saved}
                  </p>
                )}
                <Button className="mt-6" loading={busy} disabled={!dirty} onClick={save}>
                  {t.profile.save}
                </Button>
              </>
            )
          )}
        </>
      )}
    </Layout>
  );
}
// `email` is kept with the push switches on the server: important notifications by e-mail too.
type PushPrefs = Record<keyof typeof t.profile.prefs.push | 'email', boolean>;
const pushKeys = Object.keys(t.profile.prefs.push) as (keyof typeof t.profile.prefs.push)[];

/**
 * Push: whether THIS device gets them (browser or phone permission), and which kinds come as push
 * for the whole account (all on by default). A switch saves at once.
 */
function PushSettings() {
  const auth = useAuth();
  const device = usePushDevice();
  const queryClient = useQueryClient();
  const key = ['push-preferences', auth.user?.id];
  const q = useQuery({
    queryKey: key,
    refetchOnWindowFocus: false,
    queryFn: () => api<PushPrefs>('GET', '/push/preferences'),
  });
  const [saving, setSaving] = useState<keyof PushPrefs | null>(null);
  const [error, setError] = useState('');
  async function toggle(name: keyof PushPrefs) {
    if (!q.data || saving) return;
    const next = { ...q.data, [name]: q.data[name] === false };
    setSaving(name);
    setError('');
    queryClient.setQueryData(key, next);
    try {
      queryClient.setQueryData(key, await api<PushPrefs>('PUT', '/push/preferences', next));
    } catch (e) {
      queryClient.setQueryData(key, q.data);
      setError(message(e));
    } finally {
      setSaving(null);
    }
  }
  const deviceNote =
    device.state === 'install'
      ? t.profile.prefs.pushInstall
      : device.state === 'unsupported'
        ? t.profile.prefs.pushUnsupported
        : device.state === 'blocked'
          ? t.profile.prefs.pushBlocked
          : null;
  return (
    <section className="profile-group">
      <h2>{t.profile.prefs.pushTitle}</h2>
      <div className="profile-card">
        <Switch
          label={t.profile.prefs.pushDevice}
          hint={deviceNote ?? t.profile.prefs.pushDeviceHint}
          checked={device.state === 'on'}
          disabled={device.busy || device.state === null || !!deviceNote}
          onClick={() => void device.toggle()}
        />
      </div>
      <p className="profile-hint profile-push-kinds">{t.profile.prefs.pushKinds}</p>
      {q.error ? (
        <>
          <ErrorMessage text={message(q.error)} />
          <Button onClick={() => q.refetch()}>{t.profile.retry}</Button>
        </>
      ) : !q.data ? (
        <p role="status">{t.common.loading}</p>
      ) : (
        <div className="profile-card">
          {pushKeys.map((name) => (
            <Switch
              key={name}
              label={t.profile.prefs.push[name]}
              checked={q.data[name]}
              disabled={saving !== null}
              onClick={() => void toggle(name)}
            />
          ))}
        </div>
      )}
      <p className="profile-hint mt-2">{t.profile.prefs.pushKindsHint}</p>
      {q.data && (
        <>
          <h2 className="profile-email-title">{t.profile.prefs.emailTitle}</h2>
          <div className="profile-card profile-email-card">
            <Switch
              label={t.profile.prefs.email}
              hint={t.profile.prefs.emailHint}
              checked={q.data.email !== false}
              disabled={saving !== null}
              onClick={() => void toggle('email')}
            />
          </div>
        </>
      )}
      <ErrorMessage text={error} />
    </section>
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
