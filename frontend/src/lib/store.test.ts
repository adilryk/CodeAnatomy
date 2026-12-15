import { useWorkspace } from "./store";

describe("workspace store", () => {
  beforeEach(() => useWorkspace.getState().reset());

  it("opens, focuses and closes files", () => {
    const s = useWorkspace.getState();
    s.openFile("a.py");
    s.openCitation({ path: "b.py", start: 1, end: 3 });
    expect(useWorkspace.getState().openFiles).toEqual(["a.py", "b.py"]);
    useWorkspace.getState().closeFile("b.py");
    expect(useWorkspace.getState().activeFile).toBe("a.py");
    expect(useWorkspace.getState().highlight).toBeNull();
  });

  it("queues a question once", () => {
    useWorkspace.getState().ask("trace login");
    expect(useWorkspace.getState().consumeQuestion()).toBe("trace login");
    expect(useWorkspace.getState().consumeQuestion()).toBeNull();
  });
});
