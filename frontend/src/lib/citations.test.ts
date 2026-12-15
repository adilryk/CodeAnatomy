import { citationKey, parseRef, splitCitations } from "./citations";
import { linkifyCitations } from "@/components/Markdown";

describe("citations", () => {
  it("splits text into text and citation segments", () => {
    const segs = splitCitations("Calls `find` [app/db.py:3-9] then [x.ts:4].");
    expect(segs.map((s) => s.type)).toEqual(["text", "citation", "text", "citation", "text"]);
    const c = segs[1];
    expect(c?.type === "citation" && c.citation).toEqual({ path: "app/db.py", start: 3, end: 9 });
    const single = segs[3];
    expect(single?.type === "citation" && citationKey(single.citation)).toBe("x.ts:4-4");
  });

  it("parses refs and linkifies markdown", () => {
    expect(parseRef("src/a.py:10-12")).toEqual({ path: "src/a.py", start: 10, end: 12 });
    expect(parseRef("nonsense")).toBeNull();
    expect(linkifyCitations("see [a/b.py:1-2]")).toBe("see [a/b.py:1-2](cite:a%2Fb.py%3A1-2)");
  });
});
