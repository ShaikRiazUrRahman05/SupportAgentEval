import { NavLink, Outlet, useNavigate } from "react-router";
import { useAuth } from "../auth.jsx";

const link = ({ isActive }) =>
  `rounded-md px-3 py-1.5 text-base ${isActive ? "bg-ink text-white" : "text-ink hover:bg-white"}`;

export default function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-line bg-panel">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
          <span className="font-cond text-lg font-semibold">SupportAgentEval</span>
          <nav className="flex gap-1" aria-label="Main">
            <NavLink to="/app" end className={link}>
              Inbox
            </NavLink>
            <NavLink to="/app/dashboard" className={link}>
              Dashboard
            </NavLink>
            <NavLink to="/evaluation" className={link}>
              Evaluation
            </NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-3 text-sm">
            {user.is_demo ? (
              <span className="rounded-full bg-human-soft px-2.5 py-0.5 text-ink">Demo inbox, deleted after a day</span>
            ) : (
              <span className="text-slate">{user.name}</span>
            )}
            <button
              type="button"
              onClick={async () => {
                await logout();
                navigate("/");
              }}
              className="text-ink underline decoration-line underline-offset-4 hover:decoration-ink"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <div className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
        <Outlet />
      </div>
    </div>
  );
}
