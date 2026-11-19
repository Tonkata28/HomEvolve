import { api } from '../../lib/api-client';

/** Shapes from the "Сграда" endpoints (apps/api/app/buildings/units.py). */

export type UnitRelation = 'OWNER' | 'TENANT' | 'RESIDENT';

export interface MyUnit {
  id: string;
  number: string;
  floor: number;
  entrance: string;
  relation: UnitRelation;
}

export interface MyUnits {
  units: MyUnit[];
  pending: { requestId: string; number: string; entrance: string; role: string }[];
  unitCount: number;
}

export interface UnitPerson {
  name: string;
  me: boolean;
  hasAccount: boolean;
  since: string;
}

export interface UnitDetail {
  id: string;
  number: string;
  floor: number;
  entrance: string;
  owners: UnitPerson[];
  household: UnitPerson[];
  tenants: UnitPerson[];
  isOwner: boolean;
  joinCode: string | null;
}

export interface About {
  name: string;
  address: string;
  city: string;
  entranceCount: number;
  floorCount: number;
  unitCount: number;
  entrances: { name: string; units: number; floors: number }[];
  managers: { name: string; entrances: string[] }[];
}

export interface RegisterUnit {
  id: string;
  number: string;
  floor: number;
  entrance: string;
  owners: string[];
  confirmedOwners: number;
  needsCheck: boolean;
}

export const buildingKey = (buildingId: string) => ['building', buildingId] as const;

export const fetchMyUnits = (buildingId: string) =>
  api<MyUnits>('GET', `/buildings/${buildingId}/my-units`);
export const fetchUnit = (unitId: string) => api<UnitDetail>('GET', `/units/${unitId}`);
export const fetchAbout = (buildingId: string) =>
  api<About>('GET', `/buildings/${buildingId}/about`);
export const fetchRegister = (buildingId: string) =>
  api<{ units: RegisterUnit[] }>('GET', `/buildings/${buildingId}/register`);

/** "Мария Иванова" → "МИ". */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('');
}
