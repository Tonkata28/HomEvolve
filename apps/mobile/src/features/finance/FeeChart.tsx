import { useId, useMemo, useState } from 'react';
import { t } from '../../strings';
import { euro, monthName } from './finance-api';

/**
 * "Месечни такси" (Figma 841:1522): what the apartment was charged each month, the last six
 * months. One series, so no legend: the title names it. The newest month is selected; touching
 * or pointing at another month moves the selection (value bubble, dashed line, month pill).
 * A hidden table gives the same numbers to screen readers.
 *
 * Drawn as plain SVG in the design's own coordinates (340 × 100), scaled to the card's width.
 */

interface Month {
  period: string; // "2026-11-01"
  chargedCents: number;
}

const W = 340;
const H = 100;
const LEFT = 30; // room for the y labels
const RIGHT = 20; // room for the last point and its bubble
const TOP = 20;
const BOTTOM = 78; // the month labels sit below

const short = (iso: string) => {
  const name = monthName(iso, true);
  return name.length > 4 ? name.slice(0, 3) : name;
};

export function FeeChart({ history: all, unitLabel }: { history: Month[]; unitLabel: string }) {
  // Months before the first charge are left out: a new building would otherwise show a fake
  // drop from zero. With fewer than two months there is no line to draw.
  const history = useMemo(() => {
    const first = all.findIndex((m) => m.chargedCents > 0);
    return first === -1 ? [] : all.slice(first);
  }, [all]);
  const gradient = useId();
  const [picked, setPicked] = useState<number | null>(null);
  const last = history.length - 1;
  const active = picked ?? last;

  const scale = useMemo(() => {
    const values = history.map((m) => m.chargedCents / 100);
    // A round range around the values, so the three labels are tidy (30 / 40 / 50 €).
    const max = Math.max(10, Math.ceil((Math.max(...values) + 1) / 10) * 10);
    const min = Math.max(0, Math.floor((Math.min(...values) - 1) / 10) * 10);
    const span = max - min || 10;
    const x = (i: number) => LEFT + (i * (W - LEFT - RIGHT)) / Math.max(1, history.length - 1);
    const y = (euros: number) => TOP + ((max - euros) / span) * (BOTTOM - TOP);
    return { max, min, mid: (max + min) / 2, x, y };
  }, [history]);

  if (history.length < 2) return null;
  const points = history.map((m, i) => [scale.x(i), scale.y(m.chargedCents / 100)] as const);
  const line = points.map(([x, y], i) => `${i ? 'L' : 'M'}${x},${y}`).join(' ');
  const area = `${line} L${points[last]![0]},${BOTTOM} L${points[0]![0]},${BOTTOM} Z`;
  const now = history[last]!.chargedCents;
  const before = history[last - 1]!.chargedCents;
  const change = before ? Math.round(((now - before) / before) * 100) : 0;
  const arrow = change > 0 ? '↗' : change < 0 ? '↘' : '→';
  const [ax, ay] = points[active]!;
  const bubble = `${Math.round(history[active]!.chargedCents / 100)} €`;

  return (
    <section className="rounded-xl bg-surface px-[18px] pt-3.5 pb-3">
      <h2 className="text-[16px] leading-[19px] font-semibold text-action">
        {t.finance.chartTitle}
      </h2>
      <p className="mt-0.5 text-[11px] leading-[14px] text-text-muted">
        {t.finance.chartPeriod(
          monthName(history[0]!.period, true),
          monthName(history[last]!.period),
          history[last]!.period.slice(0, 4),
          unitLabel.split(' · ')[0]!,
        )}
      </p>
      <div className="mt-1.5 flex items-center justify-between">
        <p className="text-[30px] leading-9 font-semibold text-action">{euro(now)}</p>
        {before > 0 && (
          <span className="rounded-pill bg-action-soft px-4 py-[7px] text-[11px] leading-[14px] font-medium text-action">
            {arrow}{' '}
            {t.finance.chartChange(
              Math.abs(change),
              short(history[last - 1]!.period).toLowerCase(),
            )}
          </span>
        )}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H + 4}`}
        className="mt-1.5 w-full touch-none overflow-visible select-none"
        role="img"
        aria-label={t.finance.chartTitle}
        onPointerLeave={() => setPicked(null)}
        onPointerMove={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          const x = ((event.clientX - box.left) / box.width) * W;
          let nearest = 0;
          points.forEach(([px], i) => {
            if (Math.abs(px - x) < Math.abs(points[nearest]![0] - x)) nearest = i;
          });
          setPicked(nearest);
        }}
      >
        <defs>
          <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#41B3FB" stopOpacity="0.25" />
            <stop offset="1" stopColor="#41B3FB" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {/* Recessive guides: three dashed lines at the labelled values. */}
        {[scale.max, scale.mid, scale.min].map((value) => (
          <g key={value}>
            <line
              x1={LEFT}
              x2={W - RIGHT}
              y1={scale.y(value)}
              y2={scale.y(value)}
              stroke="var(--color-border-strong)"
              strokeDasharray="3 4"
            />
            <text x={0} y={scale.y(value) + 3} fontSize="10" fill="var(--color-text-muted)">
              {Math.round(value)} €
            </text>
          </g>
        ))}
        <path d={area} fill={`url(#${gradient})`} />
        <path
          d={line}
          fill="none"
          stroke="var(--color-action)"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <line
          x1={ax}
          x2={ax}
          y1={ay + 6}
          y2={BOTTOM}
          stroke="var(--color-action)"
          strokeOpacity="0.32"
          strokeDasharray="3 3"
        />
        <circle cx={ax} cy={ay} r="7" fill="var(--color-action)" fillOpacity="0.12" />
        <circle
          cx={ax}
          cy={ay}
          r="4.5"
          fill="var(--color-action)"
          stroke="var(--color-surface)"
          strokeWidth="2"
        />
        <g
          transform={`translate(${Math.min(Math.max(ax - 26, 0), W - 53)}, ${Math.max(ay - 26, -2)})`}
        >
          <rect width="53" height="21" rx="8" fill="var(--color-action)" />
          <text
            x="26.5"
            y="14.5"
            textAnchor="middle"
            fontSize="12"
            fontWeight="600"
            fill="var(--color-action-text)"
          >
            {bubble}
          </text>
        </g>
        {history.map((m, i) => (
          <g key={m.period}>
            {i === active && (
              <rect
                x={points[i]![0] - 20}
                y={H - 17}
                width="41"
                height="20"
                rx="10"
                fill="var(--color-action-soft)"
              />
            )}
            <text
              x={points[i]![0]}
              y={H - 3}
              textAnchor="middle"
              fontSize="11"
              fontWeight={i === active ? 600 : 400}
              fill={i === active ? 'var(--color-action)' : 'var(--color-text-muted)'}
            >
              {short(m.period)}
            </text>
          </g>
        ))}
      </svg>

      <table className="sr-only">
        <caption>{t.finance.chartTitle}</caption>
        <tbody>
          {history.map((m) => (
            <tr key={m.period}>
              <th scope="row">{monthName(m.period, true)}</th>
              <td>{euro(m.chargedCents)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
