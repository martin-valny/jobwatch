import { useEffect, useRef, useState } from "react";

/** True when the visitor asked for less motion, or the browser cannot say (then nothing animates). */
export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

const FRAME = 16;
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);

/** A number that ticks to its new value over `ms` (counts in the filters); instant under reduced motion. */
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
    let elapsed = 0;
    let timer = 0;
    const step = () => {
      elapsed += FRAME;
      const t = Math.min(1, elapsed / ms);
      const v = Math.round(start + (target - start) * easeOut(t));
      from.current = v;
      setValue(v);
      if (t < 1) timer = window.setTimeout(step, FRAME);
    };
    timer = window.setTimeout(step, FRAME);
    return () => window.clearTimeout(timer);
  }, [target, ms]);
  return prefersReducedMotion() ? target : value;
}
