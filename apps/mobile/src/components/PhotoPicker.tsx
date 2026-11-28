import { useMutation } from '@tanstack/react-query';
import { Camera, Trash2 } from 'lucide-react';
import { ChangeEvent, ReactNode, useRef } from 'react';
import { fieldErrorMessage } from '../lib/error-message';
import { uploadPhoto } from '../lib/photos';
import { t } from '../strings';

/**
 * "Смени снимката" / "Премахни": picks a photo, shrinks and uploads it, then hands its id to
 * `onSave` (which attaches it to the profile or the building). Only JPG and PNG are offered.
 */
export function PhotoPicker({
  hasPhoto,
  onSave,
  compact = false,
  preview,
}: {
  hasPhoto: boolean;
  onSave: (imageId: string | null) => Promise<unknown>;
  compact?: boolean;
  /** The current picture; with it, the picture itself opens the picker (with a camera badge). */
  preview?: ReactNode;
}) {
  const input = useRef<HTMLInputElement>(null);
  const change = useMutation({
    mutationFn: async (file: File | null) => onSave(file ? (await uploadPhoto(file)).id : null),
  });
  const picked = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file) change.mutate(file);
  };
  if (preview)
    return (
      <div className="flex flex-col items-start gap-1">
        <button
          type="button"
          disabled={change.isPending}
          onClick={() => input.current?.click()}
          aria-label={hasPhoto ? t.photos.change : t.photos.add}
          className="relative shrink-0 disabled:opacity-60"
        >
          {preview}
          <span className="absolute -right-1.5 -bottom-1.5 flex size-7 items-center justify-center rounded-pill bg-action text-action-text shadow-speed-dial">
            <Camera size={14} aria-hidden="true" />
          </span>
        </button>
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png"
          className="hidden"
          onChange={picked}
        />
      </div>
    );
  return (
    <div className={compact ? 'flex flex-col gap-1' : 'mt-2 flex flex-col gap-1'}>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <button
          type="button"
          disabled={change.isPending}
          onClick={() => input.current?.click()}
          className="type-caption-strong inline-flex items-center gap-1.5 text-action disabled:opacity-60"
        >
          <Camera size={15} aria-hidden="true" />
          {change.isPending ? t.photos.uploading : hasPhoto ? t.photos.change : t.photos.add}
        </button>
        {hasPhoto && !change.isPending && (
          <button
            type="button"
            onClick={() => change.mutate(null)}
            className="type-caption-strong inline-flex items-center gap-1.5 text-text-muted"
          >
            <Trash2 size={15} aria-hidden="true" />
            {t.photos.remove}
          </button>
        )}
      </div>
      {change.isError && (
        <p className="type-caption text-danger" role="alert">
          {fieldErrorMessage(change.error)}
        </p>
      )}
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png"
        className="hidden"
        onChange={picked}
      />
    </div>
  );
}
