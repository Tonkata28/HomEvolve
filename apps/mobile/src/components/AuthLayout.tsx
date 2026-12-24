import { CreditCard, LucideIcon, MessageSquareText, Wrench } from 'lucide-react';
import { ReactNode } from 'react';
import photo from '../assets/brand/photo-band.jpg';
import { t } from '../strings';
import { BrandLogo } from './BrandLogo';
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
 * On a computer-sized window the page is split: what HomEvolve is on the left, the form in the
 * middle of the right half.
 */
export function AuthLayout({
  title,
  description,
  children,
  footer,
  compact = false,
}: AuthLayoutProps) {
  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-2">
      <Welcome />
      <div className="app-column flex flex-col">
        <div className="lg:hidden">
          <PhotoBand strength="auth" />
        </div>

        <main className="relative flex flex-1 flex-col px-(--screen-gutter-auth) pt-[max(72px,calc(env(safe-area-inset-top)+40px))] pb-[max(44px,calc(env(safe-area-inset-bottom)+24px))] lg:justify-center lg:py-10">
          <div className="flex items-center gap-3 lg:hidden">
            <BrandLogo size={56} className="size-14" />
            <span className="type-brand text-action">{t.brand}</span>
          </div>

          <h1 className={`type-display text-text lg:mt-0 ${compact ? 'mt-[72px]' : 'mt-[104px]'}`}>
            {title}
          </h1>
          {description && <p className="type-input mt-2 text-text-muted">{description}</p>}

          <div
            className={`flex flex-1 flex-col lg:flex-none ${compact ? 'mt-[18px]' : 'mt-[30px]'}`}
          >
            {children}
          </div>

          {footer && <p className="type-body mt-8 text-center text-text-muted">{footer}</p>}
        </main>
      </div>
    </div>
  );
}

/** The left half on a computer. A phone goes straight to the form. */
function Welcome() {
  const points: [LucideIcon, string][] = [
    [CreditCard, t.welcome.money],
    [MessageSquareText, t.welcome.people],
    [Wrench, t.welcome.building],
  ];
  return (
    <aside className="relative hidden overflow-hidden border-r border-border-strong bg-action-soft lg:block">
      <img
        src={photo}
        alt=""
        className="absolute inset-0 size-full object-cover"
        style={{ opacity: 'var(--photo-band-opacity-auth)' }}
      />
      <div className="sticky top-0 flex h-dvh flex-col justify-between p-12">
        <div className="flex items-center gap-3">
          <BrandLogo size={56} className="size-14" />
          <span className="type-brand text-action">{t.brand}</span>
        </div>
        <div className="max-w-[460px] rounded-xl bg-surface p-7">
          <p className="type-title-1 text-text">{t.welcome.title}</p>
          <ul className="mt-5 flex flex-col gap-4">
            {points.map(([Icon, text]) => (
              <li key={text} className="flex items-center gap-3.5">
                <span
                  className="flex size-10 shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
                  aria-hidden="true"
                >
                  <Icon size={20} strokeWidth={1.8} />
                </span>
                <span className="type-body text-text">{text}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </aside>
  );
}
