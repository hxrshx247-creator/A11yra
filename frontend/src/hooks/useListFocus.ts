import { useRef, useState } from "react";
import type { KeyboardEvent } from "react";

// Roving focus for a vertical list: the list is one Tab stop, ↑/↓ move, Home/End jump.
export function useListFocus(count: number) {
  const [active, setActive] = useState(0);
  const items = useRef<Array<HTMLElement | null>>([]);
  const current = Math.min(active, Math.max(count - 1, 0));

  function move(next: number) {
    setActive(next);
    items.current[next]?.focus();
  }

  function itemProps(index: number) {
    return {
      tabIndex: index === current ? 0 : -1,
      ref: (element: HTMLElement | null) => { items.current[index] = element; },
      onFocus: () => setActive(index),
      onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
        if (event.target !== event.currentTarget) return;
        switch (event.key) {
          case "ArrowDown": event.preventDefault(); move((index + 1) % count); break;
          case "ArrowUp": event.preventDefault(); move((index - 1 + count) % count); break;
          case "Home": event.preventDefault(); move(0); break;
          case "End": event.preventDefault(); move(count - 1); break;
        }
      },
    };
  }

  return { itemProps };
}
