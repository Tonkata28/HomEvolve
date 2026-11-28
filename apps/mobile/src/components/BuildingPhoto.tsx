import { Building2 } from 'lucide-react';
import { imageSrc } from '../lib/photos';

interface BuildingPhotoProps {
  url: string | null;
  /** Side of the square in pixels. */
  size: number;
}

/** The building's photo, or a quiet building icon until a photo is added. */
export function BuildingPhoto({ url, size }: BuildingPhotoProps) {
  const src = imageSrc(url);
  if (src) {
    return (
      <img
        src={src}
        alt=""
        width={size}
        height={size}
        className="shrink-0 rounded-md object-cover"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <div
      aria-hidden="true"
      className="flex shrink-0 items-center justify-center rounded-md bg-action-soft text-action"
      style={{ width: size, height: size }}
    >
      <Building2 size={Math.round(size * 0.4)} strokeWidth={1.6} />
    </div>
  );
}
