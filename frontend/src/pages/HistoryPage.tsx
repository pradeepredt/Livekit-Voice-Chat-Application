import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  useInfiniteQuery,
  useQuery,
  type InfiniteData,
} from "@tanstack/react-query";
import {
  ArrowLeft,
  ChevronRight,
  Video,
  Clock,
  MessagesSquare,
  Users,
  Search,
  Sparkles,
} from "lucide-react";
import { Avatar, date, time, duration, Spin } from "../components/ui/common";
import { Button } from "../components/ui/button";
import { Transcript } from "../components/meeting/ChatPanel";
import { api, meeting } from "../services/api";
import type { Meeting, Member, Message } from "../types";
export function MeetingList({ recent = false, q = "", day = "" }) {
  const params = new URLSearchParams({ q, size: recent ? "4" : "15" });
  if (day) {
    const date = new Date(day + "T00:00:00");
    params.set("start", date.toISOString());
    date.setDate(date.getDate() + 1);
    params.set("end", date.toISOString());
  }
  const list = useInfiniteQuery<
    Meeting[],
    Error,
    InfiniteData<Meeting[]>,
    readonly unknown[],
    number
  >({
    queryKey: ["history", recent, q, day],
    initialPageParam: 0,
    refetchInterval: (query) =>
      query.state.data?.pages.some((items) =>
        items.some((item) => item.status === "ending"),
      )
        ? 1500
        : false,
    queryFn: ({ pageParam }) =>
      api<Meeting[]>("/meetings/history?" + params + "&skip=" + pageParam),
    getNextPageParam: (items, _, offset) =>
      items.length < 15 ? undefined : offset + 15,
  });
  if (list.error) return <p className="error">{list.error.message}</p>;
  if (!list.data) return <Spin />;
  return (
    <div className="panel list">
      {!list.data.pages[0].length && (
        <div className="empty">
          <Video />
          {q || day
            ? "No meetings match your filters."
            : "Your meetings will appear here."}
        </div>
      )}
      {list.data.pages.flat().map((m) => (
        <Link
          key={m.meetingId}
          to={"/history/" + m.meetingId}
          className="meeting-row"
        >
          <span className="icon-box">
            <Video />
          </span>
          <div className="flex-1 min-w-0">
            <h3 className="truncate">{m.title}</h3>
            <p>
              {date(m.createdAt)} · {time(m.startedAt || m.createdAt)}{" "}
              {m.endedAt && " – " + time(m.endedAt)}
            </p>
            {!recent && (
              <p className="mt-1">
                Hosted by {m.hostName}
                {m.names.length > 0 && " · " + m.names.join(", ")}
              </p>
            )}
          </div>
          <div className="stats">
            {m.agentUsed && (
              <Sparkles aria-label="AI used" className="accent" />
            )}
            <span>
              <Clock />
              {m.status === "active" ? "Live" : duration(m.durationSeconds)}
            </span>
            <span>
              <Users />
              {m.participantCount}
            </span>
            <span>
              <MessagesSquare />
              {m.messageCount}
            </span>
          </div>
          <ChevronRight />
        </Link>
      ))}
      {list.hasNextPage && (
        <Button variant="ghost" onClick={() => list.fetchNextPage()}>
          Show more
        </Button>
      )}
    </div>
  );
}
export function History() {
  const [q, search] = useState(""),
    [day, setDay] = useState("");
  return (
    <>
      <Link className="nav mb-6" to="/">
        <ArrowLeft />
        Dashboard
      </Link>
      <h1>Meeting history</h1>
      <div className="filters my-6">
        <div className="field">
          <Search />
          <input
            placeholder="Search meetings"
            aria-label="Search meetings"
            type="search"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </div>
        <input
          aria-label="Meeting date"
          type="date"
          value={day}
          onChange={(e) => setDay(e.target.value)}
        />
      </div>
      <MeetingList q={q} day={day} />
    </>
  );
}
export function Details() {
  const id = useParams().id!,
    path = meeting(id);
  const { data: m, error } = useQuery({
    queryKey: [path],
    refetchInterval: (query) =>
      query.state.data?.status === "ending" ? 1500 : false,
    queryFn: () => api<Meeting>(path),
  });
  const people = useQuery({
    queryKey: [path, "people"],
    queryFn: () => api<Member[]>(path + "/participants"),
  });
  const chat = useInfiniteQuery({
    queryKey: [path, "messages"],
    initialPageParam: "",
    queryFn: ({ pageParam }) =>
      api<Message[]>(path + "/messages?before=" + pageParam),
    getNextPageParam: (items) =>
      items.length === 50 ? items[0].messageId : undefined,
  });
  if (error) return <p role="alert">{error.message}</p>;
  if (!m) return <Spin />;
  return (
    <>
      <Link className="nav mb-6" to="/history">
        <ArrowLeft />
        Meeting history
      </Link>
      <div className="row">
        <h1>{m.title}</h1>
        {m.status === "active" && (
          <Button asChild>
            <Link to={"/join/" + m.meetingCode}>Rejoin</Link>
          </Button>
        )}
      </div>
      <p className="mt-3 mb-7">
        {date(m.createdAt)} · {time(m.startedAt || m.createdAt)}{" "}
        {m.endedAt &&
          " – " + time(m.endedAt) + " · " + duration(m.durationSeconds)}{" "}
        · Hosted by {m.hostName}
        {m.agentUsed && " · HelloBuddy used"}
      </p>
      <div className="details">
        <section className="panel">
          <h2>Participants ({m.participantCount})</h2>
          {people.error?.message}
          {[...new Map(people.data?.map((p) => [p.userId, p])).values()].map(
            (p) => (
              <div className="person" key={p.userId}>
                <Avatar name={p.displayName} photo={p.photoURL} />
                {p.displayName}{" "}
                {p.role === "host" && <b className="tag">Host</b>}
              </div>
            ),
          )}
        </section>
        <section className="panel">
          <h2>Chat history ({m.messageCount})</h2>
          {chat.error?.message}
          {chat.data ? (
            <Transcript
              messages={[...chat.data.pages].reverse().flat()}
              more={chat.hasNextPage}
              earlier={() => chat.fetchNextPage()}
            />
          ) : (
            <Spin />
          )}
        </section>
      </div>
    </>
  );
}
