import type { TreeEntry } from "./schemas";

export interface TreeNode {
  name: string;
  path: string;
  type: "dir" | "file";
  language?: string | null;
  loc: number;
  children: TreeNode[];
}

export function buildTree(entries: TreeEntry[]): TreeNode {
  const root: TreeNode = { name: "", path: "", type: "dir", loc: 0, children: [] };
  for (const e of entries) {
    const parts = e.path.split("/");
    let node = root;
    parts.forEach((part, i) => {
      const isFile = i === parts.length - 1;
      const path = parts.slice(0, i + 1).join("/");
      let child = node.children.find((c) => c.name === part && c.type === (isFile ? "file" : "dir"));
      if (!child) {
        child = { name: part, path, type: isFile ? "file" : "dir", loc: 0, children: [], language: isFile ? e.language : undefined };
        node.children.push(child);
      }
      child.loc += e.loc;
      node = child;
    });
    root.loc += e.loc;
  }
  const sort = (n: TreeNode) => {
    n.children.sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === "dir" ? -1 : 1));
    n.children.forEach(sort);
  };
  sort(root);
  return root;
}

export function ancestors(path: string): string[] {
  const parts = path.split("/");
  return parts.slice(0, -1).map((_, i) => parts.slice(0, i + 1).join("/"));
}
