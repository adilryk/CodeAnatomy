"use client";

import { ArrowLeft, Github, KeyRound, LogOut, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { UsageMeter } from "@/components/UsageMeter";
import { useUsage } from "@/hooks/useUsage";
import { api } from "@/lib/api";
import { useApiKey } from "@/lib/store";
import { formatNumber } from "@/lib/utils";

interface SessionInfo {
  authEnabled: boolean;
  login: string | null;
}

export function SettingsView() {
  const { usage, refresh } = useUsage();
  const { apiKey, model, setKey, clear } = useApiKey();
  const [keyDraft, setKeyDraft] = useState(apiKey);
  const [modelDraft, setModelDraft] = useState(model);
  const [saved, setSaved] = useState(false);
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleted, setDeleted] = useState(false);

  useEffect(() => {
    fetch("/api/session").then((r) => r.json()).then(setSession).catch(() => setSession({ authEnabled: false, login: null }));
  }, []);

  const removeData = async () => {
    if (!window.confirm("Delete your chats, viva sessions and the repositories you indexed? This can't be undone.")) return;
    setDeleting(true);
    try {
      await api.deleteMyData();
      setDeleted(true);
      await refresh();
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="min-h-full">
      <header className="flex items-center gap-3 border-b border-border px-4 py-3">
        <Link href="/" className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="h-4 w-4" /> Home</Link>
        <div className="ml-auto"><ThemeToggle /></div>
      </header>
      <main id="main" className="mx-auto max-w-xl space-y-10 px-4 py-10">
        <h1 className="text-2xl font-semibold">Settings</h1>

        <section aria-labelledby="usage-h" className="space-y-2">
          <h2 id="usage-h" className="font-medium">Usage today</h2>
          {usage ? (
            <div className="flex items-center justify-between rounded-lg border border-border p-4 text-sm">
              <span>{usage.offline_mode ? "Offline mode — answers are extracted from the code index (no LLM cost)." : `${formatNumber(usage.used)} / ${formatNumber(usage.budget)} tokens · resets ${new Date(usage.resets_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`}</span>
              <UsageMeter usage={usage} />
            </div>
          ) : null}
        </section>

        <section aria-labelledby="byok-h" className="space-y-3">
          <h2 id="byok-h" className="flex items-center gap-2 font-medium"><KeyRound className="h-4 w-4" /> Your own API key</h2>
          <p className="text-sm text-muted-foreground">
            Kept only in this tab&apos;s memory and sent with your requests — never stored. It&apos;s cleared when you reload. Any LiteLLM model works, e.g. <code>gpt-4o-mini</code> or <code>anthropic/claude-sonnet-4-5</code>.
          </p>
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              setKey(keyDraft, modelDraft);
              setSaved(true);
            }}
          >
            <Input type="password" autoComplete="off" value={keyDraft} onChange={(e) => { setKeyDraft(e.target.value); setSaved(false); }} placeholder="sk-…" aria-label="API key" />
            <Input value={modelDraft} onChange={(e) => { setModelDraft(e.target.value); setSaved(false); }} placeholder="Model (optional) — e.g. gpt-4o-mini" aria-label="Model" />
            <div className="flex gap-2">
              <Button type="submit" disabled={!keyDraft.trim()}>Use this key</Button>
              {apiKey ? <Button type="button" variant="ghost" onClick={() => { clear(); setKeyDraft(""); setModelDraft(""); }}>Forget key</Button> : null}
            </div>
            {saved ? <p className="text-sm text-success" role="status">Using your key for this session.</p> : null}
          </form>
        </section>

        <section aria-labelledby="account-h" className="space-y-3">
          <h2 id="account-h" className="font-medium">Account</h2>
          {session?.authEnabled ? (
            session.login ? (
              <form action="/api/auth/signout" method="post" className="flex items-center gap-3 text-sm">
                <span>Signed in as <strong>{session.login}</strong></span>
                <Button size="sm" variant="outline" type="submit"><LogOut className="h-4 w-4" /> Sign out</Button>
              </form>
            ) : (
              // eslint-disable-next-line @next/next/no-html-link-for-pages -- Auth.js API route, needs a full navigation
              <a href="/api/auth/signin" className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm hover:bg-muted"><Github className="h-4 w-4" /> Sign in with GitHub</a>
            )
          ) : (
            <p className="text-sm text-muted-foreground">You&apos;re using CodeAnatomy anonymously. Sign-in is not configured on this server.</p>
          )}
          <div>
            <Button variant="destructive" onClick={() => void removeData()} disabled={deleting}>
              <Trash2 className="h-4 w-4" /> Delete my data
            </Button>
            {deleted ? <p className="mt-2 text-sm text-success" role="status">Your data was deleted.</p> : null}
          </div>
        </section>
      </main>
    </div>
  );
}
