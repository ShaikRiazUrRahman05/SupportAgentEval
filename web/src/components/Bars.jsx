import { pct } from "../format.js";

// Horizontal bars with optional interval whiskers. `rows`: [{label, value, ci?, strong?}]
export default function Bars({ rows, caption, tone = "ink" }) {
  const highlight = rows.some((r) => r.strong); // with no highlighted row, every bar takes the tone
  return (
    <figure>
      <dl className="space-y-3">
        {rows.map((r) => (
          <div key={r.label} className="grid grid-cols-[minmax(7rem,11rem)_1fr_4rem] items-center gap-3">
            <dt className={`text-base ${r.strong ? "font-semibold" : highlight ? "text-slate" : ""}`}>{r.label}</dt>
            <dd className="relative h-6 rounded-sm bg-white" aria-hidden="true">
              <span
                className="absolute inset-y-0 left-0 rounded-sm"
                style={{
                  width: `${100 * r.value}%`,
                  background: r.strong || !highlight ? `var(--color-${tone})` : "var(--color-line)",
                }}
              />
              {r.ci && (
                <span
                  className="absolute top-1/2 h-px bg-ink"
                  style={{ left: `${100 * r.ci[0]}%`, width: `${100 * (r.ci[1] - r.ci[0])}%` }}
                />
              )}
            </dd>
            <dd className="text-right font-cond text-lg font-semibold">{pct(r.value, r.digits || 0)}</dd>
          </div>
        ))}
      </dl>
      {caption && <figcaption className="mt-3 text-sm text-slate">{caption}</figcaption>}
    </figure>
  );
}
