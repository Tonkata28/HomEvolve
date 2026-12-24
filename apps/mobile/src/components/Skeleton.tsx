import { t } from '../strings';

/**
 * Grey shapes of the cards that are about to appear, instead of the word „Зареждане…“: the screen
 * keeps its form while the data comes. Screen readers still hear that it is loading.
 */
export function Skeleton({
  cards = 3,
  shape = 'row',
  className = '',
}: {
  cards?: number;
  /** row: icon and two lines. card: a title, a large number and a few lines. */
  shape?: 'row' | 'card';
  className?: string;
}) {
  return (
    <div role="status" className={`flex w-full flex-col gap-3.5 ${className}`}>
      <span className="sr-only">{t.common.loading}</span>
      {Array.from({ length: cards }, (_, i) => (
        <div
          key={i}
          aria-hidden="true"
          // The next card starts a moment later, so the light runs down the page.
          style={{ animationDelay: `${i * 120}ms` }}
          className="rounded-xl bg-surface p-4 motion-safe:animate-pulse"
        >
          {shape === 'row' ? (
            <div className="flex items-center gap-3.5">
              <Bar className="size-11 shrink-0 rounded-lg" />
              <div className="flex-1">
                <Bar className="h-3.5 w-1/2" />
                <Bar className="mt-2.5 h-3 w-4/5" />
              </div>
            </div>
          ) : (
            <>
              <Bar className="h-3 w-1/3" />
              <Bar className="mt-3 h-8 w-1/2" />
              <Bar className="mt-5 h-3 w-full" />
              <Bar className="mt-2.5 h-3 w-5/6" />
            </>
          )}
        </div>
      ))}
    </div>
  );
}

/** The same for the inside of one card that already stands on the screen. */
export function SkeletonLines() {
  return (
    <div role="status" className="motion-safe:animate-pulse">
      <span className="sr-only">{t.common.loading}</span>
      <Bar className="h-3 w-1/2" />
      <Bar className="mt-3 h-4 w-4/5" />
      <Bar className="mt-2.5 h-3 w-2/3" />
    </div>
  );
}

function Bar({ className }: { className: string }) {
  return <div className={`rounded-sm bg-border ${className}`} />;
}
