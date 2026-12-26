import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Camera,
  Check,
  Minus,
  Plus,
  Search,
  SlidersHorizontal,
  Users,
  X,
} from 'lucide-react';
import { useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { PhotoBand } from '../../components/PhotoBand';
import { TextField } from '../../components/TextField';
import { fieldErrorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import {
  Attachment,
  attachmentUrl,
  chatKey,
  Contact,
  createGroup,
  fetchContacts,
  initials,
  uploadAttachment,
} from './chat-api';
import { PlaceFilters } from './ChatList';
import { Avatar } from './ui';

type Place = { entrance?: string; floor?: number; unit?: string };

/**
 * „Нова група“ in two steps (create_group_flow.md, Figma 591:1503 and 591:2289):
 * pick at least two neighbours, then name the group and optionally add a photo.
 */
export function CreateGroupScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [step, setStep] = useState<1 | 2>(1);
  const [query, setQuery] = useState('');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [place, setPlace] = useState<Place>({});
  const [chosen, setChosen] = useState<Map<string, Contact>>(new Map());
  const [name, setName] = useState('');
  const [photo, setPhoto] = useState<Attachment | null>(null);
  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const people = useQuery({
    queryKey: ['chat', buildingId, 'contacts', query.trim().toLowerCase(), place],
    queryFn: () => fetchContacts(buildingId, { q: query.trim(), ...place }),
  });
  const matches = useMemo(() => people.data ?? [], [people.data]);
  const allChosen = matches.length > 0 && matches.every((c) => chosen.has(c.userId));
  const someChosen = matches.some((c) => chosen.has(c.userId));

  const upload = useMutation({
    mutationFn: (picked: File) => uploadAttachment(buildingId, picked),
    onSuccess: async (attachment) => {
      setPhoto(attachment);
      setPhotoUrl(await attachmentUrl(attachment.id));
    },
  });
  const create = useMutation({
    mutationFn: () =>
      createGroup(buildingId, {
        name: name.trim(),
        memberIds: [...chosen.keys()],
        photoId: photo?.id,
      }),
    onSuccess: (conversation) => {
      queryClient.invalidateQueries({ queryKey: chatKey(buildingId) });
      navigate(`/buildings/${buildingId}/chat/${conversation.id}`, { replace: true });
    },
  });

  function toggle(contact: Contact) {
    const next = new Map(chosen);
    if (next.has(contact.userId)) next.delete(contact.userId);
    else next.set(contact.userId, contact);
    setChosen(next);
  }
  function toggleAll() {
    const next = new Map(chosen);
    matches.forEach((c) => (allChosen ? next.delete(c.userId) : next.set(c.userId, c)));
    setChosen(next);
  }

  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-[18px] pt-[max(24px,calc(env(safe-area-inset-top)+16px))] pb-[calc(110px+env(safe-area-inset-bottom))]">
        <div className="grid grid-cols-[40px_1fr_40px] items-center">
          <button
            type="button"
            aria-label={t.chat.back}
            onClick={() => (step === 2 ? setStep(1) : navigate(-1))}
            className="p-1 text-action"
          >
            <ArrowLeft size={22} />
          </button>
          <h1 className="type-title-2 text-center text-text">{t.chat.newGroup}</h1>
        </div>
        <ol className="type-caption-strong mt-4 flex justify-between text-action">
          <li>{step === 2 ? `✓ ${t.chat.stepMembers}` : `① ${t.chat.stepMembers}`}</li>
          <li className={step === 2 ? '' : 'text-text-muted'}>② {t.chat.stepInfo}</li>
        </ol>

        {step === 1 ? (
          <>
            <div className="mt-4 flex items-center gap-2">
              <label className="flex h-[46px] flex-1 items-center gap-2.5 rounded-pill bg-surface px-4">
                <Search size={18} className="text-text-muted" aria-hidden="true" />
                <input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder={t.chat.searchNeighbour}
                  aria-label={t.chat.searchNeighbour}
                  className="type-body min-w-0 flex-1 bg-transparent outline-none"
                />
              </label>
              <button
                type="button"
                aria-label={t.chat.toggleFilters}
                aria-pressed={filtersOpen}
                onClick={() => setFiltersOpen((open) => !open)}
                className={`flex size-[46px] items-center justify-center rounded-pill ${filtersOpen ? 'bg-action text-action-text' : 'bg-surface text-action'}`}
              >
                <SlidersHorizontal size={20} />
              </button>
            </div>
            {filtersOpen && (
              <PlaceFilters buildingId={buildingId} value={place} onChange={setPlace} />
            )}

            {chosen.size > 0 && (
              <div className="mt-4">
                <div className="flex items-center justify-between">
                  <span className="type-body-strong text-text">{t.chat.selected(chosen.size)}</span>
                  <button
                    type="button"
                    onClick={() => setChosen(new Map())}
                    className="type-link text-action"
                  >
                    {t.chat.clear}
                  </button>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {[...chosen.values()].map((c) => (
                    <button
                      key={c.userId}
                      type="button"
                      aria-label={t.chat.removeMember(c.fullName)}
                      onClick={() => toggle(c)}
                      className="type-caption-strong flex h-9 items-center gap-1.5 rounded-pill bg-action-soft px-3 text-action"
                    >
                      {initials(c.fullName)}
                      <X size={13} aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </div>
            )}

            <section className="mt-4 rounded-xl bg-surface p-4">
              <div className="flex items-center justify-between">
                <span className="type-body-strong text-text">
                  {t.chat.residents(matches.length)}
                </span>
                {matches.length > 0 && (
                  <button
                    type="button"
                    onClick={toggleAll}
                    className="type-caption-strong flex items-center gap-1.5 text-action"
                  >
                    <span
                      className={`flex size-[18px] items-center justify-center rounded-xs ${someChosen ? 'bg-action text-action-text' : 'border-[1.5px] border-border-strong'}`}
                    >
                      {allChosen ? <Check size={13} /> : someChosen ? <Minus size={13} /> : null}
                    </span>
                    {allChosen ? t.chat.deselectAll : t.chat.selectAll}
                  </button>
                )}
              </div>
              <ul className="mt-2">
                {matches.map((c) => {
                  const on = chosen.has(c.userId);
                  return (
                    <li key={c.userId}>
                      <button
                        type="button"
                        aria-pressed={on}
                        aria-label={
                          on ? t.chat.removeMember(c.fullName) : t.chat.addMember(c.fullName)
                        }
                        onClick={() => toggle(c)}
                        className="flex min-h-[60px] w-full items-center gap-3 py-1.5 text-left"
                      >
                        <Avatar name={c.fullName} size={38} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[15px] font-medium text-text">
                            {c.fullName}
                          </span>
                          {(c.units[0] ?? c.entrances[0]) && (
                            <span className="block truncate text-[13px] text-text-muted">
                              {c.units[0] ?? t.chat.entranceValue(c.entrances[0]!)}
                            </span>
                          )}
                        </span>
                        <span
                          className={`flex size-7 items-center justify-center rounded-pill ${on ? 'bg-action text-action-text' : 'bg-action-soft text-action'}`}
                          aria-hidden="true"
                        >
                          {on ? <Check size={16} /> : <Plus size={15} />}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          </>
        ) : (
          <>
            <div className="mt-6 flex flex-col items-center">
              <button
                type="button"
                onClick={() => file.current?.click()}
                aria-label={photo ? t.chat.changePhoto : t.chat.addPhoto}
                className="relative flex size-28 items-center justify-center rounded-pill bg-action-soft text-action"
              >
                {photoUrl ? (
                  <img src={photoUrl} alt="" className="size-full rounded-pill object-cover" />
                ) : (
                  <Users size={44} strokeWidth={1.5} />
                )}
                <span className="absolute right-0 bottom-1 flex size-8 items-center justify-center rounded-pill bg-surface shadow-speed-dial">
                  <Camera size={16} />
                </span>
              </button>
              <span className="type-body-strong mt-2 text-action">
                {upload.isPending ? t.chat.uploading : photo ? t.chat.changePhoto : t.chat.addPhoto}
              </span>
              <input
                ref={file}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="sr-only"
                tabIndex={-1}
                onChange={(event) => {
                  const picked = event.target.files?.[0];
                  event.target.value = '';
                  if (picked) upload.mutate(picked);
                }}
              />
            </div>
            <div className="mt-6">
              <TextField
                label={`${t.chat.groupName} *`}
                placeholder={t.chat.groupNamePlaceholder}
                value={name}
                maxLength={60}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
            <div className="mt-5 flex items-center justify-between">
              <span className="type-caption text-text-muted">
                {t.chat.groupMembers(chosen.size + 1)}
              </span>
              <button type="button" onClick={() => setStep(1)} className="type-link text-action">
                {t.chat.change} →
              </button>
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {[...chosen.values()].map((c) => (
                <span
                  key={c.userId}
                  title={c.fullName}
                  className="type-caption-strong flex h-9 items-center rounded-pill bg-action-soft px-4 text-action"
                >
                  {initials(c.fullName)}
                </span>
              ))}
            </div>
            {(create.isError || upload.isError) && (
              <div className="mt-4">
                <FormMessage kind="error">
                  {fieldErrorMessage(create.error ?? upload.error)}
                </FormMessage>
              </div>
            )}
          </>
        )}
      </main>
      <div className="fixed right-0 bottom-0 left-(--sidebar-width) z-30 mx-auto max-w-(--app-max-width) px-[18px] pt-2 pb-[max(18px,env(safe-area-inset-bottom))]">
        {step === 1 ? (
          <>
            {chosen.size < 2 && (
              <p className="type-caption mb-2 text-text-muted">{t.chat.pickTwo}</p>
            )}
            <Button disabled={chosen.size < 2} onClick={() => setStep(2)}>
              {t.chat.nextStep} →
            </Button>
          </>
        ) : (
          <Button
            disabled={name.trim().length < 2 || upload.isPending}
            loading={create.isPending}
            onClick={() => create.mutate()}
          >
            {t.chat.create}
          </Button>
        )}
      </div>
    </div>
  );
}
