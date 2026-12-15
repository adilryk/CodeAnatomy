import { BookOpenCheck, GitBranch, ShieldCheck, Waypoints } from "lucide-react";
import Link from "next/link";
import { StartForm } from "@/components/StartForm";
import { ThemeToggle } from "@/components/ThemeToggle";

const FEATURES = [
  { icon: BookOpenCheck, title: "Cited answers", body: "Every claim links to exact lines, checked against the code before you see it." },
  { icon: Waypoints, title: "Execution paths", body: "Trace what happens when a function runs, step by step, from the real call graph." },
  { icon: GitBranch, title: "Viva rehearsal", body: "An examiner asks about your design decisions and grades your answers." },
  { icon: ShieldCheck, title: "Safe by default", body: "Read-only access, secrets redacted, repo text never treated as instructions." },
];

export default function Home() {
  return (
    <div className="flex min-h-full flex-col">
      <header className="flex items-center justify-between px-6 py-4">
        <div className="flex min-w-0 items-center gap-3">
          <span className="text-lg font-semibold tracking-tight">
            Code<span className="text-primary">Anatomy</span>
          </span>
          <span className="hidden max-w-xl border-l border-border pl-3 text-xs text-muted-foreground md:block">
            Dissect any GitHub repo in plain English — verified line citations, step-by-step execution traces, and an AI viva examiner.
          </span>
        </div>
        <nav className="flex items-center gap-2 text-sm">
          <Link href="/settings" className="rounded px-2 py-1 text-muted-foreground hover:text-foreground">Settings</Link>
          <ThemeToggle />
        </nav>
      </header>
      <main id="main" className="flex flex-1 flex-col items-center px-6 pb-16 pt-12 sm:pt-20">
        <h1 className="max-w-2xl text-center text-3xl font-semibold tracking-tight sm:text-5xl">
          Dissect any GitHub repo in plain English.
        </h1>
        <p className="mt-4 max-w-xl text-center text-muted-foreground">
          Verified line citations, step-by-step execution traces, and an AI viva examiner.
        </p>
        <div className="mt-10 flex w-full justify-center">
          <StartForm />
        </div>
        <ul className="mt-16 grid w-full max-w-4xl gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <li key={f.title} className="rounded-lg border border-border bg-card p-4">
              <f.icon className="h-5 w-5 text-primary" aria-hidden />
              <p className="mt-2 text-sm font-medium">{f.title}</p>
              <p className="mt-1 text-sm text-muted-foreground">{f.body}</p>
            </li>
          ))}
        </ul>
        <p className="mt-12 max-w-xl text-center text-xs text-muted-foreground">
          Built for understanding your own work. You are responsible for following your institution&apos;s academic-integrity rules.
        </p>
      </main>
    </div>
  );
}
