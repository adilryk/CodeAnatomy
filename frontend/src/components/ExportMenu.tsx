"use client";

import { ChevronDown, Download } from "lucide-react";
import { useEffect, useState } from "react";
import { exportUrls } from "@/lib/api";
import { Button } from "./ui/button";
import { Dropdown, DropdownItem } from "./ui/dropdown";

export function ExportMenu({ snapshotId }: { snapshotId: string }) {
  const [viva, setViva] = useState<string | null>(null);
  useEffect(() => {
    try {
      setViva(sessionStorage.getItem(`cv-viva-${snapshotId}`));
    } catch {
      /* ignore */
    }
  }, [snapshotId]);
  return (
    <Dropdown
      trigger={
        <Button size="sm" variant="outline" aria-label="Export">
          <Download className="h-4 w-4" /> <span className="hidden sm:inline">Export</span> <ChevronDown className="h-3 w-3" />
        </Button>
      }
    >
      <DropdownItem href={exportUrls.studyGuide(snapshotId)} download>Study guide (.md)</DropdownItem>
      <DropdownItem href={viva ? exportUrls.vivaReport(viva) : undefined} disabled={!viva} download>
        Viva report (.md){viva ? "" : " — after a session"}
      </DropdownItem>
      <DropdownItem href={viva ? exportUrls.anki(viva) : undefined} disabled={!viva} download>
        Anki cards (.csv){viva ? "" : " — after a session"}
      </DropdownItem>
    </Dropdown>
  );
}
