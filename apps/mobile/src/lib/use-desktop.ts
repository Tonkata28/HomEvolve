import { useSyncExternalStore } from 'react';

/** The same width as Tailwind's `lg:` and the desktop block in styles/index.css. */
const query = '(min-width: 1024px)';

/** True on a computer-sized window, for parts that a phone should not even load. */
export function useDesktop(): boolean {
  return useSyncExternalStore(
    (changed) => {
      const media = window.matchMedia(query);
      media.addEventListener('change', changed);
      return () => media.removeEventListener('change', changed);
    },
    () => window.matchMedia(query).matches,
  );
}
