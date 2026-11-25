import { pct } from "../format.js";

// Each system is a point: how much it answers on its own (x) vs how many needed escalations it catches (y).
// The ideal is the top-right corner; the two trivial baselines sit at opposite corners.
const W = 560, H = 360, M = { l: 56, r: 24, t: 20, b: 52 };
const x = (v) => M.l + v * (W - M.l - M.r);
const y = (v) => H - M.b - v * (H - M.t - M.b);

const SHORT = { agent: "Agent", b2: "Same LLM, no extra layers", b1: "Classic ML", b0: "Never escalate", b0_always: "Always escalate" };

const LABEL_POS = {
  agent: { dx: 12, dy: -10, anchor: "start" },
  b2: { dx: 12, dy: 18, anchor: "start" },
  b1: { dx: -12, dy: -12, anchor: "end" },
  b0: { dx: -12, dy: -12, anchor: "end" },
  b0_always: { dx: 12, dy: 18, anchor: "start" },
};

export default function TradeoffChart({ systems }) {
  return (
    <figure>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-auto w-full"
        role="img"
        aria-label="Escalation recall against share of tweets answered automatically, for each system"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line x1={x(0)} x2={x(1)} y1={y(t)} y2={y(t)} stroke="var(--color-line)" strokeWidth="1" />
            <text x={M.l - 10} y={y(t) + 5} textAnchor="end" className="fill-slate font-cond text-[13px]">
              {pct(t)}
            </text>
            <text x={x(t)} y={H - M.b + 22} textAnchor="middle" className="fill-slate font-cond text-[13px]">
              {pct(t)}
            </text>
          </g>
        ))}
        <text x={x(0.5)} y={H - 8} textAnchor="middle" className="fill-ink text-[14px]">
          Tweets answered without a human
        </text>
        <text
          transform={`translate(16 ${y(0.5)}) rotate(-90)`}
          textAnchor="middle"
          className="fill-ink text-[14px]"
        >
          Needed escalations caught
        </text>

        {systems.map((s) => {
          const isAgent = s.key === "agent";
          const lp = LABEL_POS[s.key] || { dx: 10, dy: -10, anchor: "start" };
          const [lo, hi] = s.recall_ci || [];
          return (
            <g key={s.key}>
              {lo != null && hi != null && hi > lo && (
                <line
                  x1={x(s.auto)} x2={x(s.auto)} y1={y(lo)} y2={y(hi)}
                  stroke={isAgent ? "var(--color-human)" : "var(--color-slate)"}
                  strokeWidth={isAgent ? 3 : 1.5}
                  strokeLinecap="round"
                  opacity={isAgent ? 0.5 : 0.35}
                />
              )}
              <circle
                cx={x(s.auto)} cy={y(s.recall)} r={isAgent ? 8 : 5.5}
                fill={isAgent ? "var(--color-human)" : "var(--color-panel)"}
                stroke={isAgent ? "var(--color-ink)" : "var(--color-slate)"}
                strokeWidth={isAgent ? 2 : 1.5}
              />
              <text
                x={x(s.auto) + lp.dx} y={y(s.recall) + lp.dy} textAnchor={lp.anchor}
                className={isAgent ? "fill-ink font-cond text-[16px] font-semibold" : "fill-slate font-cond text-[14px]"}
              >
                {SHORT[s.key] || s.name}
                <tspan dx="6" className="fill-ink">{pct(s.recall)}</tspan>
              </text>
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-2 text-sm text-slate">
        200 hand-labelled test tweets, 74 of which needed a human. Vertical lines are 95% bootstrap intervals.
      </figcaption>
    </figure>
  );
}
