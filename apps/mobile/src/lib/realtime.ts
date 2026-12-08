import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { config } from '../config';
import { currentAccessToken, renewAccessToken } from './api-client';

/**
 * The open line to the server (WebSocket, see apps/api/app/realtime.py).
 *
 * The server only sends short nudges such as {"type": "chat", "conversationId": …}; the app then
 * reloads that data with ordinary requests. If the line drops (no network, the free server falling
 * asleep), it reconnects with growing pauses and reloads everything once, so nothing is missed.
 */
type Nudge =
  | { type: 'chat'; buildingId: string; conversationId: string }
  | { type: 'community'; buildingId: string }
  | { type: 'unlock'; requestId: string }
  | { type: 'notifications' }
  | { type: 'typing'; conversationId: string; userId: string; name: string }
  | { type: 'ready' };

type Typing = Extract<Nudge, { type: 'typing' }>;

// The one open line of this app, so that a screen can say „I am typing“ over it.
let openLine: WebSocket | null = null;
const typingListeners = new Set<(typing: Typing) => void>();
const lastSaid = new Map<string, number>();

/** Tells the others in a conversation that I am writing; at most every 3 seconds. */
export function sendTyping(conversationId: string): void {
  const now = Date.now();
  if (now - (lastSaid.get(conversationId) ?? 0) < 3000) return;
  if (openLine?.readyState !== WebSocket.OPEN) return;
  lastSaid.set(conversationId, now);
  openLine.send(JSON.stringify({ type: 'typing', conversationId }));
}

/** The names of the people writing in a conversation now (each shown for 5 s after their last word). */
export function useTyping(conversationId: string | undefined): string[] {
  const [writers, setWriters] = useState<Map<string, { name: string; until: number }>>(
    () => new Map(),
  );
  useEffect(() => {
    if (!conversationId) return;
    setWriters(new Map());
    const listener = (typing: Typing) => {
      if (typing.conversationId !== conversationId) return;
      setWriters((current) =>
        new Map(current).set(typing.userId, { name: typing.name, until: Date.now() + 5000 }),
      );
    };
    typingListeners.add(listener);
    const sweep = window.setInterval(() => {
      setWriters((current) => {
        const now = Date.now();
        const left = [...current].filter(([, w]) => w.until > now);
        return left.length === current.size ? current : new Map(left);
      });
    }, 1000);
    return () => {
      typingListeners.delete(listener);
      window.clearInterval(sweep);
    };
  }, [conversationId]);
  return [...writers.values()].map((w) => w.name);
}

export function useRealtime(signedIn: boolean): void {
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!signedIn) return;
    let line: WebSocket | null = null;
    let stopped = false;
    let retry = 0;
    let ping: number | undefined;
    let timer: number | undefined;
    const url = config.apiUrl.replace(/^http/, 'ws') + '/ws';

    async function connect(fresh = false) {
      const token = fresh ? await renewAccessToken() : await currentAccessToken();
      if (stopped || !token) return;
      line = new WebSocket(url);
      openLine = line;
      line.onopen = () => line?.send(JSON.stringify({ type: 'auth', token }));
      line.onmessage = (event) => {
        const nudge = JSON.parse(String(event.data)) as Nudge;
        if (nudge.type === 'ready') {
          // Back online: whatever happened meanwhile is reloaded once.
          if (retry > 0) {
            queryClient.invalidateQueries({ queryKey: ['chat'] });
            queryClient.invalidateQueries({ queryKey: ['community'] });
            queryClient.invalidateQueries({ queryKey: ['notifications'] });
          }
          retry = 0;
          return;
        }
        if (nudge.type === 'typing') {
          typingListeners.forEach((listener) => listener(nudge));
          return;
        }
        if (nudge.type === 'notifications') {
          queryClient.invalidateQueries({ queryKey: ['notifications'] });
        }
        if (nudge.type === 'unlock') {
          // The controller answered: the waiting unlock screen reloads the request at once.
          queryClient.invalidateQueries({ queryKey: ['access', 'request', nudge.requestId] });
        }
        if (nudge.type === 'community') {
          queryClient.invalidateQueries({ queryKey: ['community', nudge.buildingId] });
        }
        if (nudge.type === 'chat') {
          queryClient.invalidateQueries({ queryKey: ['chat', nudge.buildingId] });
          queryClient.invalidateQueries({
            queryKey: ['chat', 'conversation', nudge.conversationId],
          });
        }
      };
      line.onclose = (event) => {
        window.clearInterval(ping);
        if (stopped) return;
        retry += 1;
        // 4401: the token was refused (it lives 15 minutes); the next try gets a new one.
        const delay = Math.min(30_000, 1000 * 2 ** Math.min(retry, 5));
        timer = window.setTimeout(() => connect(event.code === 4401), delay);
      };
      // Some networks close silent connections; a small ping every 25 s keeps the line open.
      ping = window.setInterval(
        () => line?.readyState === WebSocket.OPEN && line.send('ping'),
        25_000,
      );
    }

    connect();
    return () => {
      stopped = true;
      openLine = null;
      window.clearInterval(ping);
      window.clearTimeout(timer);
      line?.close();
    };
  }, [signedIn, queryClient]);
}
