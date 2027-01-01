import { useQuery } from '@tanstack/react-query';
import { Printer, Share2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import { AppLayout } from '../../components/AppLayout';
import { Button } from '../../components/Button';
import { FormMessage } from '../../components/FormMessage';
import { Skeleton } from '../../components/Skeleton';
import { joinLink } from '../../config';
import { apiFile } from '../../lib/api-client';
import { errorMessage } from '../../lib/error-message';
import { t } from '../../strings';
import { shareOrCopy } from '../buildings/create/create-api';
import { openPdf } from '../community/meetings-api';
import { BackButton } from './HelpScreen';
import { fetchHome, homeKey } from './home-api';

/**
 * „Покани съседите“: the entrance's QR code, a sheet to print and hang by the door, and the link
 * to send. The code only finds the building; everyone still waits for approval.
 */
export function InviteNeighboursScreen() {
  const { buildingId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const home = useQuery({ queryKey: homeKey(buildingId), queryFn: () => fetchHome(buildingId) });
  const mine = home.data?.management?.entrances.filter((e) => e.managedByMe && e.joinCode) ?? [];
  const wanted = params.get('condominium');
  const entrance = mine.find((e) => e.condominiumId === wanted) ?? mine[0];
  const together = home.data?.managementMode === 'TOGETHER';
  const [notice, setNotice] = useState<string | null>(null);
  const [printError, setPrintError] = useState<unknown>(null);
  const [opening, setOpening] = useState(false);

  async function share() {
    const how = await shareOrCopy(
      t.create.shareText(home.data!.building.name, joinLink(entrance!.joinCode!)),
    );
    setNotice(how === 'copied' ? t.manage.codeCopied : null);
  }
  function print() {
    setPrintError(null);
    setOpening(true);
    openPdf(`/condominiums/${entrance!.condominiumId}/invite-poster.pdf`)
      .catch(setPrintError)
      .finally(() => setOpening(false));
  }

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}/manage`)} />}
      title={t.inviteNeighbours.title}
      description={t.inviteNeighbours.description}
    >
      {home.isPending && <Skeleton cards={1} shape="card" />}
      {home.isError && <FormMessage kind="error">{errorMessage(home.error)}</FormMessage>}
      {home.data && !entrance && <FormMessage kind="error">{errorMessage(null)}</FormMessage>}
      {home.data && entrance && (
        <div className="flex flex-col gap-3">
          <section className="flex flex-col items-center rounded-xl bg-surface p-6 text-center">
            <p className="type-title-3 text-text">{home.data.building.name}</p>
            {!together && (
              <p className="type-caption mt-0.5 text-text-muted">
                {t.create.entrance(entrance.name)}
              </p>
            )}
            <QrImage condominiumId={entrance.condominiumId} />
            <p className="type-caption mt-4 text-text-muted">{t.inviteNeighbours.code}</p>
            <p className="type-title-1 mt-0.5 tracking-widest text-action">{entrance.joinCode}</p>
          </section>
          <Button onClick={print} loading={opening}>
            <span className="flex items-center justify-center gap-2">
              <Printer size={20} strokeWidth={1.8} aria-hidden="true" />
              {t.inviteNeighbours.print}
            </span>
          </Button>
          <Button variant="secondary" onClick={share}>
            <span className="flex items-center justify-center gap-2">
              <Share2 size={20} strokeWidth={1.8} aria-hidden="true" />
              {t.inviteNeighbours.share}
            </span>
          </Button>
          {notice && <FormMessage kind="success">{notice}</FormMessage>}
          {printError ? <FormMessage kind="error">{errorMessage(printError)}</FormMessage> : null}
          <p className="type-caption px-1 text-text-muted">{t.inviteNeighbours.note}</p>
        </div>
      )}
    </AppLayout>
  );
}

/** Drawn by the server, so the screen and the printed sheet always carry the same code. */
function QrImage({ condominiumId }: { condominiumId: string }) {
  const qr = useQuery({
    queryKey: ['invite-qr', condominiumId],
    queryFn: () => apiFile(`/condominiums/${condominiumId}/invite-qr.svg`),
  });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!qr.data) return;
    const next = URL.createObjectURL(qr.data);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [qr.data]);
  if (qr.isError) {
    return (
      <div className="mt-4">
        <FormMessage kind="error">{errorMessage(qr.error)}</FormMessage>
      </div>
    );
  }
  // White in the dark theme too: phone cameras need dark squares on a light ground.
  return (
    <div className="mt-4 size-60 rounded-lg bg-white p-3">
      {url && <img src={url} alt={t.inviteNeighbours.qrAlt} className="size-full" />}
    </div>
  );
}
