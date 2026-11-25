import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api } from "../api.js";
import Bars from "../components/Bars.jsx";
import site from "../data/site.json";
import { intentLabel, pct, reasonLabel } from "../format.js";

function Figure({ value, label, note }) {
  return (
    <div className="border-l-2 border-line pl-4">
      <p className="font-cond text-4xl font-semibold leading-none">{value}</p>
      <p className="mt-2 text-base">{label}</p>
      {note && <p className="mt-1 text-sm text-slate">{note}</p>}
    </div>
  );
}

export default function Dashboard() {
  const [s, setS] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    api.stats().then(setS).catch((e) => setError(e.message));
  }, []);
  if (error) return <p className="text-human">{error}</p>;
  if (!s) return <p className="text-slate">Loading…</p>;
  if (s.total === 0)
    return (
      <p className="text-base">
        No tickets yet. Add one in the <Link to="/app" className="underline underline-offset-4">inbox</Link>.
      </p>
    );

  const evalAgent = site.systems.find((x) => x.key === "agent");
  const reasonRows = Object.entries(s.by_reason).map(([k, v]) => ({ label: reasonLabel(k), value: v / s.escalated }));
  const intentRows = Object.entries(s.by_intent)
    .slice(0, 6)
    .map(([k, v]) => ({ label: intentLabel(k), value: v / s.total }));

  return (
    <div className="space-y-12">
      <section aria-labelledby="dash-title">
        <h1 id="dash-title" className="font-cond text-3xl font-semibold">
          Your inbox at a glance
        </h1>
        <div className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          <Figure value={s.total} label="Tickets triaged" note={`${s.open} waiting for a human`} />
          <Figure
            value={pct(s.auto_rate)}
            label="Answered automatically"
            note={`On the 200-tweet test set: ${pct(evalAgent.auto)}`}
          />
          <Figure value={s.resolved} label="Resolved by a person" note={`${s.reviewed} ${s.reviewed === 1 ? "ticket" : "tickets"} reviewed so far`} />
          <Figure
            value={s.override_rate == null ? "–" : pct(s.override_rate)}
            label="Human override rate"
            note={
              s.reviewed
                ? `${s.overrides} of ${s.reviewed} reviewed tickets where you disagreed with the agent's routing`
                : "Review a few tickets to see how often you disagree with the agent"
            }
          />
        </div>
      </section>

      <div className="grid gap-12 lg:grid-cols-2">
        <section aria-labelledby="reasons-title">
          <h2 id="reasons-title" className="font-cond text-xl font-semibold">
            Why tickets went to a human
          </h2>
          <p className="mt-1 text-sm text-slate">Share of the {s.escalated} escalated tickets, by the reason the agent gave.</p>
          <div className="mt-4">
            <Bars rows={reasonRows} tone="human" />
          </div>
        </section>
        <section aria-labelledby="intents-title">
          <h2 id="intents-title" className="font-cond text-xl font-semibold">
            What customers needed
          </h2>
          <p className="mt-1 text-sm text-slate">Share of all tickets, by the need the agent identified.</p>
          <div className="mt-4">
            <Bars rows={intentRows} tone="auto" />
          </div>
        </section>
      </div>

      <section className="max-w-[70ch] border-t border-line pt-6 text-base leading-relaxed text-slate">
        <p>
          The override rate is the number to watch before letting an agent like this reply on its own. In the offline
          evaluation, the agent caught {pct(evalAgent.recall)} of tweets that needed a person, but about half its
          hand-offs weren't needed. Every “didn't need a human” or “should have come to a human” you record here is
          the same kind of evidence, collected in use. Full results are on the{" "}
          <Link to="/evaluation" className="text-ink underline underline-offset-4">
            evaluation page
          </Link>
          .
        </p>
      </section>
    </div>
  );
}
