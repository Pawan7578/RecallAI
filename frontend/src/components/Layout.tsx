import { NavLink, Outlet } from "react-router-dom";
import { BarChart3, ClipboardList, FileText, LayoutDashboard, ListChecks, MessageSquare, Moon, Settings, Sparkles, Sun, Upload, AudioLines } from "lucide-react";
import { useEffect, useState } from "react";

const nav = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/upload", label: "Upload", icon: Upload },
  { to: "/transcripts", label: "Transcripts", icon: FileText },
  { to: "/ask", label: "Ask RecallAI", icon: MessageSquare },
  { to: "/summary", label: "Summary", icon: Sparkles },
  { to: "/quiz", label: "Quiz", icon: ListChecks },
  { to: "/reports", label: "Reports", icon: ClipboardList },
  { to: "/evaluation", label: "Evaluation", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function useTheme() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark" || (!localStorage.getItem("theme") && window.matchMedia("(prefers-color-scheme: dark)").matches));
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); localStorage.setItem("theme", dark ? "dark" : "light"); }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}

export default function Layout() {
  const { dark, toggle } = useTheme();
  const link = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-3 whitespace-nowrap rounded-xl px-3 py-2 text-sm font-medium transition ${isActive ? "bg-indigo-600 text-white shadow-sm" : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"}`;
  return (
    <div className="min-h-screen md:flex">
      <aside className="border-b border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900 md:sticky md:top-0 md:h-screen md:w-60 md:shrink-0 md:border-b-0 md:border-r md:p-4">
        <div className="mb-3 flex items-center justify-between md:mb-6">
          <div className="flex items-center gap-2 text-lg font-bold tracking-tight"><span className="grid h-8 w-8 place-items-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 text-white"><AudioLines className="h-4 w-4" /></span>RecallAI</div>
          <button onClick={toggle} className="btn-ghost !px-2 !py-2" aria-label="Toggle theme">{dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}</button>
        </div>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">{nav.map((n) => <NavLink key={n.to} to={n.to} end={n.to === "/"} className={link}><n.icon className="h-4 w-4" />{n.label}</NavLink>)}</nav>
      </aside>
      <main className="mx-auto w-full max-w-6xl flex-1 p-4 md:p-8"><div className="fade-in"><Outlet /></div></main>
    </div>
  );
}
