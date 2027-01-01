import { useQueryClient } from '@tanstack/react-query';
import { WifiOff } from 'lucide-react';
import { useEffect, useRef, useSyncExternalStore } from 'react';
import { BrandLogo } from '../../components/BrandLogo';
import { Button } from '../../components/Button';
import { t } from '../../strings';

/**
 * At start, when someone is signed in on this device but the server cannot be reached. It is not
 * the sign-in screen: the session is still here and the app goes in by itself when it can.
 */
export function OfflineScreen({ retrying, onRetry }: { retrying: boolean; onRetry: () => void }) {
  return (
    <div className="app-column flex flex-col items-center justify-center px-8 text-center">
      <BrandLogo size={72} className="size-18" />
      <span
        className="mt-8 flex size-16 items-center justify-center rounded-pill bg-action-soft text-action"
        aria-hidden="true"
      >
        <WifiOff size={28} strokeWidth={1.8} />
      </span>
      <h1 className="type-title-1 mt-5 text-text">{t.offline.title}</h1>
      <p role="status" className="type-body mt-2 max-w-80 text-text-muted">
        {t.offline.text}
      </p>
      <Button size="regular" className="mt-7 max-w-64" loading={retrying} onClick={onRetry}>
        {t.offline.retry}
      </Button>
    </div>
  );
}

function subscribe(changed: () => void) {
  window.addEventListener('online', changed);
  window.addEventListener('offline', changed);
  return () => {
    window.removeEventListener('online', changed);
    window.removeEventListener('offline', changed);
  };
}

/** A line over the open screen while the device has no network: what is shown may be old. */
export function OfflineBanner() {
  const online = useSyncExternalStore(subscribe, () => navigator.onLine);
  const queryClient = useQueryClient();
  const wasOffline = useRef(false);
  useEffect(() => {
    if (!online) wasOffline.current = true;
    else if (wasOffline.current) {
      wasOffline.current = false;
      void queryClient.invalidateQueries();
    }
  }, [online, queryClient]);
  if (online) return null;
  return (
    <p
      role="status"
      className="type-caption-strong pointer-events-none fixed top-[max(8px,env(safe-area-inset-top))] left-[calc(50%+var(--sidebar-width)/2)] z-50 flex -translate-x-1/2 items-center gap-2 rounded-pill bg-text px-4 py-2 whitespace-nowrap text-surface shadow-speed-dial"
    >
      <WifiOff size={15} strokeWidth={2} aria-hidden="true" />
      {t.offline.banner}
    </p>
  );
}
