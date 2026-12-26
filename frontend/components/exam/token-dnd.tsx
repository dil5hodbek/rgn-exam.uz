"use client";

import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { createPortal } from "react-dom";
import { Check, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { useLang } from "@/lib/i18n";

// Moving words from a box into gaps. The browser's own drag-and-drop does not
// exist on iPhones and is unreliable on Android, so this one is built on
// pointer events and works the same with a mouse, a pen and a finger:
//  · mouse — press and drag;
//  · finger — hold for a moment, then drag (a quick swipe still scrolls).
// A gap marks itself with data-drop-slot (its id) and data-drop-pool (which
// kind of token it takes).

export type DragToken = { value: string; label: string; pool: string };

const HOLD_MS = 180;
// Holding a word near the top or bottom of the screen scrolls the page. The
// short wait keeps the page still when a word is dropped on a gap near the edge.
const EDGE_SHARE = 0.12;
const EDGE_WAIT_MS = 350;

function slotAt(x: number, y: number, pool: string) {
  const slot = document.elementFromPoint(x, y)?.closest<HTMLElement>("[data-drop-slot]");
  return slot && slot.dataset.dropPool === pool ? slot.dataset.dropSlot ?? null : null;
}

function scrollAt(x: number, y: number, by: number) {
  let node = document.elementFromPoint(x, Math.min(window.innerHeight - 1, Math.max(0, y))) as HTMLElement | null;
  while (node && node !== document.body) {
    if (node.scrollHeight > node.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(node).overflowY)) {
      const before = node.scrollTop;
      node.scrollBy({ top: by, behavior: "instant" });
      if (node.scrollTop !== before) return;
    }
    node = node.parentElement;
  }
  // "instant": the site scrolls smoothly by default, which would restart the
  // animation on every frame and barely move.
  window.scrollBy({ top: by, behavior: "instant" });
}

export function useTokenDrag(onDrop: (slot: string, token: DragToken) => void) {
  const [drag, setDrag] = useState<{ token: DragToken; over: string | null } | null>(null);
  const ghostRef = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);
  const dropRef = useRef(onDrop);
  useEffect(() => { dropRef.current = onDrop; });
  const cancel = useRef<(() => void) | null>(null);
  useEffect(() => () => cancel.current?.(), []);

  // Once a finger has picked a word up, moving it must not scroll the page.
  // React attaches touch listeners as passive, hence the native one.
  const chipRef = useCallback((node: HTMLElement | null) => {
    if (!node) return;
    const hold = (event: TouchEvent) => { if (dragging.current && event.cancelable) event.preventDefault(); };
    node.addEventListener("touchmove", hold, { passive: false });
    return () => node.removeEventListener("touchmove", hold);
  }, []);

  function start(event: ReactPointerEvent, token: DragToken) {
    if (event.button !== 0 || cancel.current) return;
    const { pointerId, clientX: startX, clientY: startY } = event;
    const touch = event.pointerType === "touch";
    let x = startX, y = startY, moved = false, frame = 0, edgeSince = 0;

    const track = () => {
      if (ghostRef.current) ghostRef.current.style.transform = `translate(${x}px, ${y}px) translate(-50%, ${touch ? "-130%" : "-50%"})`;
      const over = slotAt(x, y, token.pool);
      setDrag((current) => (current && current.over !== over ? { ...current, over } : current));
    };
    const tick = () => {
      const edge = Math.min(80, window.innerHeight * EDGE_SHARE);
      const overEdge = y < edge ? y - edge : y > window.innerHeight - edge ? y - window.innerHeight + edge : 0;
      if (!moved || !overEdge) edgeSince = 0;
      else if (!edgeSince) edgeSince = performance.now();
      else if (performance.now() - edgeSince > EDGE_WAIT_MS) scrollAt(x, y, overEdge / 6);
      track();
      frame = requestAnimationFrame(tick);
    };
    const pickUp = () => {
      dragging.current = true;
      setDrag({ token, over: null });
      if (touch) navigator.vibrate?.(12);
      frame = requestAnimationFrame(tick);
    };
    const holdTimer = touch ? window.setTimeout(pickUp, HOLD_MS) : 0;

    const finish = () => {
      window.clearTimeout(holdTimer);
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
      window.removeEventListener("keydown", onKey);
      dragging.current = false;
      cancel.current = null;
      setDrag(null);
    };
    const onMove = (next: PointerEvent) => {
      if (next.pointerId !== pointerId) return;
      x = next.clientX; y = next.clientY;
      const distance = Math.hypot(x - startX, y - startY);
      if (dragging.current) { moved = moved || distance > 6; track(); return; }
      if (touch) { if (distance > 10) finish(); } // a swipe: let the page scroll
      else if (distance > 6) { moved = true; pickUp(); }
    };
    const onUp = (next: PointerEvent) => {
      if (next.pointerId !== pointerId) return;
      const slot = dragging.current ? slotAt(next.clientX, next.clientY, token.pool) : null;
      const swallowClick = dragging.current && moved;
      finish();
      if (swallowClick) {
        // The click that follows a drag must not also select or open anything.
        const swallow = (click: MouseEvent) => { click.stopPropagation(); click.preventDefault(); };
        window.addEventListener("click", swallow, { capture: true, once: true });
        window.setTimeout(() => window.removeEventListener("click", swallow, true), 50);
      }
      if (slot) dropRef.current(slot, token);
    };
    const onCancel = (next: PointerEvent) => { if (next.pointerId === pointerId) finish(); };
    const onKey = (next: KeyboardEvent) => { if (next.key === "Escape") finish(); };

    cancel.current = finish;
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
    window.addEventListener("keydown", onKey);
  }

  const chipProps = (token: DragToken) => ({
    ref: chipRef,
    onPointerDown: (event: ReactPointerEvent) => start(event, token),
    onContextMenu: (event: { preventDefault: () => void }) => event.preventDefault(),
  });

  const ghost = drag && createPortal(
    <div ref={ghostRef} aria-hidden="true" className="pointer-events-none fixed left-0 top-0 z-[58] max-w-[70vw] rounded-xl border-2 border-brand bg-canvas px-3 py-2 text-sm font-bold text-brand shadow-lift" style={{ transform: "translate(-200vw, 0)" }}>
      {drag.token.label}
    </div>,
    document.body,
  );

  return { drag, chipProps, ghost };
}

