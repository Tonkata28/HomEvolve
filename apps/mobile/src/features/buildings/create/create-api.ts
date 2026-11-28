import { api } from '../../../lib/api-client';
import { BuildingCard } from '../buildings-api';
import { CreateBuildingPayload, ManagementMode } from './create-model';

export interface CreatedEntrance {
  condominiumId: string;
  /** Empty when the whole building is managed together. */
  name: string;
  joinCode: string;
  managedByMe: boolean;
}

export interface CreatedBuilding {
  buildingId: string;
  name: string;
  managementMode: ManagementMode;
  entrances: CreatedEntrance[];
}

export function createBuilding(payload: CreateBuildingPayload): Promise<CreatedBuilding> {
  return api<CreatedBuilding>('POST', '/buildings', payload);
}

export function createManagerInvite(
  condominiumId: string,
): Promise<{ url: string; expiresAt: string }> {
  return api('POST', `/condominiums/${condominiumId}/manager-invites`);
}

export function getManagerInvite(
  token: string,
): Promise<{ building: BuildingCard; entrances: string[] }> {
  return api('GET', `/manager-invites/${encodeURIComponent(token)}`);
}

export function acceptManagerInvite(token: string): Promise<void> {
  return api('POST', `/manager-invites/${encodeURIComponent(token)}/accept`);
}

/** Shares through the phone's share sheet when there is one, otherwise copies. Returns how. */
export async function shareOrCopy(text: string): Promise<'shared' | 'copied' | 'failed'> {
  try {
    if (navigator.share) {
      await navigator.share({ text });
      return 'shared';
    }
    await navigator.clipboard.writeText(text);
    return 'copied';
  } catch {
    return 'failed';
  }
}
