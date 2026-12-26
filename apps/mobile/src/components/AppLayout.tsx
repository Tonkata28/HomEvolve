import { ReactNode } from 'react';
import { PhotoBand } from './PhotoBand';

interface AppLayoutProps {
  /** Round button above the title: profile on the main screen, back inside a flow. */
  leading?: ReactNode;
  title: string;
  /** Optional button on the title's right, e.g. "+" (Figma 745:2473). */
  trailing?: ReactNode;
  description?: string;
  /** Two columns of cards on a computer-sized window. */
  wide?: boolean;
  children: ReactNode;
}

/**
 * Frame of the signed-in screens: photo band, round button, title, content.
 * 24 px gutters as in the "Моите сгради" frames.
 */
export function AppLayout({
  leading,
  title,
  trailing,
  description,
  wide = false,
  children,
}: AppLayoutProps) {
  return (
    <div className={`app-column flex flex-col ${wide ? 'app-wide' : ''}`}>
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-6 pt-[max(48px,calc(env(safe-area-inset-top)+16px))] pb-[max(32px,calc(env(safe-area-inset-bottom)+16px))]">
        {leading && <div className="mb-6 flex">{leading}</div>}
        <div className="flex items-center justify-between gap-4">
          <h1 className="type-title-1 text-text">{title}</h1>
          {trailing}
        </div>
        {description && <p className="type-body mt-3 text-text-muted">{description}</p>}
        <div className="mt-8 flex flex-1 flex-col">{children}</div>
      </main>
    </div>
  );
}
