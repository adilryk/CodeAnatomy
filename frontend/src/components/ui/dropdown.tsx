"use client";

import * as Menu from "@radix-ui/react-dropdown-menu";
import type { ReactNode } from "react";

export function Dropdown({ trigger, children }: { trigger: ReactNode; children: ReactNode }) {
  return (
    <Menu.Root>
      <Menu.Trigger asChild>{trigger}</Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="end" sideOffset={6} className="z-50 min-w-[220px] rounded-md border border-border bg-card p-1 text-sm shadow-lg">
          {children}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

export function DropdownItem({ children, disabled, onSelect, href, download }: { children: ReactNode; disabled?: boolean; onSelect?: () => void; href?: string; download?: boolean }) {
  const cls = "flex w-full cursor-pointer select-none items-center gap-2 rounded px-2 py-1.5 outline-none data-[disabled]:cursor-not-allowed data-[disabled]:opacity-50 data-[highlighted]:bg-muted";
  if (href && !disabled) {
    return (
      <Menu.Item asChild className={cls}>
        <a href={href} download={download}>{children}</a>
      </Menu.Item>
    );
  }
  return (
    <Menu.Item disabled={disabled} onSelect={onSelect} className={cls}>
      {children}
    </Menu.Item>
  );
}
