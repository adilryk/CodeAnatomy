import { fireEvent, render, screen } from "@testing-library/react";
import { useWorkspace } from "@/lib/store";
import { Markdown } from "./Markdown";

describe("CitationChip in Markdown", () => {
  beforeEach(() => useWorkspace.getState().reset());

  it("renders citations as chips that open the code pane", () => {
    render(<Markdown text="`login` checks the password [app/services.py:16-24]." />);
    const chip = screen.getByRole("button", { name: /Citation: app\/services.py, lines 16-24/ });
    fireEvent.click(chip);
    const s = useWorkspace.getState();
    expect(s.activeFile).toBe("app/services.py");
    expect(s.highlight).toEqual({ path: "app/services.py", start: 16, end: 24 });
    expect(s.mobileTab).toBe("code");
    expect(chip).toHaveAttribute("aria-pressed", "true");
  });

  it("marks unverified citations", () => {
    render(<Markdown text="see [a.py:1-2]" invalid={[{ path: "a.py", start: 1, end: 2 }]} />);
    expect(screen.getByRole("button", { name: /Unverified citation/ })).toBeInTheDocument();
  });

  it("never renders remote images from model output", () => {
    const { container } = render(<Markdown text="![x](https://evil.example/x.png)" />);
    expect(container.querySelector("img")).toBeNull();
  });
});
