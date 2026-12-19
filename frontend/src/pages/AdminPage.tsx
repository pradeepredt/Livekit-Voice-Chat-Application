import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, Users, RefreshCw } from "lucide-react";
import { api } from "../services/api";
import { Button } from "../components/ui/button";
import { Modal } from "../components/ui/common";

type Person = { firebaseUid: string; displayName: string; email: string };
type EventRow = {
  kind: "llm" | "tool" | "stt" | "tts";
  at: string;
  traceId?: string;
  channel: string;
  milliseconds?: number;
  inputTokens?: number;
  outputTokens?: number;
  success?: boolean;
};
type Report = {
  calls: number;
  hosted: number;
  seconds: number;
  since?: string;
  asOf: string;
  disabled: boolean | null;
  protected: boolean;
  recent: EventRow[];
  stats: {
    sttMs: number;
    ttsMs: number;
    inputTokens: number;
    outputTokens: number;
    unknownTokens: number;
    llmRequests: number;
    toolCalls: number;
    toolFailures: number;
  };
};
type Trace = {
  id: string;
  spans: {
    name: string;
    service: string;
    start: number;
    duration: number;
    tags: Record<string, number | string | boolean>;
  }[];
};
const dateKey = (d: Date) =>
  [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("-");
function daysAgo(n: number) {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return dateKey(d);
}
function boundary(key: string, next = false) {
  const d = new Date(key + "T00:00:00");
  if (!Number.isFinite(+d)) return "";
  if (next) d.setDate(d.getDate() + 1);
  return d.toISOString();
}
const duration = (ms: number) =>
  ms < 60000 ? (ms / 1000).toFixed(1) + " s" : (ms / 60000).toFixed(2) + " min";
const num = (n: number) => n.toLocaleString();
const formatDate = (at: string) => new Date(at).toLocaleString();
const input = "rounded-lg border border-slate-700 bg-slate-950 p-2 min-w-0";
function description(e: EventRow) {
  if (e.kind === "llm")
    return e.inputTokens == null
      ? "Tokens unavailable"
      : e.inputTokens + " in · " + e.outputTokens + " out";
  if (e.kind === "tool")
    return e.success ? "Search succeeded" : "Search failed";
  return duration(e.milliseconds ?? 0);
}

export default function AdminPage({ actor }: { actor: string }) {
  const [trace, setTrace] = useState<string | null>(null);
  const [person, select] = useState<Person | null>(null);
  const [query, search] = useState(""),
    [skip, page] = useState(0);
  const users = useQuery({
    queryKey: ["directory", actor, query, skip],
    queryFn: () =>
      api<{ users: Person[]; more: boolean }>(
        "/admin/users?" + new URLSearchParams({ q: query, skip: String(skip) }),
      ),
    enabled: trace === null,
    retry: false,
    gcTime: 0,
  });
  return (
    <>
      <div className="row flex-wrap mb-7">
        <h1>Super admin</h1>
        <div className="flex gap-2">
          <Button
            variant={trace === null ? "primary" : "ghost"}
            onClick={() => setTrace(null)}
          >
            <Users />
            Users
          </Button>
          <Button
            variant={trace !== null ? "primary" : "ghost"}
            onClick={() => setTrace("")}
          >
            <Activity />
            Traces
          </Button>
        </div>
      </div>
      {trace !== null ? (
        <Traces actor={actor} id={trace} clear={() => setTrace("")} />
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(240px,1fr)_2.4fr]">
          <section className="panel min-w-0">
            <h2>Accounts</h2>
            <form
              className="my-4 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                search(
                  String(new FormData(e.currentTarget).get("q") || "").trim(),
                );
                page(0);
                select(null);
              }}
            >
              <input
                className={input + " flex-1"}
                name="q"
                maxLength={100}
                aria-label="Search accounts"
                placeholder="Name, email or UID"
              />
              <Button size="small">Find</Button>
            </form>
            {users.isPending && <p>Loading accounts…</p>}
            {users.error && <p role="alert">{users.error.message}</p>}
            {users.data?.users.length === 0 && <p>No matching accounts</p>}
            {users.data?.users.map((u) => (
              <button
                type="button"
                key={u.firebaseUid}
                onClick={() => select(u)}
                aria-pressed={person?.firebaseUid === u.firebaseUid}
                className="block w-full p-3 rounded-lg text-left hover:bg-slate-800 aria-pressed:bg-violet-500/20"
              >
                <strong>{u.displayName}</strong>
                <small className="block">{u.email || u.firebaseUid}</small>
              </button>
            ))}
            <div className="row mt-4">
              <Button
                size="small"
                variant="ghost"
                disabled={!skip}
                onClick={() => page(skip - 20)}
              >
                Previous
              </Button>
              <Button
                size="small"
                variant="ghost"
                disabled={!users.data?.more}
                onClick={() => page(skip + 20)}
              >
                Next
              </Button>
            </div>
          </section>
          {person ? (
            <Usage
              key={person.firebaseUid}
              actor={actor}
              user={person}
              inspect={setTrace}
            />
          ) : (
            <div className="panel text-center py-16">
              <h2>Select an account</h2>
              <p className="mt-2">
                Review calls, speech time, model tokens and web searches.
              </p>
            </div>
          )}
        </div>
      )}
    </>
  );
}

