import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AppWindow,
  ArrowUpDown,
  BadgeEuro,
  Banknote,
  Bug,
  Building,
  Building2,
  Calculator,
  Cctv,
  ChevronRight,
  Clock,
  DraftingCompass,
  Droplets,
  ExternalLink,
  FireExtinguisher,
  Globe,
  Hammer,
  HardHat,
  House,
  KeyRound,
  Layers,
  LucideIcon,
  Map as MapIcon,
  MapPin,
  PaintRoller,
  Phone,
  Plus,
  Scale,
  Search,
  ShieldCheck,
  SprayCan,
  Star,
  Sun,
  Thermometer,
  Trash2,
  Trees,
  Truck,
  UserCog,
  Wifi,
  Wind,
  Wrench,
  Zap,
} from 'lucide-react';
import { ReactNode, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { FormMessage } from '../../components/FormMessage';
import { TextField } from '../../components/TextField';
import { errorMessage, fieldErrorMessage } from '../../lib/error-message';
import { locale, t } from '../../strings';
import { BottomSheet, ConfirmDialog } from '../community/ui';
import { BackButton } from '../home/HelpScreen';
import {
  CATEGORIES,
  Category,
  fetchGoogle,
  fetchPlaceDetails,
  fetchPlaces,
  fetchProviders,
  fetchServicesHome,
  GooglePlace,
  isCategory,
  PlaceDetails,
  placesKey,
  Provider,
  recommend,
  removeProvider,
  reviewProvider,
  servicesKey,
  setRegion,
} from './services-api';

/**
 * „Услуги“ from the "Още" menu: firms and tradespeople for the building, in its region.
 * The firms of the town come from Google Maps (asked live, never stored) and open with their
 * details; under them, tradespeople that neighbours in the region recommend, with stars.
 */

const ICONS: Record<Category, LucideIcon> = {
  PLUMBING: Droplets,
  ELECTRICAL: Zap,
  MAINTENANCE: Wrench,
  LIFTS: ArrowUpDown,
  WELDING: Hammer,
  ROOFING: House,
  FACADES: Building,
  PAINTING: PaintRoller,
  CONSTRUCTION: HardHat,
  WINDOWS: AppWindow,
  LOCKSMITH: KeyRound,
  SECURITY: Cctv,
  HEATING: Thermometer,
  CHIMNEYS: Wind,
  FIRE_SAFETY: FireExtinguisher,
  CLEANING: SprayCan,
  CARPETS: Layers,
  PEST_CONTROL: Bug,
  GARDENING: Trees,
  WASTE: Trash2,
  MOVING: Truck,
  TELECOM: Wifi,
  ENERGY: Sun,
  PROPERTY_MANAGER: UserCog,
  ACCOUNTING: Calculator,
  LEGAL: Scale,
  REAL_ESTATE: Building2,
  CREDIT: Banknote,
  INSURANCE: ShieldCheck,
  VALUATION: BadgeEuro,
  DESIGN: DraftingCompass,
  SURVEYING: MapIcon,
};

const homeKey = (buildingId: string) => [...servicesKey(buildingId), 'home'] as const;
const listKey = (buildingId: string, category: Category) =>
  [...servicesKey(buildingId), 'list', category] as const;

export function ServicesScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const home = useQuery({
    queryKey: homeKey(buildingId),
    queryFn: () => fetchServicesHome(buildingId),
  });
  const [query, setQuery] = useState('');
  const data = home.data;
  const needle = query.trim().toLocaleLowerCase(locale);
  const shown = CATEGORIES.filter((c) =>
    t.services.categories[c].toLocaleLowerCase(locale).includes(needle),
  );

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}`)} />}
      title={t.services.title}
    >
      {home.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
      {home.isError && <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>}
      {data && (
        <>
          {data.region ? (
            <p className="type-caption mb-3 flex items-center gap-1.5 px-1 text-text-muted">
              <MapPin size={14} strokeWidth={1.8} aria-hidden="true" />
              {t.services.inRegion(data.regionName ?? '')}
            </p>
          ) : (
            <RegionCard buildingId={buildingId} canSet={data.canSetRegion} />
          )}
          <label className="mb-4 flex h-12 items-center gap-3 rounded-pill bg-surface px-4">
            <Search size={20} strokeWidth={1.8} className="text-text-muted" aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t.services.search}
              aria-label={t.services.search}
              className="type-body min-w-0 flex-1 bg-transparent text-text outline-none placeholder:text-text-muted"
            />
          </label>
          {shown.length === 0 ? (
            <p className="type-body px-1 text-text-muted">{t.services.noMatch}</p>
          ) : (
            <Card>
              {shown.map((category) => {
                const Icon = ICONS[category];
                return (
                  <li key={category}>
                    <button
                      type="button"
                      onClick={() => navigate(`/buildings/${buildingId}/services/${category}`)}
                      className="flex w-full items-center gap-3.5 py-3 text-left"
                    >
                      <Tile>
                        <Icon size={20} strokeWidth={1.7} />
                      </Tile>
                      <div className="min-w-0 flex-1">
                        <p className="type-body-strong text-text">
                          {t.services.categories[category]}
                        </p>
                        {(data.counts[category] ?? 0) > 0 && (
                          <p className="type-caption text-text-muted">
                            {t.services.count(data.counts[category] ?? 0)}
                          </p>
                        )}
                      </div>
                      <ChevronRight
                        size={20}
                        strokeWidth={2}
                        className="text-action"
                        aria-hidden="true"
                      />
                    </button>
                  </li>
                );
              })}
            </Card>
          )}
        </>
      )}
    </AppLayout>
  );
}

/** The town is not one we know: the manager picks the region; the others are told so. */
function RegionCard({ buildingId, canSet }: { buildingId: string; canSet: boolean }) {
  const queryClient = useQueryClient();
  const places = useQuery({
    queryKey: placesKey,
    queryFn: fetchPlaces,
    staleTime: Infinity,
    enabled: canSet,
  });
  const [region, setRegionValue] = useState('');
  const save = useMutation({
    mutationFn: () => setRegion(buildingId, region),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: servicesKey(buildingId) }),
  });
  return (
    <div className="mb-4 flex flex-col gap-3 rounded-xl bg-surface p-4">
      <p className="type-body text-text">{t.services.noRegion}</p>
      {canSet ? (
        <>
          <p className="type-caption text-text-muted">{t.services.pickRegionHint}</p>
          <RegionSelect
            label={t.services.pickRegion}
            value={region}
            regions={places.data?.regions ?? []}
            onChange={setRegionValue}
          />
          {save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>}
          <button
            type="button"
            disabled={!region || save.isPending}
            onClick={() => save.mutate()}
            className="type-body-strong h-12 rounded-pill bg-action text-action-text disabled:opacity-60"
          >
            {t.services.saveRegion}
          </button>
        </>
      ) : (
        <p className="type-caption text-text-muted">{t.services.askManager}</p>
      )}
    </div>
  );
}

export function ServiceCategoryScreen() {
  const { buildingId = '', category: param = '' } = useParams();
  const navigate = useNavigate();
  const category: Category = isCategory(param) ? param : 'PLUMBING';
  const home = useQuery({
    queryKey: homeKey(buildingId),
    queryFn: () => fetchServicesHome(buildingId),
  });
  const list = useQuery({
    queryKey: listKey(buildingId, category),
    queryFn: () => fetchProviders(buildingId, category),
  });
  // Asked once per visit: Google's answers are not kept, and each search costs.
  const google = useQuery({
    queryKey: [...servicesKey(buildingId), 'google', category],
    queryFn: () => fetchGoogle(buildingId, category),
    staleTime: 10 * 60_000,
    retry: false,
  });
  const [recommending, setRecommending] = useState(false);
  const [open, setOpen] = useState<Provider | null>(null);
  const hasRegion = Boolean(home.data?.region);

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/services`)} />}
      title={t.services.categories[category]}
    >
      <SectionTitle>
        {home.data?.city ? t.services.firmsIn(home.data.city) : t.services.google}
      </SectionTitle>
      {google.isPending && <p className="type-body text-text-muted">{t.services.loadingGoogle}</p>}
      {google.isError && <FormMessage kind="error">{errorMessage(google.error)}</FormMessage>}
      {google.data && (
        <GoogleList
          result={google.data}
          onOpen={(place) =>
            navigate(
              `/buildings/${buildingId}/services/${category}/place/${encodeURIComponent(place.id)}`,
            )
          }
        />
      )}

      {hasRegion && (
        <>
          <SectionTitle>{t.services.local}</SectionTitle>
          {list.isError && <FormMessage kind="error">{errorMessage(list.error)}</FormMessage>}
          <div className="flex flex-col gap-3">
            {list.data?.map((provider) => (
              <ProviderCard
                key={provider.id}
                provider={provider}
                onOpen={() => setOpen(provider)}
              />
            ))}
            <button
              type="button"
              onClick={() => setRecommending(true)}
              className="flex items-center gap-3 rounded-xl bg-surface p-4 text-left"
            >
              <Tile>
                <Plus size={20} strokeWidth={1.9} />
              </Tile>
              <span className="min-w-0 flex-1">
                <span className="type-body-strong block text-text">
                  {t.services.recommendTitle}
                </span>
                <span className="type-caption block text-text-muted">{t.services.localEmpty}</span>
              </span>
            </button>
          </div>
        </>
      )}

      {recommending && (
        <RecommendSheet
          buildingId={buildingId}
          category={category}
          onClose={() => setRecommending(false)}
        />
      )}
      {open && (
        <ProviderSheet
          buildingId={buildingId}
          provider={list.data?.find((p) => p.id === open.id) ?? open}
          onClose={() => setOpen(null)}
        />
      )}
    </AppLayout>
  );
}

