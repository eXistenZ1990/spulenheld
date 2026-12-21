import {
  useLayoutEffect,
  useRef,
  useState,
  type MouseEvent,
  type RefObject,
} from "react";
import { flushSync } from "react-dom";
import {
  useLocation,
  useNavigationType,
  type NavigateFunction,
} from "react-router-dom";

export function usePageMotion() {
  const { pathname, hash } = useLocation();
  const action = useNavigationType();
  const previous = useRef(pathname);
  useLayoutEffect(() => {
    const from = previous.current;
    previous.current = pathname;
    if (from === pathname) return;
    if (document.documentElement.dataset.reelFlight === "return") return;
    if (!hash && action !== "POP")
      window.scrollTo({ top: 0, behavior: "instant" });
    if (document.documentElement.dataset.motion !== "true") return;
    if (document.documentElement.hasAttribute("data-reel-flight")) return;
    const main = document.querySelector("main");
    if (!main?.animate) return;
    const back = action === "POP" || from.startsWith(pathname + "/");
    main.animate(
      [
        { opacity: 0.15, translate: back ? "-3% 0" : "3% 0" },
        { opacity: 1, translate: "0 0" },
      ],
      { duration: 480, easing: "cubic-bezier(.16,1,.3,1)" },
    );
  }, [pathname, hash, action]);
}

// Only the selected reel participates, even when many cards show the same product.
export function openReel(
  e: MouseEvent<HTMLAnchorElement>,
  navigate: NavigateFunction,
  origin: RefObject<Origin | null>,
) {
  if (
    e.defaultPrevented ||
    e.button !== 0 ||
    e.ctrlKey ||
    e.metaKey ||
    e.shiftKey ||
    e.altKey
  )
    return;
  const reel = e.currentTarget.querySelector<SVGSVGElement>(".filament");
  if (!reel) return;
  const path = e.currentTarget.pathname;
  origin.current = { path, scroll: window.scrollY };
  if (!canFly()) return;
  e.preventDefault();
  reel.style.viewTransitionName = "selected-reel";
  document.documentElement.dataset.reelFlight = "open";
  const transition = document.startViewTransition(() => {
    // Capture the destination only after React commits the new route.
    flushSync(() => navigate(path));
  });
  void transition.finished.finally(() => {
    if (document.documentElement.dataset.reelFlight === "open")
      delete document.documentElement.dataset.reelFlight;
    reel.style.removeProperty("view-transition-name");
  });
}

type Origin = { path: string; scroll: number };
function canFly() {
  return (
    document.documentElement.dataset.motion === "true" &&
    typeof document.startViewTransition === "function"
  );
}

// Keep the detail mounted through the first capture, including browser Back.
export function useReelReturn(
  section: string,
  id: string | undefined,
  action: string | undefined,
) {
  const origin = useRef<Origin | null>(null);
  const [last, setLast] = useState<string>();
  const current =
    !action &&
    (section === "spools" || section === "products") &&
    id &&
    /^\d+$/.test(id)
      ? id
      : undefined;
  if (id && last !== current) setLast(current);
  const returning = !id && last;
  useLayoutEffect(() => {
    if (!returning) return;
    const path = "/" + section + "/" + returning;
    const saved = origin.current;
    const root = document.documentElement;
    if (!canFly() || !document.querySelector(".detail .filament")) {
      setLast(undefined);
      return;
    }
    root.dataset.reelFlight = "return";
    let target: SVGSVGElement | null = null;
    let cancelled = false;
    const transition = document.startViewTransition(() => {
      if (cancelled) return;
      flushSync(() => setLast(undefined));
      // Stop the stagger at its final frame before measuring the landing spot.
      for (const animation of document.getAnimations()) {
        if (
          animation instanceof CSSAnimation &&
          animation.animationName === "arrive"
        )
          animation.finish();
      }
      target = document.querySelector<SVGSVGElement>(
        'main a[href="' + path + '"] .filament',
      );
      if (!target) {
        window.scrollTo(0, 0);
        return;
      }
      target.style.viewTransitionName = "selected-reel";
      // Virtualized tiles may still have estimated heights during capture.
      // Restore the original scroll offset before resolving the SVG bounds.
      if (saved?.path === path)
        window.scrollTo({ top: saved.scroll, behavior: "instant" });
      const rect = target.getBoundingClientRect();
      if (rect.bottom <= 0 || rect.top >= window.innerHeight)
        target.scrollIntoView({ block: "center", behavior: "instant" });
    });
    void transition.finished.finally(() => {
      target?.style.removeProperty("view-transition-name");
      if (root.dataset.reelFlight === "return") delete root.dataset.reelFlight;
    });
    return () => {
      cancelled = true;
    };
  }, [returning, section]);
  return { id: id ?? last, origin };
}
