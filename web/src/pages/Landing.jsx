import { Link, Navigate } from "react-router";
import { useAuth } from "../auth.jsx";
import site from "../data/site.json";
import { intentLabel, pct, reasonLabel } from "../format.js";
import { DemoButton } from "./AuthPages.jsx";

export default function Landing() {
  const { user } = useAuth();
  if (user) return <Navigate to="/app" replace />;
  const agent = site.systems.find((s) => s.key === "agent");
  const ex = site.examples.find((e) => e.layer === 3) || site.examples[0];

  return (
    <div className="mx-auto max-w-6xl px-4 sm:px-8">
      <header className="flex items-center justify-between py-5">
        <span className="font-cond text-lg font-semibold">SupportAgentEval</span>
        <nav className="flex items-center gap-5 text-base">
          <Link to="/evaluation" className="hover:underline">
            Evaluation
          </Link>
          <Link to="/login" className="hover:underline">
            Sign in
          </Link>
        </nav>
      </header>

      <main className="grid grid-cols-1 gap-12 py-10 lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)] lg:py-20">
        <div>
          <h1 className="font-cond text-5xl font-semibold leading-[1.02] tracking-tight sm:text-6xl">
            A support inbox where the AI decides what you need to see.
          </h1>
          <p className="mt-6 max-w-[48ch] text-lg leading-relaxed">
            Customer tweets arrive, an LLM agent works out what each customer needs, drafts a reply, and either
            answers it or hands it to you with a reason. You send, edit or overrule, and every correction is counted.
          </p>
          <div className="mt-8 flex max-w-sm flex-col">
            <DemoButton />
            <Link
              to="/signup"
              className="mt-3 rounded-md bg-ink px-4 py-2.5 text-center font-cond text-base font-semibold text-white"
            >
              Create an account
            </Link>
          </div>
          <p className="mt-6 max-w-[48ch] text-base text-slate">
            Tested on {site.n_cases} hand-labelled tweets from 58,801 real @AmazonHelp conversations: it caught{" "}
            {pct(agent.recall)} of customers who needed a person and answered {pct(agent.auto)} itself.{" "}
            <Link to="/evaluation" className="text-ink underline underline-offset-4">
              See how it was evaluated
            </Link>
            .
          </p>
        </div>

        <figure className="self-start rounded-xl border border-line bg-panel p-5" aria-label="Example ticket">
          <p className="text-sm text-slate">A ticket from the test set</p>
          <blockquote className="mt-2 text-lg leading-relaxed">“{ex.text}”</blockquote>
          <div className="mt-4 rounded-lg border-l-4 border-human bg-human-soft px-4 py-3">
            <p className="font-cond text-xl font-semibold">Handed to a human</p>
            <p className="mt-1 text-base">
              {reasonLabel(ex.reason).replace(/^./, (c) => c.toUpperCase())}, flagged by a safety gate. Need: {intentLabel(ex.intent)}.
            </p>
          </div>
          <p className="mt-3 text-sm text-slate">
            The same LLM without the agent's safety gates answered this one automatically.
          </p>
        </figure>
      </main>
    </div>
  );
}