/** A firm from Google Maps, opened: what it does, hours, reviews, and ways to reach it. */
export function PlaceScreen() {
  const { buildingId = '', category = '', placeId = '' } = useParams();
  const navigate = useNavigate();
  const place = useQuery({
    queryKey: [...servicesKey(buildingId), 'place', placeId],
    queryFn: () => fetchPlaceDetails(buildingId, placeId),
    staleTime: 10 * 60_000,
    retry: false,
  });
  const data = place.data;
  return (
    <AppLayout
      leading={
        <BackButton onClick={() => navigate(`/buildings/${buildingId}/services/${category}`)} />
      }
      title={data?.name || t.services.title}
    >
      {place.isPending && <p className="type-body text-text-muted">{t.common.loading}</p>}
      {place.isError && <FormMessage kind="error">{errorMessage(place.error)}</FormMessage>}
      {data?.status === 'OFF' && <Note>{t.services.googleOff}</Note>}
      {data?.status === 'LIMIT' && <Note>{t.services.googleLimit}</Note>}
      {data?.status === 'ERROR' && <FormMessage kind="error">{t.services.googleError}</FormMessage>}
      {data && data.name && <PlaceDetailsView place={data} />}
    </AppLayout>
  );
}

function PlaceDetailsView({ place }: { place: PlaceDetails }) {
  return (
    <div className="flex flex-col gap-4">
      {place.status === 'SAMPLE' && <Note>{t.services.googleSample}</Note>}
      <section className="rounded-xl bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          {place.kind && <p className="type-caption-strong text-action">{place.kind}</p>}
          {place.rating !== null && <Stars rating={place.rating} count={place.ratingCount} />}
        </div>
        {place.summary && <p className="type-body mt-2 text-text">{place.summary}</p>}
        {place.address && (
          <p className="type-body mt-3 flex items-start gap-2 text-text">
            <MapPin
              size={18}
              strokeWidth={1.8}
              className="mt-0.5 shrink-0 text-text-muted"
              aria-hidden="true"
            />
            {place.address}
          </p>
        )}
        {place.phone && (
          <p className="type-body mt-2 flex items-center gap-2 text-text">
            <Phone
              size={18}
              strokeWidth={1.8}
              className="shrink-0 text-text-muted"
              aria-hidden="true"
            />
            {place.phone}
          </p>
        )}
        <Actions phone={place.phone} website={place.website} maps={place.mapsUrl} />
      </section>

      {place.hours.length > 0 && (
        <section className="rounded-xl bg-surface p-4">
          <h2 className="type-body-strong flex items-center gap-2 text-text">
            <Clock size={18} strokeWidth={1.8} aria-hidden="true" />
            {t.services.hours}
            {place.openNow !== null && (
              <span
                className={`type-caption-strong ml-auto rounded-pill px-2.5 py-0.5 ${
                  place.openNow ? 'bg-success-bg text-success' : 'bg-danger-bg text-danger'
                }`}
              >
                {place.openNow ? t.services.openNow : t.services.closedNow}
              </span>
            )}
          </h2>
          <ul className="type-caption mt-2 flex flex-col gap-1 text-text">
            {place.hours.map((line) => (
              <li key={line} className="first-letter:uppercase">
                {line}
              </li>
            ))}
          </ul>
        </section>
      )}

      {place.reviews.length > 0 && (
        <section className="rounded-xl bg-surface p-4">
          <h2 className="type-body-strong text-text">{t.services.googleReviews}</h2>
          <ul className="mt-2 flex flex-col divide-y divide-border">
            {place.reviews.map((review, i) => (
              <li key={i} className="py-3">
                <p className="type-caption-strong flex flex-wrap items-center gap-x-2 text-text">
                  <span className="inline-flex items-center gap-1">
                    <Star
                      size={13}
                      strokeWidth={1.8}
                      className="fill-warning text-warning"
                      aria-hidden="true"
                    />
                    {review.rating}
                  </span>
                  {review.authorUrl ? (
                    <a
                      href={review.authorUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-action"
                    >
                      {review.authorName}
                    </a>
                  ) : (
                    <span>{review.authorName}</span>
                  )}
                  {review.when && (
                    <span className="type-caption text-text-muted">{review.when}</span>
                  )}
                </p>
                {review.text && <p className="type-body mt-1 text-text">{review.text}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="type-caption px-1 text-text-muted">{t.services.googleNote}</p>
    </div>
  );
}

function ProviderCard({ provider, onOpen }: { provider: Provider; onOpen: () => void }) {
  return (
    <article className="rounded-xl bg-surface p-4">
      <button type="button" onClick={onOpen} className="block w-full text-left">
        <div className="flex items-start justify-between gap-3">
          <h3 className="type-body-strong text-text">{provider.name}</h3>
          {provider.rating !== null && (
            <Stars rating={provider.rating} count={provider.ratingCount} />
          )}
        </div>
        <p className="type-caption mt-1 text-text-muted">
          {provider.fromMyBuilding ? t.services.fromMyBuilding : t.services.fromNeighbours}
        </p>
        {provider.description && <p className="type-body mt-2 text-text">{provider.description}</p>}
      </button>
      <Actions phone={provider.phone} website={null} />
    </article>
  );
}

function GoogleList({
  result,
  onOpen,
}: {
  result: { status: string; places: GooglePlace[] };
  onOpen: (place: GooglePlace) => void;
}) {
  if (result.status === 'OFF') return <Note>{t.services.googleOff}</Note>;
  if (result.status === 'LIMIT') return <Note>{t.services.googleLimit}</Note>;
  if (result.status === 'ERROR')
    return <FormMessage kind="error">{t.services.googleError}</FormMessage>;
  if (result.places.length === 0) return <Note>{t.services.googleEmpty}</Note>;
  return (
    <>
      {result.status === 'SAMPLE' && <Note>{t.services.googleSample}</Note>}
      <div className="flex flex-col gap-3">
        {result.places.map((place) => (
          <article key={place.id} className="rounded-xl bg-surface p-4">
            <button
              type="button"
              onClick={() => onOpen(place)}
              className="flex w-full items-start gap-3 text-left"
            >
              <span className="min-w-0 flex-1">
                <span className="flex items-start justify-between gap-3">
                  <span className="type-body-strong text-text">{place.name}</span>
                  {place.rating !== null && (
                    <Stars rating={place.rating} count={place.ratingCount} />
                  )}
                </span>
                {place.address && (
                  <span className="type-caption mt-1 block text-text-muted">{place.address}</span>
                )}
              </span>
              <ChevronRight
                size={20}
                strokeWidth={2}
                className="mt-0.5 shrink-0 text-action"
                aria-hidden="true"
              />
            </button>
            <Actions phone={place.phone} website={null} />
          </article>
        ))}
      </div>
      <p className="type-caption mt-3 px-1 text-text-muted">{t.services.googleNote}</p>
    </>
  );
}

function Actions({
  phone,
  website,
  maps,
}: {
  phone: string | null;
  website: string | null;
  maps?: string | null;
}) {
  if (!phone && !website && !maps) return null;
  const pill = 'type-caption-strong inline-flex h-9 items-center gap-1.5 rounded-pill px-4';
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {phone && (
        <a
          href={`tel:${phone.replace(/\s/g, '')}`}
          className={`${pill} bg-action text-action-text`}
        >
          <Phone size={15} strokeWidth={2} aria-hidden="true" />
          {t.services.call}
        </a>
      )}
      {website && (
        <a
          href={website}
          target="_blank"
          rel="noreferrer"
          className={`${pill} bg-action-soft text-action`}
        >
          <Globe size={15} strokeWidth={2} aria-hidden="true" />
          {t.services.website}
        </a>
      )}
      {maps && (
        <a
          href={maps}
          target="_blank"
          rel="noreferrer"
          className={`${pill} bg-action-soft text-action`}
        >
          <ExternalLink size={15} strokeWidth={2} aria-hidden="true" />
          {t.services.openMaps}
        </a>
      )}
    </div>
  );
}

function Stars({ rating, count }: { rating: number; count: number }) {
  return (
    <span className="type-caption-strong inline-flex shrink-0 items-center gap-1 text-text">
      <Star size={15} strokeWidth={1.8} className="fill-warning text-warning" aria-hidden="true" />
      {rating.toLocaleString(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
      <span className="type-caption text-text-muted">({t.services.ratings(count)})</span>
    </span>
  );
}

function StarPicker({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  return (
    <div role="radiogroup" aria-label={t.services.rate} className="flex gap-1.5">
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          aria-label={t.services.stars(n)}
          onClick={() => onChange(n)}
          className="flex size-10 items-center justify-center rounded-pill bg-action-soft"
        >
          <Star
            size={22}
            strokeWidth={1.8}
            className={n <= value ? 'fill-warning text-warning' : 'text-text-muted'}
            aria-hidden="true"
          />
        </button>
      ))}
    </div>
  );
}

function RecommendSheet({
  buildingId,
  category,
  onClose,
}: {
  buildingId: string;
  category: Category;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [note, setNote] = useState('');
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const save = useMutation({
    mutationFn: () => recommend(buildingId, category, { name, phone, note, rating, comment }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: servicesKey(buildingId) });
      onClose();
    },
  });
  const ready = name.trim().length >= 2 && phone.trim().length >= 3 && rating > 0;
  return (
    <BottomSheet label={t.services.recommendTitle} onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
        className="flex max-h-[75dvh] flex-col gap-4 overflow-y-auto pb-1"
      >
        <h2 className="type-title-3 text-text">{t.services.recommendTitle}</h2>
        <p className="type-caption text-text-muted">{t.services.recommendHint}</p>
        <TextField
          label={t.services.name}
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={100}
          onCard
          required
        />
        <TextField
          label={t.services.phone}
          type="tel"
          inputMode="tel"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          maxLength={32}
          onCard
          required
        />
        <TextField
          label={t.services.note}
          placeholder={t.services.notePlaceholder}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={300}
          onCard
        />
        <div>
          <p className="type-caption-strong mb-2 text-text">{t.services.yourReview}</p>
          <StarPicker value={rating} onChange={setRating} />
        </div>
        <TextField
          label={t.services.comment}
          placeholder={t.services.commentPlaceholder}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          maxLength={500}
          onCard
        />
        {save.isError && <FormMessage kind="error">{fieldErrorMessage(save.error)}</FormMessage>}
        <button
          type="submit"
          disabled={!ready || save.isPending}
          className="type-body-strong h-12 shrink-0 rounded-pill bg-action text-action-text disabled:opacity-60"
        >
          {t.services.send}
        </button>
      </form>
    </BottomSheet>
  );
}

/** A provider opened: its ratings, mine to give or change, and removing what I put up. */
function ProviderSheet({
  buildingId,
  provider,
  onClose,
}: {
  buildingId: string;
  provider: Provider;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const mine = provider.reviews.find((r) => r.mine);
  const [rating, setRating] = useState(mine?.rating ?? 0);
  const [comment, setComment] = useState(mine?.comment ?? '');
  const [confirming, setConfirming] = useState(false);
  const refresh = () => queryClient.invalidateQueries({ queryKey: servicesKey(buildingId) });
  const save = useMutation({
    mutationFn: () => reviewProvider(buildingId, provider.id, { rating, comment }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: () => removeProvider(provider.id),
    onSuccess: () => {
      refresh();
      onClose();
    },
  });
  return (
    <BottomSheet label={provider.name} onClose={onClose}>
      <div className="flex max-h-[75dvh] flex-col gap-4 overflow-y-auto pb-1">
        <div>
          <h2 className="type-title-3 text-text">{provider.name}</h2>
          <p className="type-caption text-text-muted">
            {provider.phone}
            {provider.description ? ` · ${provider.description}` : ''}
          </p>
        </div>
        {provider.reviews.length > 0 && (
          <div>
            <p className="type-caption-strong mb-2 text-text">{t.services.reviews}</p>
            <ul className="flex flex-col gap-2">
              {provider.reviews.map((review, i) => (
                <li key={i} className="rounded-lg bg-action-soft/50 px-3 py-2">
                  <p className="type-caption-strong flex items-center gap-1 text-text">
                    <Star
                      size={13}
                      strokeWidth={1.8}
                      className="fill-warning text-warning"
                      aria-hidden="true"
                    />
                    {review.rating} · {review.authorName}
                  </p>
                  {review.comment && <p className="type-caption text-text">{review.comment}</p>}
                </li>
              ))}
            </ul>
          </div>
        )}
        <div>
          <p className="type-caption-strong mb-2 text-text">{t.services.yourReview}</p>
          <StarPicker value={rating} onChange={setRating} />
        </div>
        <TextField
          label={t.services.comment}
          placeholder={t.services.commentPlaceholder}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          maxLength={500}
          onCard
        />
        {(save.isError || remove.isError) && (
          <FormMessage kind="error">
            {fieldErrorMessage(save.isError ? save.error : remove.error)}
          </FormMessage>
        )}
        <button
          type="button"
          disabled={rating === 0 || save.isPending}
          onClick={() => save.mutate()}
          className="type-body-strong h-12 shrink-0 rounded-pill bg-action text-action-text disabled:opacity-60"
        >
          {t.services.saveReview}
        </button>
        {provider.canRemove && (
          <button
            type="button"
            onClick={() => setConfirming(true)}
            className="type-body-strong flex h-12 shrink-0 items-center justify-center gap-2 rounded-pill bg-danger-bg text-danger"
          >
            <Trash2 size={18} strokeWidth={1.8} aria-hidden="true" />
            {t.services.remove}
          </button>
        )}
        {confirming && (
          <ConfirmDialog
            title={t.services.removeTitle}
            text={t.services.removeText}
            confirm={t.services.remove}
            busy={remove.isPending}
            onConfirm={() => remove.mutate()}
            onCancel={() => setConfirming(false)}
          />
        )}
      </div>
    </BottomSheet>
  );
}

// ── building blocks ──

export function RegionSelect({
  label,
  value,
  regions,
  onChange,
}: {
  label: string;
  value: string;
  regions: { code: string; name: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="flex flex-col gap-2">
      <span className="type-label text-text">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="type-input h-(--control-height) rounded-md border border-border-strong bg-surface px-4 text-text"
      >
        <option value="" disabled>
          {t.create.regionPick}
        </option>
        {regions.map((r) => (
          <option key={r.code} value={r.code}>
            {r.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function SectionTitle({ children }: { children: ReactNode }) {
  return (
    <h2 className="type-caption-strong mt-6 mb-2 px-1 text-text-muted first:mt-0">{children}</h2>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="type-caption mb-3 px-1 text-text-muted">{children}</p>;
}

function Card({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-border rounded-xl bg-surface px-4">{children}</ul>;
}

function Tile({ children }: { children: ReactNode }) {
  return (
    <span
      className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-action-soft text-action"
      aria-hidden="true"
    >
      {children}
    </span>
  );
}
