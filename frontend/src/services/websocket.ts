import { useCallback, useEffect, useRef, useState } from "react";
import type { Message } from "../types";
import { api, ApiError, meeting } from "./api";
import { useUI } from "../stores/meeting";
const base = import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000/api/v1";
const merge = (a: Message[], b: Message[]) =>
  [...new Map([...a, ...b].map((m) => [m.messageId, m])).values()].sort(
    (a, b) => Date.parse(a.createdAt) - Date.parse(b.createdAt),
  );
export function useEvents(
  mid: string,
  uid: string,
  initial: string,
  end: () => void,
) {
  const path = meeting(mid),
    socket = useRef<WebSocket | null>(null),
    sent = useRef(0),
    outbox = useRef(new Map<string, string>());
  const [failed, fail] = useState<string[]>([]);
  const [messages, set] = useState<Message[]>([]),
    [more, page] = useState(false),
    [agent, status] = useState(initial),
    [connected, online] = useState(false),
    [notice, show] = useState(""),
    [typing, type] = useState(""),
    [ai, busy] = useState(false);
  const deliver = useCallback((id: string, text: string) => {
    if (socket.current?.readyState === 1)
      socket.current.send(
        JSON.stringify({
          type: "chat.send",
          data: { content: text, clientId: id },
        }),
      );
  }, []);
  useEffect(() => {
    let stopped = false,
      attempt = 0,
      retry = 0,
      timer = 0,
      last = "",
      loaded = false;
    const pending = outbox.current;
    function reconnect() {
      if (stopped) return;
      online(false);
      retry = window.setTimeout(connect, Math.min(8000, 600 * 2 ** attempt++));
    }
    async function connect() {
      try {
        const { ticket } = await api<{ ticket: string }>(
          path + "/ws-ticket",
          {},
        );
        if (stopped) return;
        const ws = new WebSocket(base + "/ws" + path + "?ticket=" + ticket);
        socket.current = ws;
        ws.onclose = reconnect;
        ws.onopen = async () => {
          try {
            let cursor = last;
            const batch: Message[] = [];
            do {
              const items = await api<Message[]>(
                path + "/messages" + (cursor ? "?after=" + cursor : ""),
              );
              batch.push(...items);
              if (!cursor) {
                page(items.length === 50);
                break;
              }
              if (items.length < 50) break;
              cursor = items[items.length - 1].messageId;
            } while (!stopped);
            if (stopped || ws.readyState !== 1) return;
            if (batch.length) last = batch[batch.length - 1].messageId;
            set((old) => merge(batch, old));
            loaded = true;
            online(true);
            attempt = 0;
            pending.forEach((text, id) => deliver(id, text));
          } catch {
            ws.close();
          }
        };
        ws.onmessage = (e) => {
          const { type: event, data } = JSON.parse(e.data);
          if (event === "meeting.ended") {
            stopped = true;
            end();
          }
          if (event === "chat.message" || event === "chat.ack") {
            if (data.senderId === uid) {
              pending.delete(data.clientId);
              fail((ids) => ids.filter((id) => id !== data.clientId));
            } else if (event === "chat.message") type("");
            set((old) => merge(old, [data]));
            if (loaded) last = data.messageId;
            if (event === "chat.message" && data.senderId !== uid)
              useUI.getState().receive();
          }
          if (event === "agent.status" || event === "agent.activated")
            status(data.status);
          if (event === "agent.typing") busy(data.active);
          if (event === "agent.error" || event === "error") {
            show(data.message);
            if (data.clientId)
              fail((ids) => [...new Set([...ids, data.clientId])]);
          }
          if (event === "chat.typing" && data.uid !== uid) {
            type(data.name);
            clearTimeout(timer);
            timer = window.setTimeout(() => type(""), 2400);
          }
        };
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) {
          end();
          return;
        }
        reconnect();
      }
    }
    void connect();
    return () => {
      stopped = true;
      clearTimeout(retry);
      clearTimeout(timer);
      socket.current?.close();
      useUI.getState().reset();
    };
  }, [mid, uid, path, end, deliver]);
  function retryFailed() {
    for (const id of failed) {
      const text = outbox.current.get(id);
      if (text) deliver(id, text);
    }
    show("");
    fail([]);
  }
  function send(text: string) {
    const id = crypto.randomUUID();
    outbox.current.set(id, text);
    deliver(id, text);
  }
  function notify() {
    if (socket.current?.readyState === 1 && Date.now() - sent.current > 1600) {
      socket.current.send(JSON.stringify({ type: "chat.typing" }));
      sent.current = Date.now();
    }
  }
  async function earlier() {
    try {
      const items = await api<Message[]>(
        path + "/messages?before=" + messages[0].messageId,
      );
      set((old) => merge(items, old));
      page(items.length === 50);
    } catch (e) {
      show((e as Error).message);
    }
  }
  return {
    failed,
    retryFailed,
    agent,
    status,
    connected,
    notice,
    show,
    typing: ai ? "HelloBuddy" : typing,
    messages,
    more,
    earlier,
    send,
    notify,
  };
}
