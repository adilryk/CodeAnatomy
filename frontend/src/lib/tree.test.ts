import { parseGitHubUrl } from "./github";
import { ancestors, buildTree } from "./tree";

describe("buildTree", () => {
  it("nests paths, sorts dirs first and sums LOC", () => {
    const t = buildTree([
      { path: "src/b.ts", language: "typescript", loc: 10 },
      { path: "README.md", language: "markdown", loc: 3 },
      { path: "src/a/c.ts", language: "typescript", loc: 5 },
    ]);
    expect(t.children.map((c) => c.name)).toEqual(["src", "README.md"]);
    expect(t.children[0]?.children.map((c) => c.name)).toEqual(["a", "b.ts"]);
    expect(t.children[0]?.loc).toBe(15);
    expect(ancestors("src/a/c.ts")).toEqual(["src", "src/a"]);
  });
});

describe("parseGitHubUrl", () => {
  it.each([
    ["https://github.com/pallets/flask", { owner: "pallets", name: "flask", ref: undefined }],
    ["github.com/a-b/c.d.git", { owner: "a-b", name: "c.d", ref: undefined }],
    ["https://github.com/o/r/tree/feature/x", { owner: "o", name: "r", ref: "feature/x" }],
  ])("accepts %s", (url, expected) => expect(parseGitHubUrl(url)).toEqual(expected));

  it.each(["https://gitlab.com/a/b", "github.com/a", "hello"])("rejects %s", (url) => expect(parseGitHubUrl(url)).toBeNull());
});
