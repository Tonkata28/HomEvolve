import logo from '../../assets/brand/logo.png';
import { t } from '../../strings';

/** Shown while the stored session is being restored (Figma 714:3605). */
export function SplashScreen() {
  return (
    <div
      className="app-column flex flex-col items-center justify-center"
      role="status"
      aria-label={t.common.loading}
    >
      <img src={logo} alt="" width={112} height={112} className="size-28" />
      <p className="mt-6 font-semibold text-action text-[28px] leading-[34px]">{t.brand}</p>
      <p className="type-caption absolute bottom-[max(34px,calc(env(safe-area-inset-bottom)+16px))] text-text-muted">
        {t.copyright(new Date().getFullYear())}
      </p>
    </div>
  );
}
