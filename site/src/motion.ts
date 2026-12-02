import { useEffect, useRef, useState } from "react";

/** True when the visitor asked for less motion, or the browser cannot say (then nothing animates). */
export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);
const frame = (cb: (t: number) => void) =>
  typeof window.requestAnimationFrame === "function" ? window.requestAnimationFrame(cb) : window.setTimeout(() => cb(performance.now()), 16);
const cancel = (id: number) =>
  typeof window.cancelAnimationFrame === "function" ? window.cancelAnimationFrame(id) : window.clearTimeout(id);

/** A number that ticks to its new value over `ms` on the browser's animation clock; instant under reduced motion. */
export function useTween(target: number, ms = 320): number {
  const [value, setValue] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    if (prefersReducedMotion() || from.current === target) {
      from.current = target;
      setValue(target);
      return;
    }
    const start = from.current;
    let begun: number | null = null;
    let id = 0;
    const step = (t: number) => {
      begun ??= t;
      const p = Math.min(1, (t - begun) / ms);
      const v = Math.round(start + (target - start) * easeOut(p));
      from.current = v;
      setValue(v);
      if (p < 1) id = frame(step);
    };
    id = frame(step);
    return () => cancel(id);
  }, [target, ms]);
  return prefersReducedMotion() ? target : value;
}
