import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api.js";
import { intentLabel, reasonLabel } from "../format.js";

const FILTERS = [
  { key: "needs_human", label: "Needs a human" },
  { key: "auto_answered", label: "Answered automatically" },
  { key: "resolved", label: "Resolved" },
  { key: "", label: "All" },
];

const STATUS = {
  needs_human: { label: "Needs a human", dot: "bg-human", text: "text-human" },
  auto_answered: { label: "Answered automatically", dot: "bg-auto", text: "text-auto" },
  resolved: { label: "Resolved", dot: "bg-slate", text: "text-slate" },
};

const LAYER = { 1: "policy rule", 2: "model's policy call", 3: "safety gate" };

function timeAgo(iso) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

function Composer({ onCreated }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    if (text.trim().length < 3) return;
    setBusy(true);
    setError(null);
    try {
      const t = await api.createTicket(text.trim());
      setText("");
      onCreated(t);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="rounded-lg border border-line bg-panel p-3">
      <label htmlFor="new-ticket" className="text-sm font-medium">
        New customer tweet
      </label>
      <textarea
        id="new-ticket"
        rows={2}
        maxLength={600}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && (e.metaKey || e.ctrlKey) && submit(e)}
        placeholder="@AmazonHelp my parcel says delivered but…"
        className="mt-1 w-full resize-y rounded-md border border-line bg-white px-3 py-2 text-base focus:border-ink focus:outline-none"
      />
      <div className="mt-2 flex items-center justify-between gap-3">
        <span className="text-sm text-slate">{busy ? "The agent is reading it…" : "Triaged by the agent in a few seconds."}</span>
        <button
          type="submit"
          disabled={busy || text.trim().length < 3}
          className="shrink-0 rounded-md bg-ink px-4 py-2 font-cond text-base font-semibold text-white disabled:opacity-40"
        >
          {busy ? "Triaging…" : "Triage it"}
        </button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-human">{error}</p>}
    </form>
  );
}

function TicketRow({ t, active }) {
  const st = STATUS[t.status];
  return (
    <li>
      <Link
        to={`/app/tickets/${t.id}`}
        aria-current={active ? "true" : undefined}
        className={`block border-l-4 px-3 py-3 ${active ? "border-ink bg-white" : "border-transparent hover:bg-white/70"}`}
      >
        <div className="flex items-center gap-2 text-sm">
          <span className={`h-2 w-2 shrink-0 rounded-full ${st.dot}`} aria-hidden="true" />
          <span className={st.text}>{st.label}</span>
          {t.ai_route === "escalate" && <span className="text-slate">({reasonLabel(t.ai_reason)})</span>}
          <span className="ml-auto shrink-0 text-slate">{timeAgo(t.created_at)}</span>
        </div>
        <p className="mt-1 line-clamp-2 text-base leading-snug">{t.text}</p>
        <p className="mt-1 text-sm text-slate">
          {intentLabel(t.intent)}
          {t.overridden && <span className="ml-2 text-human">You overrode the agent</span>}
        </p>
      </Link>
    </li>
  );
}