function Usage({
  actor,
  user,
  inspect,
}: {
  actor: string;
  user: Person;
  inspect: (id: string) => void;
}) {
  const [from, setFrom] = useState(() => daysAgo(6)),
    [to, setTo] = useState(() => daysAgo(0));
  const [confirm, toggle] = useState(false),
    [busy, wait] = useState(false),
    [error, show] = useState("");
  const start = boundary(from),
    end = boundary(to, true),
    valid = !!start && !!end && start < end && to <= daysAgo(0);
  const report = useQuery({
    queryKey: ["usage", actor, user.firebaseUid, start, end],
    queryFn: () =>
      api<Report>(
        "/admin/usage?" +
          new URLSearchParams({ uid: user.firebaseUid, start, end }),
      ),
    enabled: valid,
    retry: false,
    gcTime: 0,
  });
  const data = report.data,
    s = data?.stats;
  const missing = !data?.since || end <= data.since;
  return (
    <section className="min-w-0 grid gap-5">
      <div className="panel">
        <div className="row flex-wrap">
          <h2>{user.displayName}</h2>
          <Button
            variant="ghost"
            size="small"
            disabled={!valid || report.isFetching}
            onClick={() => report.refetch()}
          >
            <RefreshCw />
            Refresh
          </Button>
        </div>
        <p>{user.email}</p>
        <small>UID {user.firebaseUid}</small>
        <div className="flex flex-wrap gap-2 my-4">
          {[1, 7, 30, 90].map((n) => (
            <Button
              size="small"
              variant="outline"
              key={n}
              onClick={() => {
                setFrom(daysAgo(n - 1));
                setTo(daysAgo(0));
              }}
            >
              {n === 1 ? "Today" : "Last " + n + " days"}
            </Button>
          ))}
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label>
            From
            <input
              className={input + " block"}
              type="date"
              value={from}
              max={to}
              onChange={(e) => setFrom(e.target.value)}
            />
          </label>
          <label>
            Through
            <input
              className={input + " block"}
              type="date"
              value={to}
              min={from}
              max={daysAgo(0)}
              onChange={(e) => setTo(e.target.value)}
            />
          </label>
          <small>{Intl.DateTimeFormat().resolvedOptions().timeZone}</small>
        </div>
      </div>
      {!valid ? (
        <p>Choose a valid date range ending today or earlier.</p>
      ) : report.error ? (
        <p role="alert">{report.error.message}</p>
      ) : !data || !s ? (
        <p>Loading usage…</p>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {[
              ["Calls attended", num(data.calls)],
              ["Hosted", num(data.hosted)],
              ["Time in calls", duration(data.seconds * 1000)],
              ["STT audio", duration(s.sttMs)],
              ["TTS audio", duration(s.ttsMs)],
              ["Model requests", num(s.llmRequests)],
              ["Input tokens", num(s.inputTokens)],
              ["Output tokens", num(s.outputTokens)],
              ["Tool calls", num(s.toolCalls)],
            ].map(([label, value], i) => (
              <div
                className="rounded-xl border border-slate-700 p-4 bg-slate-900"
                key={label}
              >
                <small>{label}</small>
                <h2 className="mt-1">{i >= 3 && missing ? "—" : value}</h2>
              </div>
            ))}
          </div>
          <div>
            <p>
              Each meeting counts once per range. Speech time measures
              microphone audio submitted and assistant audio generated for this
              user. The shared greeting is excluded.
            </p>
            <p>
              Through {formatDate(data.asOf)}.{" "}
              {data.since &&
                "AI tracking began " + formatDate(data.since) + "."}{" "}
              {missing
                ? "No AI measurements for this period."
                : data.since && start < data.since
                  ? "AI totals cover only part of this range."
                  : ""}
            </p>
            {!!s.unknownTokens && (
              <p className="text-amber-300">
                Token totals exclude {s.unknownTokens} model requests without
                reported usage.
              </p>
            )}
            {!!s.toolFailures && <p>{s.toolFailures} tool calls failed.</p>}
          </div>
          <div className="panel">
            <h2 className="mb-3">Recent AI activity</h2>
            {!data.recent.length && <p>No recorded events in this range.</p>}
            {data.recent.map((e, i) => (
              <div
                key={i}
                className="row flex-wrap border-t border-slate-700 py-3"
              >
                <div>
                  <strong>
                    {e.kind.toUpperCase()} · {e.channel}
                  </strong>
                  <small className="block">{formatDate(e.at)}</small>
                </div>
                <span>{description(e)}</span>
                {e.traceId && (
                  <button
                    className="accent"
                    onClick={() => inspect(e.traceId!)}
                  >
                    Inspect trace
                  </button>
                )}
              </div>
            ))}
          </div>
          <div className="panel row flex-wrap">
            <h2>
              {data.protected
                ? "Protected administrator"
                : data.disabled === null
                  ? "Account status unavailable"
                  : data.disabled
                    ? "Account disabled"
                    : "Account enabled"}
            </h2>
            {!data.protected && data.disabled !== null && (
              <Button
                variant="outline"
                onClick={() => {
                  show("");
                  toggle(true);
                }}
              >
                {data.disabled ? "Enable" : "Disable"} account
              </Button>
            )}
          </div>
          {confirm && (
            <Modal
              title={data.disabled ? "Enable account" : "Disable account"}
              close={() => toggle(false)}
            >
              <p>{user.email || user.firebaseUid}</p>
              <p className="my-3">
                Disabling blocks new authenticated requests. Open calls and
                sockets may continue.
              </p>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const reason = String(
                    new FormData(e.currentTarget).get("reason"),
                  );
                  wait(true);
                  try {
                    await api("/admin/account", {
                      uid: user.firebaseUid,
                      disabled: !data.disabled,
                      reason,
                    });
                    toggle(false);
                    await report.refetch();
                  } catch (err) {
                    show((err as Error).message);
                  } finally {
                    wait(false);
                  }
                }}
              >
                <label>
                  Reason for change
                  <input name="reason" required minLength={3} maxLength={240} />
                </label>
                {error && <p role="alert">{error}</p>}
                <Button disabled={busy} className="mt-4">
                  Confirm change
                </Button>
              </form>
            </Modal>
          )}
        </>
      )}
    </section>
  );
}

