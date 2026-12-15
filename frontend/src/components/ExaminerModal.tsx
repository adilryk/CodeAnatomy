"use client";

import { GraduationCap, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { CATEGORY_LABELS, cn } from "@/lib/utils";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogTrigger } from "./ui/dialog";
import { Input } from "./ui/input";

export function ExaminerModal({ snapshotId }: { snapshotId: string }) {
  const router = useRouter();
  const [difficulty, setDifficulty] = useState("standard");
  const [count, setCount] = useState(5);
  const [focus, setFocus] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      const s = await api.createViva(snapshotId, difficulty, count, focus.trim() || undefined);
      try {
        sessionStorage.setItem(`cv-viva-${snapshotId}`, s.id);
      } catch {
        /* ignore */
      }
      router.push(`/viva/${s.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't start the session.");
      setBusy(false);
    }
  };

  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button size="sm" data-testid="examiner-button">
          <GraduationCap className="h-4 w-4" /> <span className="hidden sm:inline">Examiner mode</span>
        </Button>
      </DialogTrigger>
      <DialogContent title="Rehearse your viva" description="One question at a time. Code references stay hidden until you answer.">
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Difficulty</legend>
          <div className="grid grid-cols-3 gap-2" role="radiogroup">
            {["basic", "standard", "hard"].map((d) => (
              <button key={d} type="button" role="radio" aria-checked={difficulty === d} onClick={() => setDifficulty(d)}
                className={cn("rounded-md border px-3 py-2 text-sm capitalize", difficulty === d ? "border-primary bg-primary/10 text-primary" : "border-border hover:bg-muted")}>
                {d}
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset className="mt-4 space-y-2">
          <legend className="text-sm font-medium">Number of questions</legend>
          <div className="grid grid-cols-3 gap-2" role="radiogroup">
            {[5, 10, 15].map((n) => (
              <button key={n} type="button" role="radio" aria-checked={count === n} onClick={() => setCount(n)}
                className={cn("rounded-md border px-3 py-2 text-sm", count === n ? "border-primary bg-primary/10 text-primary" : "border-border hover:bg-muted")}>
                {n}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="mt-4 block text-sm font-medium" htmlFor="viva-focus">
          Focus <span className="font-normal text-muted-foreground">(optional: a file, module or category)</span>
        </label>
        <Input id="viva-focus" className="mt-2" value={focus} onChange={(e) => setFocus(e.target.value)} placeholder={`e.g. auth/service.py or ${Object.keys(CATEGORY_LABELS)[3]}`} />
        {error ? <p role="alert" className="mt-3 text-sm text-destructive">{error}</p> : null}
        <Button className="mt-5 w-full" onClick={start} disabled={busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null} {busy ? "Preparing questions…" : "Start session"}
        </Button>
      </DialogContent>
    </Dialog>
  );
}