function Decision({ t }) {
  const esc = t.ai_route === "escalate";
  return (
    <div className={`rounded-lg border-l-4 px-4 py-3 ${esc ? "border-human bg-human-soft" : "border-auto bg-auto-soft"}`}>
      <p className="font-cond text-xl font-semibold">{esc ? "The agent handed this to a human" : "The agent answered this itself"}</p>
      <p className="mt-1 text-base">
        {esc ? (
          <>
            {t.ai_reason_text}. Flagged by the {LAYER[t.ai_layer] || "router"}.
          </>
        ) : (
          "None of the three layers asked for a human."
        )}
      </p>
      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-slate">Need</dt>
          <dd>{intentLabel(t.intent)}</dd>
        </div>
        <div>
          <dt className="text-slate">Confidence</dt>
          <dd>{t.confidence != null ? `${t.confidence} of 5` : "–"}</dd>
        </div>
        <div>
          <dt className="text-slate">Sentiment</dt>
          <dd>{t.sentiment != null ? (t.sentiment > 0 ? `+${t.sentiment}` : t.sentiment) : "–"} on −2…+2</dd>
        </div>
        <div>
          <dt className="text-slate">Triage time</dt>
          <dd>{t.source === "sample" ? "From the test run" : t.triage_ms ? `${(t.triage_ms / 1000).toFixed(1)} s` : "–"}</dd>
        </div>
      </dl>
      {t.rationale && <p className="mt-2 text-sm text-slate">Model's note: {t.rationale}</p>}
    </div>
  );
}

const ACTION_TEXT = {
  send_draft: "Sent the agent's draft",
  send_edited: "Sent an edited reply",
  not_needed_human: "Marked as not needing a human (override)",
  should_have_escalated: "Flagged: should have come to a human (override)",
  close: "Closed without replying",
};

function Detail({ id, onChanged }) {
  const [t, setT] = useState(null);
  const [error, setError] = useState(null);
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(null);

  useEffect(() => {
    let live = true;
    setT(null);
    setError(null);
    api
      .ticket(id)
      .then((d) => live && (setT(d), setReply(d.draft || "")))
      .catch((e) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [id]);

  async function act(kind, extra) {
    setBusy(kind);
    setError(null);
    try {
      const d = await api.act(t.id, kind, extra);
      setT(d);
      setReply(d.draft || "");
      onChanged();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  if (error && !t) return <p className="p-6 text-human">{error}</p>;
  if (!t) return <p className="p-6 text-slate">Loading the ticket…</p>;
  const edited = reply.trim() && reply.trim() !== (t.draft || "").trim();

  return (
    <article className="space-y-5 p-4 sm:p-6" aria-labelledby="ticket-title">
      <div>
        <h2 id="ticket-title" className="sr-only">
          Ticket {t.id}
        </h2>
        <p className="text-sm text-slate">
          Customer tweet{t.source === "sample" && ", from the 200-tweet test set"}, {timeAgo(t.created_at)}
        </p>
        <blockquote className="mt-1 text-xl leading-relaxed">“{t.text}”</blockquote>
      </div>

      <Decision t={t} />

      {t.status === "needs_human" && (
        <section aria-label="Your reply">
          <label htmlFor="reply" className="text-sm font-medium">
            Reply to send{t.draft && " (the agent's draft, edit it if needed)"}
          </label>
          <textarea
            id="reply"
            rows={4}
            maxLength={1000}
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-base focus:border-ink focus:outline-none"
          />
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={!!busy || !reply.trim()}
              onClick={() => (edited ? act("send_edited", { reply_text: reply }) : act("send_draft"))}
              className="rounded-md bg-ink px-4 py-2 font-cond text-base font-semibold text-white disabled:opacity-40"
            >
              {busy === "send_draft" || busy === "send_edited" ? "Sending…" : edited ? "Send edited reply" : "Send the draft"}
            </button>
            <button
              type="button"
              disabled={!!busy}
              onClick={() => act("not_needed_human", { reply_text: reply })}
              className="rounded-md border border-line px-4 py-2 text-base hover:border-ink disabled:opacity-40"
            >
              Send, and mark that it didn't need a human
            </button>
          </div>
          <p className="mt-2 text-sm text-slate">
            Marking it counts as an override of the agent. Overrides are tracked on the dashboard.
          </p>
        </section>
      )}

      {t.status === "auto_answered" && (
        <section aria-label="Reply that was sent">
          <p className="text-sm font-medium">Reply sent automatically</p>
          <blockquote className="mt-1 rounded-md border border-line bg-white px-3 py-2 text-base">{t.final_reply}</blockquote>
          <button
            type="button"
            disabled={!!busy}
            onClick={() => act("should_have_escalated")}
            className="mt-3 rounded-md border border-line px-4 py-2 text-base hover:border-ink disabled:opacity-40"
          >
            {busy ? "Saving…" : "This should have come to a human"}
          </button>
        </section>
      )}

      {t.status === "resolved" && t.final_reply && (
        <section aria-label="Final reply">
          <p className="text-sm font-medium">Final reply</p>
          <blockquote className="mt-1 rounded-md border border-line bg-white px-3 py-2 text-base">{t.final_reply}</blockquote>
        </section>
      )}

      {error && <p role="alert" className="text-sm text-human">{error}</p>}

      {t.actions.length > 0 && (
        <section aria-label="Activity">
          <p className="text-sm font-medium">Activity</p>
          <ol className="mt-1 space-y-1 text-sm text-slate">
            {t.actions.map((a) => (
              <li key={a.id}>
                {ACTION_TEXT[a.kind] || a.kind}, {timeAgo(a.created_at)}
              </li>
            ))}
          </ol>
        </section>
      )}
    </article>
  );
}

export default function Inbox() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [filter, setFilter] = useState("needs_human");
  const [q, setQ] = useState("");
  const [tickets, setTickets] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    api
      .tickets({ status: filter, q })
      .then(setTickets)
      .catch((e) => setError(e.message));
  }, [filter, q]);

  useEffect(() => {
    const h = setTimeout(load, q ? 250 : 0);
    return () => clearTimeout(h);
  }, [load, q]);

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className={`min-w-0 space-y-3 ${id ? "hidden lg:block" : ""}`}>
        <Composer
          onCreated={(t) => {
            setFilter("");
            navigate(`/app/tickets/${t.id}`);
            load();
          }}
        />
        <div className="flex flex-wrap gap-1" role="tablist" aria-label="Filter tickets">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              role="tab"
              aria-selected={filter === f.key}
              onClick={() => setFilter(f.key)}
              className={`rounded-full px-3 py-1 text-sm ${filter === f.key ? "bg-ink text-white" : "border border-line hover:border-ink"}`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <label className="block">
          <span className="sr-only">Search tickets</span>
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search tickets"
            className="w-full rounded-md border border-line bg-white px-3 py-1.5 text-base focus:border-ink focus:outline-none"
          />
        </label>
        {error && <p className="text-sm text-human">{error}</p>}
        {tickets && tickets.length === 0 && (
          <div className="rounded-lg border border-dashed border-line p-5 text-base">
            <p>No tickets here.</p>
            <button
              type="button"
              onClick={() => api.addSamples().then(() => (setFilter(""), load()))}
              className="mt-2 text-ink underline underline-offset-4"
            >
              Add sample tickets from the test set
            </button>
          </div>
        )}
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {(tickets || []).map((t) => (
            <TicketRow key={t.id} t={t} active={String(t.id) === id} />
          ))}
        </ul>
      </div>

      <div className={`min-w-0 rounded-lg border border-line bg-panel ${id ? "" : "hidden lg:block"}`}>
        {id ? (
          <>
            <Link to="/app" className="block px-4 pt-4 text-sm underline underline-offset-4 lg:hidden">
              Back to the inbox
            </Link>
            <Detail id={id} onChanged={load} />
          </>
        ) : (
          <div className="flex h-full min-h-64 items-center justify-center p-8 text-center text-slate">
            <p className="max-w-[36ch]">
              Pick a ticket to see why the agent routed it the way it did, and to send or correct the reply.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
