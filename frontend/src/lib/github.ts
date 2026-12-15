// Client-side URL validation (UX_FLOWS Flow 1 step 2): github.com/owner/name[/tree/ref]
const RE = /^(?:https?:\/\/)?(?:www\.)?github\.com\/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))\/([A-Za-z0-9._-]{1,100}?)(?:\.git)?(?:\/tree\/([^\s?#]+))?\/?(?:[?#].*)?$/;

export interface ParsedRepoUrl {
  owner: string;
  name: string;
  ref?: string;
}

export function parseGitHubUrl(input: string): ParsedRepoUrl | null {
  const m = RE.exec(input.trim());
  if (!m || !m[1] || !m[2]) return null;
  return { owner: m[1], name: m[2], ref: m[3] };
}