/** Classes every draggable word needs: no text selection or iOS callout. */
export const chipTouchClass = "select-none [-webkit-touch-callout:none]";

/** Tapping an empty gap lists the words right there — on a phone the box is
 * usually scrolled out of sight. */
export function OptionPicker({ title, options, value, onPick, onClear, onClose }: {
  title: string;
  options: { value: string; label: string; used: boolean }[];
  value: string;
  onPick: (value: string) => void;
  onClear: () => void;
  onClose: () => void;
}) {
  const { t } = useLang();
  const panel = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  useEffect(() => { closeRef.current = onClose; });
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") closeRef.current(); };
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); opener?.focus?.({ preventScroll: true }); };
  }, []);

  return createPortal(
    <div className="fixed inset-0 z-[55] flex items-end justify-center bg-black/40 sm:items-center sm:p-4" onClick={onClose}>
      <div
        ref={panel} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        className="flex max-h-[80dvh] w-full max-w-lg flex-col rounded-t-3xl border border-line bg-canvas pb-[env(safe-area-inset-bottom)] shadow-lift outline-none sm:rounded-3xl"
      >
        <div className="flex items-start gap-3 border-b border-line p-4">
          <p className="min-w-0 flex-1 text-sm font-bold leading-6 text-ink">{title}</p>
          <button type="button" onClick={onClose} aria-label={t("Yopish", "Close")} className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-muted hover:bg-surface hover:text-ink"><X className="h-4 w-4" /></button>
        </div>
        <div className="flex min-h-0 flex-wrap gap-2 overflow-y-auto overscroll-contain p-4">
          {options.map((option) => {
            const current = option.value === value;
            return <button
              key={option.value} type="button" disabled={option.used && !current} onClick={() => onPick(option.value)}
              className={cn(
                "inline-flex min-h-11 items-center gap-2 rounded-xl border px-3.5 py-2 text-left text-sm font-bold transition",
                current ? "border-brand bg-brand text-white"
                  : option.used ? "cursor-not-allowed border-line text-muted line-through opacity-45"
                    : "border-line bg-canvas text-ink hover:border-brand hover:text-brand",
              )}
            >{current && <Check className="h-4 w-4 shrink-0" />}{option.label}</button>;
          })}
        </div>
        {value && <button type="button" onClick={onClear} className="m-4 mt-0 min-h-11 rounded-xl border border-line text-sm font-bold text-muted hover:text-ink">{t("Javobni o‘chirish", "Clear answer")}</button>}
      </div>
    </div>,
    document.body,
  );
}
