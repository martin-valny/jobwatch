import { describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useTween } from "./motion";

describe("useTween", () => {
  it("ticks to the new value", () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "requestAnimationFrame", "cancelAnimationFrame", "performance", "Date"] });
    window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as never;
    const { result, rerender } = renderHook(({ v }) => useTween(v, 200), { initialProps: { v: 0 } });
    rerender({ v: 50 });
    act(() => { vi.advanceTimersByTime(400); });
    expect(result.current).toBe(50);
    vi.useRealTimers();
  });

  it("jumps straight there under reduced motion", () => {
    window.matchMedia = ((q: string) => ({ matches: true, media: q, addEventListener() {}, removeEventListener() {} })) as never;
    const { result, rerender } = renderHook(({ v }) => useTween(v, 200), { initialProps: { v: 3 } });
    rerender({ v: 9 });
    expect(result.current).toBe(9);
  });
});
