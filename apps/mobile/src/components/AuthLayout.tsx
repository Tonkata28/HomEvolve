import { ReactNode } from 'react';
import photo from '../assets/brand/photo-band.jpg';
import { BrandLogo } from './BrandLogo';
import { t } from '../strings';
import { PhotoBand } from './PhotoBand';

interface AuthLayoutProps {
  title: string;
  /** Optional explanation under the title. */
  description?: ReactNode;
  children: ReactNode;
  /** Line pinned to the bottom of the screen, e.g. "No profile? Register". */
  footer?: ReactNode;
  /** Tighter spacing for the long registration form, as in Figma 714:3548. */
  compact?: boolean;
}

/**
 * Shared frame of the signed-out screens: photo band, logo, title, content, footer.
 * Positions follow Figma 714:3508 (logo at 72 px, title at 232 px, 24 px gutters).
 * On a computer (the lg: classes) the photo fills the window and the title, the form and the
 * footer sit in a translucent card under the centred logo.
 */
export function AuthLayout({ title, description, children, footer, compact = false }: AuthLayoutProps) {
  return (
    <>
      <WindowPhoto />

      <div className="app-column flex flex-col lg:max-w-[544px]! lg:overflow-visible! lg:bg-transparent!">
        <div className="lg:hidden">
          <PhotoBand strength="auth" />
        </div>

        <main className="relative flex flex-1 flex-col px-(--screen-gutter-auth) pt-[max(72px,calc(env(safe-area-inset-top)+40px))] pb-[max(44px,calc(env(safe-area-inset-bottom)+24px))] lg:pt-[max(28px,calc((100dvh-740px)/2))] lg:pb-7">
          <div className="flex items-center gap-3 lg:justify-center">
            <BrandLogo size={56} className="size-14" />
            <span className="type-brand text-action">{t.brand}</span>
          </div>

          <div className="flex flex-1 flex-col lg:mt-5 lg:flex-none lg:rounded-xl lg:bg-surface/78 lg:px-8 lg:py-7 lg:shadow-[0_16px_44px_rgb(11_46_77/0.18)] lg:backdrop-blur-[14px] lg:[&_div:has(>input)]:shadow-[inset_0_0_0_1px_var(--color-border-strong)]">
            <h1
              className={`type-display text-text lg:mt-0 lg:text-center ${compact ? 'mt-[72px]' : 'mt-[104px]'}`}
            >
              {title}
            </h1>
            {description && (
              <p className="type-input mt-2 text-text-muted lg:text-center">{description}</p>
            )}

            <div className={`flex flex-1 flex-col lg:flex-none ${compact ? 'mt-[18px]' : 'mt-[30px]'}`}>
              {children}
            </div>

            {footer && <p className="type-body mt-8 text-center text-text-muted">{footer}</p>}
          </div>
        </main>
      </div>
    </>
  );
}

/** Computer only: the photo behind the whole window, paler towards the bottom. */
function WindowPhoto() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 hidden lg:block">
      <img
        src={photo}
        alt=""
        className="size-full object-cover"
        style={{ opacity: 0.55 }}
      />
      <div
        className="absolute inset-0"
        style={{
          background:
            'linear-gradient(180deg, color-mix(in srgb, var(--color-bg) 30%, transparent), color-mix(in srgb, var(--color-bg) 72%, transparent))',
        }}
      />
    </div>
  );
}
