import { ChevronRight } from 'lucide-react';
import { ReactNode, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { ArrowLeft } from 'lucide-react';
import { AppLayout } from '../../components/AppLayout';
import { RoundButton } from '../../components/RoundButton';
import { t } from '../../strings/bg';

/** "Помощ" from the "Още" menu (Figma 724:7665). Answers open in place. */
export function HelpScreen() {
  const { buildingId = '' } = useParams();
  const navigate = useNavigate();
  const [open, setOpen] = useState<number | null>(null);

  return (
    <AppLayout
      leading={<BackButton onClick={() => navigate(`/buildings/${buildingId}`)} />}
      title={t.help.title}
      description={t.help.description}
    >
      <Group title={t.help.faq}>
        {t.help.questions.map((item, index) => (
          <li key={item.q}>
            <button
              type="button"
              aria-expanded={open === index}
              onClick={() => setOpen(open === index ? null : index)}
              className="flex w-full items-center gap-3 py-4 text-left"
            >
              <span className="type-body min-w-0 flex-1 text-text">{item.q}</span>
              <ChevronRight
                size={18}
                strokeWidth={2}
                aria-hidden="true"
                className={`shrink-0 text-text-muted transition-transform ${open === index ? 'rotate-90' : ''}`}
              />
            </button>
            {open === index && <p className="type-body -mt-1 pb-4 text-text-muted">{item.a}</p>}
          </li>
        ))}
      </Group>

      <Group title={t.help.other}>
        <li>
          <Link to="/terms" className="flex items-center gap-3 py-4">
            <span className="type-body min-w-0 flex-1 text-text">{t.help.terms}</span>
            <ChevronRight
              size={18}
              strokeWidth={2}
              className="text-text-muted"
              aria-hidden="true"
            />
          </Link>
        </li>
        <li className="flex items-center gap-3 py-4">
          <span className="type-body flex-1 text-text">{t.help.version}</span>
          <span className="type-caption text-text-muted">{__APP_VERSION__}</span>
        </li>
      </Group>
    </AppLayout>
  );
}

export function BackButton({ onClick }: { onClick: () => void }) {
  return (
    <RoundButton label={t.common.back} onClick={onClick}>
      <ArrowLeft size={22} strokeWidth={2} />
    </RoundButton>
  );
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-5">
      <h2 className="type-caption-strong mb-2 px-1 text-text-muted">{title}</h2>
      <ul className="divide-y divide-border rounded-xl bg-surface px-4">{children}</ul>
    </section>
  );
}
