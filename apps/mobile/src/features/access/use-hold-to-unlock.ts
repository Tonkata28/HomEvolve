import { useCallback, useEffect, useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent } from 'react';

/** A single request after a deliberate hold. Cancel on release, navigation or losing focus. */
export function useHoldToUnlock(disabled: boolean, onPress: () => void) {
  const [holding, setHolding] = useState(false);
  const timer = useRef<number | null>(null);
  const active = useRef(false);
  const latest = useRef({ disabled, onPress });
  latest.current = { disabled, onPress };

  const cancel = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    active.current = false;
    setHolding(false);
  }, []);

  function start() {
    if (active.current || latest.current.disabled) return;
    active.current = true;
    setHolding(true);
    timer.current = window.setTimeout(() => {
      timer.current = null;
      setHolding(false);
      if (active.current && !latest.current.disabled) latest.current.onPress();
    }, 1000);
  }

  useEffect(() => {
    if (disabled) cancel();
  }, [disabled, cancel]);
  useEffect(() => {
    window.addEventListener('blur', cancel);
    document.addEventListener('visibilitychange', cancel);
    return () => {
      window.removeEventListener('blur', cancel);
      document.removeEventListener('visibilitychange', cancel);
      if (timer.current !== null) window.clearTimeout(timer.current);
      active.current = false;
    };
  }, [cancel]);

  return {
    holding,
    handlers: {
      onPointerDown(event: PointerEvent<HTMLButtonElement>) {
        if (event.button !== 0 || !event.isPrimary) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        start();
      },
      onPointerMove(event: PointerEvent<HTMLButtonElement>) {
        if (!active.current) return;
        const box = event.currentTarget.getBoundingClientRect();
        if (
          event.clientX < box.left ||
          event.clientX > box.right ||
          event.clientY < box.top ||
          event.clientY > box.bottom
        )
          cancel();
      },
      onPointerUp: cancel,
      onPointerCancel: cancel,
      onLostPointerCapture: cancel,
      onPointerLeave: cancel,
      onBlur: cancel,
      onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
        if (event.key !== ' ' && event.key !== 'Enter') return;
        event.preventDefault();
        if (!event.repeat) start();
      },
      onKeyUp(event: KeyboardEvent<HTMLButtonElement>) {
        if (event.key === ' ' || event.key === 'Enter') {
          event.preventDefault();
          cancel();
        }
      },
      onClick(event: React.MouseEvent<HTMLButtonElement>) {
        event.preventDefault();
      },
      onContextMenu(event: React.MouseEvent<HTMLButtonElement>) {
        event.preventDefault();
      },
    },
  };
}
