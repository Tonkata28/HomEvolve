import { ReactNode } from 'react';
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
 * On a computer the photo fills the window and everything under the logo stands in a see-through
 * panel (.auth-page and .auth-panel in styles/index.css). The phone screen has neither.
 */
export function AuthLayout({
  title,
  description,
  children,
  footer,
  compact = false,
}: AuthLayoutProps) {
  return (
    <div className="app-column auth-page flex flex-col">
      <PhotoBand strength="auth" />

      <main className="relative flex flex-1 flex-col px-(--screen-gutter-auth) pt-[max(72px,calc(env(safe-area-inset-top)+40px))] pb-[max(44px,calc(env(safe-area-inset-bottom)+24px))] lg:pt-[max(28px,calc((100dvh-740px)/2))] lg:pb-7">
        <div className="flex items-center gap-3 lg:justify-center">
          <BrandLogo size={56} className="size-14" />
          <span className="type-brand text-action">{t.brand}</span>
        </div>

        <div className="auth-panel flex flex-1 flex-col lg:-mx-8 lg:mt-5 lg:flex-none lg:px-8 lg:py-7">
          <h1
            className={`type-display text-text lg:mt-0 lg:text-center ${compact ? 'mt-[72px]' : 'mt-[104px]'}`}
          >
            {title}
          </h1>
          {description && <p className="type-input mt-2 text-text-muted">{description}</p>}

          <div
            className={`flex flex-1 flex-col lg:flex-none ${compact ? 'mt-[18px]' : 'mt-[30px]'}`}
          >
            {children}
          </div>

          {footer && <p className="type-body mt-8 text-center text-text-muted">{footer}</p>}
        </div>
      </main>
    </div>
  );
}
