import { useEffect, useRef, useState } from "react";
import { Send, MessagesSquare } from "lucide-react";
import { Button } from "../ui/button";
import { Avatar, time } from "../ui/common";
import type { Message } from "../../types";
export function Transcript({
  messages,
  earlier,
  more,
}: {
  messages: Message[];
  earlier: () => void;
  more: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null),
    bottom = useRef(true);
  useEffect(() => {
    const el = ref.current;
    if (el && bottom.current) el.scrollTop = el.scrollHeight;
  }, [messages]);
  return (
    <div
      className="transcript"
      ref={ref}
      onScroll={(e) => {
        const el = e.currentTarget;
        bottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
      }}
    >
      {more && (
        <Button
          variant="ghost"
          size="small"
          onClick={() => {
            bottom.current = false;
            earlier();
          }}
        >
          Load earlier messages
        </Button>
      )}
      {!messages.length && (
        <div className="empty">
          <MessagesSquare />
          No messages yet
        </div>
      )}
      {messages.map((m) => (
        <article key={m.messageId}>
          {m.senderType === "assistant" ? (
            <img className="size-9" alt="" src="/buddy.svg" />
          ) : (
            <Avatar name={m.senderName} photo={m.photoURL} />
          )}
          <div className="min-w-0">
            <strong>{m.senderName}</strong>{" "}
            {m.senderType === "assistant" && <b className="tag">AI</b>}{" "}
            <small>{time(m.createdAt)}</small>
            <p>
              {m.content.split(/((?<![\w@])@hellobuddy(?!\w))/gi).map((s, i) =>
                i % 2 ? (
                  <strong className="accent" key={i}>
                    {s}
                  </strong>
                ) : (
                  s
                ),
              )}
            </p>
            {m.sources
              .filter((s) => /^https?:\/\//.test(s.url))
              .map((s) => (
                <a
                  key={s.url}
                  className="block mt-1"
                  href={s.url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {s.title} ↗
                </a>
              ))}
          </div>
        </article>
      ))}
    </div>
  );
}
export function Composer({
  send,
  typing,
}: {
  send: (msg: string) => void;
  typing: () => void;
}) {
  const [draft, set] = useState("");
  return (
    <form
      className="field"
      onSubmit={(e) => {
        e.preventDefault();
        if (draft.trim()) {
          send(draft.trim());
          set("");
        }
      }}
    >
      <input
        value={draft}
        onChange={(e) => {
          set(e.target.value);
          typing();
        }}
        maxLength={4000}
        placeholder="Message everyone"
        aria-label="Message everyone"
      />
      <button disabled={!draft.trim()} aria-label="Send">
        <Send />
      </button>
    </form>
  );
}
