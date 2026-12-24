import { useQuery } from '@tanstack/react-query';
import { ChevronLeft } from 'lucide-react';
import { ReactNode } from 'react';
import { Link } from 'react-router';
import { BuildingHeader } from '../../components/BuildingHeader';
import { PhotoBand } from '../../components/PhotoBand';
import { fetchHome, homeKey } from '../home/home-api';

/**
 * Frame of the finance sub-screens in the design (715:4653, 740:1351, 740:1511): logo, profile,
 * building card, then "‹ Title". `bottom` is a panel fixed to the bottom (the pay or save button).
 */
export function FinanceLayout({
  buildingId,
  title,
  back,
  bottom,
  children,
}: {
  buildingId: string;
  title: string;
  back: string;
  bottom?: ReactNode;
  children: ReactNode;
}) {
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main
        className={`relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+12px))] ${
          bottom
            ? 'pb-[calc(200px+env(safe-area-inset-bottom))]'
            : 'pb-[max(32px,env(safe-area-inset-bottom))]'
        }`}
      >
        <BuildingHeader
          building={home.data?.building}
          pathFor={(id) => `/buildings/${id}/finance`}
        />
        <Link to={back} className="mt-5 mb-3 flex items-center gap-2 self-start text-action">
          <ChevronLeft size={24} strokeWidth={2} aria-hidden="true" />
          <h1 className="type-title-2">{title}</h1>
        </Link>
        {children}
      </main>
      {bottom && (
        <div className="fixed right-0 bottom-0 left-(--sidebar-width) z-30 mx-auto max-w-(--app-max-width) rounded-t-xl bg-surface px-6 pt-5 pb-[max(20px,env(safe-area-inset-bottom))] shadow-bottom-bar">
          {bottom}
        </div>
      )}
    </div>
  );
}

/** A label-value line in a detail card (Figma 740:1635, 740:2194). */
export function InfoRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[88px_1fr] gap-3 py-1.5">
      <dt className="type-caption text-text-muted">{label}</dt>
      <dd className="type-caption-strong text-text">{children}</dd>
    </div>
  );
}
