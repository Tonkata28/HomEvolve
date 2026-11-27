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
  canManage: boolean;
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
  managers: { name: string; userId: string | null; entrances: string[] }[];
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

export interface BuildingPerson {
  name: string;
  userId: string | null;
  relation: UnitRelation;
  unitId: string;
  unit: string;
  entrance: string;
}

export interface Device {
  id: string;
  name: string;
  entrance: string;
  online: boolean;
  allowed: number;
}

export type SupportCategory = 'LIFT' | 'DOORS' | 'EMERGENCY' | 'OTHER';

export interface SupportContact {
  id: string;
  category: SupportCategory;
  name: string;
  note: string;
  phone: string | null;
}

export type SupportContactInput = Omit<SupportContact, 'id'> & { reason?: string | null };

export type ChangeAction =
  | 'OWNER_CONFIRMED'
  | 'TENANT_CONFIRMED'
  | 'REQUEST_REJECTED'
  | 'CONTACT_ADDED'
  | 'CONTACT_CHANGED'
  | 'CONTACT_REMOVED'
  | 'MANAGER_INVITED'
  | 'MANAGER_JOINED';

export interface ChangeEntry {
  id: string;
  action: ChangeAction | string;
  subject: string;
  author: string;
  reason: string | null;
  at: string;
}

export const fetchHistory = (buildingId: string) =>
  api<{ changes: ChangeEntry[] }>('GET', `/buildings/${buildingId}/history`);

export const fetchPeople = (buildingId: string) =>
  api<{ people: BuildingPerson[] }>('GET', `/buildings/${buildingId}/people`);
export const fetchDevices = (buildingId: string) =>
  api<{ devices: Device[]; entrancesWithoutDevice: string[] }>(
    'GET',
    `/buildings/${buildingId}/devices`,
  );
export const fetchSupportContacts = (buildingId: string) =>
  api<{ contacts: SupportContact[]; canEdit: boolean }>(
    'GET',
    `/buildings/${buildingId}/support-contacts`,
  );
export const addSupportContact = (buildingId: string, body: SupportContactInput) =>
  api<SupportContact>('POST', `/buildings/${buildingId}/support-contacts`, body);
export const editSupportContact = (id: string, body: SupportContactInput) =>
  api<SupportContact>('PUT', `/support-contacts/${id}`, body);
export const deleteSupportContact = (id: string, reason?: string | null) =>
  api<void>(
    'DELETE',
    `/support-contacts/${id}${reason?.trim() ? `?reason=${encodeURIComponent(reason.trim())}` : ''}`,
  );

/** "Мария Иванова" → "МИ". */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('');
}
