import { config } from '../config';
import { api } from './api-client';

/**
 * Profile photos (app/images on the server). A photo is shrunk in the browser before it is sent:
 * at most 1024 px on the longer side, as JPEG. A phone photo of 4 MB becomes about 150 KB, which
 * keeps the database small and the upload quick on a weak connection.
 */

const MAX_SIDE = 1024;

/** "/images/…" from the server → a full address the <img> can load (the API may be elsewhere). */
export function imageSrc(url: string | null | undefined): string | null {
  if (!url) return null;
  return url.startsWith('/images/') ? `${config.apiUrl}${url}` : url;
}

/** Shrinks the picked file and returns it as base64 JPEG (without the "data:" prefix). */
export async function shrinkToJpeg(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const dataUrl = canvas.toDataURL('image/jpeg', 0.85);
  return dataUrl.slice(dataUrl.indexOf(',') + 1);
}

export async function uploadPhoto(file: File): Promise<{ id: string; url: string }> {
  return api<{ id: string; url: string }>('POST', '/images', { data: await shrinkToJpeg(file) });
}

export const setProfilePhoto = (imageId: string | null) =>
  api<{ photoUrl: string | null }>('PUT', '/profile/photo', { imageId });

export const setBuildingPhoto = (buildingId: string, imageId: string | null) =>
  api<{ photoUrl: string | null }>('PUT', `/buildings/${buildingId}/photo`, { imageId });
