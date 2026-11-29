import { useAdmin } from "./AdminApp";
import { Link } from "./router";

const NAV = [
  { page: "dashboard", to: "/admin", label: "Dashboard", icon: "▦" },
  { page: "complaints", to: "/admin/complaints", label: "Complaints", icon: "☰" },
] as const;

type Props = { active: string; children: React.ReactNode };

export function AdminLayout({ active, children }: Props) {
  const { logout } = useAdmin();
  const current = active === "complaint" ? "complaints" : active;

  return (
    <div className="flex min-h-dvh flex-col bg-slate-100 text-slate-900 md:flex-row">
      <a href="#admin-main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-white focus:p-2">
        Skip to content
      </a>
      <aside className="bg-slate-900 text-slate-100 md:w-60 md:shrink-0">
        <div className="md:sticky md:top-0">
        <div className="flex items-center justify-between gap-3 px-4 py-3 md:block md:py-5">
          <div>
            <p className="text-lg font-bold">Shikayat Saathi</p>
            <p className="text-xs font-semibold uppercase tracking-wider text-indigo-300">Admin console</p>
          </div>
          <button
            type="button"
            onClick={logout}
            className="min-h-10 rounded-lg px-3 text-sm font-semibold ring-1 ring-slate-500 hover:bg-slate-800 md:hidden"
          >
            Log out
          </button>
        </div>
        <nav aria-label="Admin" className="px-2 pb-2 md:pb-0">
          <ul className="flex gap-1 md:flex-col">
            {NAV.map((n) => (
              <li key={n.page} className="flex-1 md:flex-none">
                <Link
                  to={n.to}
                  aria-current={current === n.page ? "page" : undefined}
                  className={`flex min-h-11 items-center gap-2 rounded-lg px-3 font-medium ${
                    current === n.page ? "bg-indigo-600 text-white" : "text-slate-200 hover:bg-slate-800"
                  }`}
                >
                  <span aria-hidden="true">{n.icon}</span>
                  {n.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="hidden space-y-2 px-4 pt-6 md:block">
          <a href="/complaint" className="block text-sm text-slate-300 underline hover:text-white">
            Open citizen app
          </a>
          <button
            type="button"
            onClick={logout}
            className="min-h-10 w-full rounded-lg text-sm font-semibold ring-1 ring-slate-500 hover:bg-slate-800"
          >
            Log out
          </button>
        </div>
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <div role="note" className="bg-amber-100 px-4 py-2 text-sm font-medium text-amber-950">
          SIMULATED DATA. Complaints shown here have not been submitted to any government department.
        </div>
        <main id="admin-main" className="mx-auto max-w-6xl p-4 md:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
