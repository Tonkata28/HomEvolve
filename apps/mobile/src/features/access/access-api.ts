import { api } from '../../lib/api-client';

/** Shapes from apps/api/app/access (unlocking an entrance). */

export type Relation = 'OWNER' | 'TENANT' | 'RESIDENT' | 'MANAGER';

export interface EntranceAccess {
  entranceId: string;
  entrance: string;
  /** null: no controller is fixed on this entrance yet. */
  deviceName: string | null;
  online: boolean;
  relation: Relation;
  unit: string | null;
}

export interface Access {
  buildingName: string;
  entrances: EntranceAccess[];
}

export type UnlockStatus = 'DENIED' | 'SENT' | 'EXECUTED' | 'FAILED' | 'EXPIRED';
export type UnlockReason =
  'NOT_ALLOWED' | 'NO_DEVICE' | 'DEVICE_OFFLINE' | 'DEVICE_ERROR' | 'NO_ANSWER';

export interface UnlockRequest {
  id: string;
  entranceId: string;
  status: UnlockStatus;
  reason: UnlockReason | null;
  createdAt: string;
  expiresAt: string | null;
  finishedAt: string | null;
}

export const accessKey = (buildingId: string) => ['access', buildingId] as const;
export const unlockKey = (requestId: string) => ['access', 'request', requestId] as const;

export function fetchAccess(buildingId: string): Promise<Access> {
  return api<Access>('GET', `/buildings/${buildingId}/access`);
}

/** One press. A new clientId every time; the same one sent again never opens twice. */
export function unlock(entranceId: string, clientId: string): Promise<UnlockRequest> {
  return api<UnlockRequest>('POST', `/entrances/${entranceId}/unlock`, { clientId });
}

export function fetchUnlock(requestId: string): Promise<UnlockRequest> {
  return api<UnlockRequest>('GET', `/access/requests/${requestId}`);
}