function Traces({
  actor,
  id,
  clear,
}: {
  actor: string;
  id: string;
  clear: () => void;
}) {
  const [service, choose] = useState("hellobuddy-api");
  const traces = useQuery({
    queryKey: ["traces", actor, service, id],
    queryFn: () =>
      api<Trace[]>(
        "/admin/traces?" +
          new URLSearchParams(id ? { traceId: id } : { service }),
      ),
    retry: false,
    gcTime: 0,
  });
  return (
    <section className="panel">
      <div className="row flex-wrap mb-5">
        <h2>{id ? "Execution trace" : "Recent traces · last hour"}</h2>
        {id ? (
          <Button size="small" variant="ghost" onClick={clear}>
            All traces
          </Button>
        ) : (
          <select
            aria-label="Trace service"
            className={input}
            value={service}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="hellobuddy-api">Application API</option>
            <option value="hellobuddy-agent">Voice agent</option>
          </select>
        )}
        <Button size="small" variant="ghost" onClick={() => traces.refetch()}>
          <RefreshCw />
          Refresh
        </Button>
      </div>
      {traces.isPending && <p>Loading traces…</p>}
      {traces.error && <p role="alert">{traces.error.message}</p>}
      {!traces.data?.length && traces.isSuccess && (
        <p>
          No matching traces. Recent events can take a few seconds to arrive.
          Local traces expire when Jaeger restarts.
        </p>
      )}
      {traces.data?.map((t) => {
        const first = t.spans[0];
        if (!first) return null;
        const total = Math.max(
          1,
          ...t.spans.map((s) => s.start + s.duration - first.start),
        );
        return (
          <details
            key={t.id}
            open={!!id}
            className="py-4 border-t border-slate-700"
          >
            <summary className="cursor-pointer break-all">
              {first.name} · {(total / 1000).toFixed(1)} ms ·{" "}
              {formatDate(new Date(first.start / 1000).toISOString())}
            </summary>
            <small>{t.id}</small>
            {t.spans.map((s, i) => (
              <div key={i} className="mt-4">
                <div className="row flex-wrap">
                  <strong>{s.name}</strong>
                  <small>
                    {s.service} · {(s.duration / 1000).toFixed(1)} ms
                  </small>
                </div>
                <div className="bg-slate-800 rounded my-2">
                  <div
                    className="bg-violet-400 rounded h-2"
                    style={{
                      marginLeft: (100 * (s.start - first.start)) / total + "%",
                      width: (100 * s.duration) / total + "%",
                    }}
                  />
                </div>
                <small>
                  {Object.entries(s.tags)
                    .map(([k, v]) => k + " " + v)
                    .join(" · ")}
                </small>
              </div>
            ))}
          </details>
        );
      })}
    </section>
  );
}
