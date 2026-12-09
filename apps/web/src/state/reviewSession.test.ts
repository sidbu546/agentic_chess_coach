import { beforeEach, describe, expect, it } from "vitest";
import { useReviewSession } from "./reviewSession";

describe("reviewSession", () => {
  beforeEach(() => {
    useReviewSession.getState().reset();
  });

  it("opens import without destroying workspace stage blindly", () => {
    useReviewSession.getState().openImport();
    expect(useReviewSession.getState().importOpen).toBe(true);
    expect(useReviewSession.getState().stage).toBe("import");
  });

  it("newReview isolates a fresh session id", () => {
    useReviewSession.setState({ sessionId: "old", stage: "interactive", reviewStarted: true, summaryRequested: true });
    useReviewSession.getState().newReview();
    const s = useReviewSession.getState();
    expect(s.stage).toBe("import");
    expect(s.importOpen).toBe(true);
    expect(s.reviewStarted).toBe(false);
    expect(s.summaryRequested).toBe(false);
    expect(s.sessionId).toBeTruthy();
    expect(s.sessionId).not.toBe("old");
  });

  it("viewReport and resumeInteractive toggle stages", () => {
    useReviewSession.setState({ stage: "interactive", reviewStarted: true });
    useReviewSession.getState().viewReport();
    expect(useReviewSession.getState().stage).toBe("report");
    expect(useReviewSession.getState().reviewStarted).toBe(true);
    useReviewSession.getState().resumeInteractive();
    expect(useReviewSession.getState().stage).toBe("interactive");
  });
});
