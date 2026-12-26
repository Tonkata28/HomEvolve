import { useQuery } from '@tanstack/react-query';
import { Check, ChevronDown, Contact } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { BrandLogo } from './BrandLogo';
import { fetchOverview, overviewKey } from '../features/buildings/buildings-api';
import { t } from '../strings';
import { NotificationsButton } from '../features/notifications/NotificationsScreen';
import { ProfileButton } from './ProfileMenu';

interface BuildingInfo {
  id: string;
  name: string;
  address: string;
  city: string;
}

/** Top of every building tab: logo, profile, and the building with its switcher (Figma 714:3210). */
export function BuildingHeader({
  building,
  pathFor,
}: {
  building: BuildingInfo | undefined;
  /** Where another building opens: its start screen, or the same tab of that building. */
  pathFor: (buildingId: string) => string;
}) {
  return (
    // On a computer the logo and the contacts are in the menu: the building and the buttons share a row.
    <div className="lg:flex lg:flex-row-reverse lg:items-center lg:gap-4">
      <header className="flex items-center justify-between">
        <Link to="/home" aria-label={t.home.allBuildings} className="lg:hidden">
          <BrandLogo size={40} className="size-10" />
        </Link>
        <div className="flex items-center gap-2.5">
          {building && (
            <Link
              to={`/buildings/${building.id}/community/contacts`}
              aria-label={t.home.contacts}
              className="flex size-11 items-center justify-center rounded-pill bg-surface text-action lg:hidden"
            >
              <Contact size={20} strokeWidth={1.8} />
            </Link>
          )}
          <ProfileButton size="regular" align="right" />
          <NotificationsButton />
        </div>
      </header>
      {building && <BuildingSwitcher building={building} pathFor={pathFor} />}
    </div>
  );
}

/** Building name and address; opens a list of my other buildings (the chevron in the design). */
function BuildingSwitcher({
  building,
  pathFor,
}: {
  building: BuildingInfo;
  pathFor: (id: string) => string;
}) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const overview = useQuery({ queryKey: overviewKey, queryFn: fetchOverview, enabled: open });

  return (
    <div className="relative mt-4 lg:mt-0 lg:flex-1">
      <button
        type="button"
        aria-expanded={open}
        aria-label={t.home.switchBuilding}
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center gap-3 rounded-lg bg-surface px-3.5 py-3 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="type-title-3 block truncate text-text">{building.name}</span>
          <span className="type-micro mt-0.5 block truncate text-text-muted">
            {building.address} · {building.city}
          </span>
        </span>
        <ChevronDown
          size={20}
          strokeWidth={2}
          className={`text-action transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>
      {open && (
        <ul className="absolute inset-x-0 top-full z-20 mt-2 divide-y divide-border rounded-lg bg-surface px-3.5 shadow-speed-dial">
          {overview.data?.buildings.map((other) => (
            <li key={other.id}>
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  navigate(pathFor(other.id));
                }}
                className="flex w-full items-center gap-2 py-3 text-left"
              >
                <span className="type-body-strong min-w-0 flex-1 truncate text-text">
                  {other.name}
                </span>
                {other.id === building.id && (
                  <Check size={18} className="text-action" aria-hidden="true" />
                )}
              </button>
            </li>
          ))}
          <li>
            <Link to="/home" className="type-link block py-3 text-action">
              {t.home.allBuildings}
            </Link>
          </li>
        </ul>
      )}
    </div>
  );
}

/** "Личен изглед / Управление" (segmented control, 36 px). Shown only to someone who has both. */
export function ViewTabs({
  value,
  onChange,
  personalLabel = t.home.personal,
}: {
  value: 'personal' | 'management';
  onChange: (value: 'personal' | 'management') => void;
  /** „Общност“ names its left side by what it is (shared with everyone), not „Личен изглед“. */
  personalLabel?: string;
}) {
  return (
    <div
      role="tablist"
      className="mx-3 mt-4 flex lg:mx-0 lg:max-w-md rounded-pill bg-action-soft p-1"
    >
      {(['personal', 'management'] as const).map((option) => (
        <button
          key={option}
          type="button"
          role="tab"
          aria-selected={value === option}
          onClick={() => onChange(option)}
          className={`type-caption-strong h-[30px] flex-1 rounded-pill ${value === option ? 'bg-surface text-text' : 'text-action'}`}
        >
          {option === 'personal' ? personalLabel : t.home.management}
        </button>
      ))}
    </div>
  );
}
