import { ArrowLeft } from 'lucide-react';
import { ReactNode } from 'react';
import { t } from '../strings/bg';
import { Button } from './Button';
import { PhotoBand } from './PhotoBand';
import { RoundButton } from './RoundButton';

interface StepLayoutProps {
  step: number;
  total: number;
  title: string;
  description?: string;
  onBack: () => void;
  /** Label of the main button at the bottom ("Продължи"). */
  action: string;
  onAction: () => void;
  loading?: boolean;
  children: ReactNode;
}

/** One step of a wizard: back, "Стъпка N от M" with a segmented bar, title, content, button (Figma 714:3691). */
export function StepLayout({ step, total, title, description, onBack, action, onAction, loading, children }: StepLayoutProps) {
  return (
    <div className="app-column flex flex-col">
      <PhotoBand />
      <main className="relative flex flex-1 flex-col px-6 pt-[max(56px,calc(env(safe-area-inset-top)+24px))] pb-[max(32px,calc(env(safe-area-inset-bottom)+16px))]">
        <RoundButton label={t.common.back} size="regular" onClick={onBack}>
          <ArrowLeft size={22} strokeWidth={2} />
        </RoundButton>

        <p className="type-caption-strong mt-6 text-action">{t.create.step(step, total)}</p>
        <div className="mt-2 flex gap-1.5" aria-hidden="true">
          {Array.from({ length: total }, (_, i) => (
            <span key={i} className={`h-1.5 flex-1 rounded-pill ${i < step ? 'bg-action' : 'bg-border-strong'}`} />
          ))}
        </div>

        <h1 className="type-title-1 mt-5 text-text">{title}</h1>
        {description && <p className="type-body mt-2 text-text-muted">{description}</p>}

        <form
          noValidate
          className="mt-5 flex flex-1 flex-col"
          onSubmit={(event) => {
            event.preventDefault();
            onAction();
          }}
        >
          <div className="flex-1">{children}</div>
          <Button type="submit" className="mt-8" loading={loading}>
            {action}
          </Button>
        </form>
      </main>
    </div>
  );
}
