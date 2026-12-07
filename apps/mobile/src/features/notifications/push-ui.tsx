import { useQueryClient } from '@tanstack/react-query';
import { BellRing, X } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import {
  disablePush,
  enablePush,
  listenForPushTaps,
  pushState,
  resumePush,
  type PushState,
} from '../../lib/push';
import { t } from '../../strings';
import { useAuth } from '../auth/auth-context';
import { markRead, notificationsKey } from './notifications-api';

/** Push on this device: its state, and switching it on or off. */
export function usePushDevice() {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let alive = true;
    void pushState().then((s) => alive && setState(s));
    return () => {
      alive = false;
    };
  }, []);
  const toggle = useCallback(async () => {
    setBusy(true);
    try {
      setState(state === 'on' ? await disablePush() : await enablePush());
    } catch {
      setState(await pushState());
    } finally {
      setBusy(false);
    }
  }, [state]);
  return { state, busy, toggle };
}

/**
 * Lives inside the router for the whole app: once someone is signed in it tells the server again
 * which account this device belongs to, and a tapped push message opens its place in the app.
 */
export function PushBridge() {
  const auth = useAuth();
  const navigate = useNavigate();
  const userId = auth.user?.id;
  useEffect(() => {
    if (userId) void resumePush();
  }, [userId]);
  useEffect(() => listenForPushTaps((path) => navigate(path)), [navigate]);
  return null;
}

/** /notifications/open?id=…&to=… — what a tapped push message opens. */
export function OpenNotificationScreen() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const id = params.get('id');
  const to = params.get('to') ?? '';
  useEffect(() => {
    // Only a place inside the app ("/buildings/…"), never another site ("//evil.example").
    const target = to.startsWith('/') && !to.startsWith('//') ? to : '/notifications';
    let alive = true;
    void (async () => {
      if (id) await markRead(id).catch(() => undefined);
      await queryClient.invalidateQueries({ queryKey: notificationsKey });
      if (alive) navigate(target, { replace: true });
    })();
    return () => {
      alive = false;
    };
  }, [id, to, navigate, queryClient]);
  return (
    <p role="status" className="type-body p-6 text-text-muted">
      {t.notifications.opening}
    </p>
  );
}

const DISMISSED_KEY = 'homevolve.pushInviteDismissed';

/** At the top of „Известия“: an offer to switch push on, until it is on or put off. */
export function PushInvite() {
  const device = usePushDevice();
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(DISMISSED_KEY) === '1');
  if (dismissed || (device.state !== 'off' && device.state !== 'install')) return null;
  const install = device.state === 'install';
  return (
    <div className="mb-5 flex items-start gap-3 rounded-xl bg-action-soft p-4">
      <BellRing
        size={22}
        strokeWidth={1.7}
        className="mt-0.5 shrink-0 text-action"
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">
        <p className="type-body-strong text-text">{t.notifications.pushInviteTitle}</p>
        <p className="type-caption mt-0.5 text-text">
          {install ? t.notifications.pushInviteInstall : t.notifications.pushInviteText}
        </p>
        {!install && (
          <button
            type="button"
            disabled={device.busy}
            onClick={() => void device.toggle()}
            className="type-body-strong mt-2 text-action disabled:opacity-60"
          >
            {t.notifications.pushInviteOn}
          </button>
        )}
      </div>
      <button
        type="button"
        aria-label={t.notifications.pushInviteLater}
        className="shrink-0 text-text-muted"
        onClick={() => {
          localStorage.setItem(DISMISSED_KEY, '1');
          setDismissed(true);
        }}
      >
        <X size={18} />
      </button>
    </div>
  );
}
