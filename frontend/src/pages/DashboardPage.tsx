import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  History,
  LogOut,
  Video,
  Keyboard,
  Plus,
} from "lucide-react";
import { Button } from "../components/ui/button";
import { Avatar, Brand, Modal } from "../components/ui/common";
import { api, client } from "../services/api";
import { resend, logout } from "../services/firebase";
import { MeetingList } from "./HistoryPage";
import type { Connection, Profile } from "../types";

export function Shell({ user: u }: { user: Profile }) {
  const [open, set] = useState(false),
    [name, setName] = useState(u.displayName),
    [info, show] = useState("");
  return (
    <>
      <header className="appbar">
        <div className="row wrap">
          <Brand />
          <div className="flex items-center gap-4">
            {u.isAdmin && (
              <NavLink className="nav" to="/admin">
                Admin
              </NavLink>
            )}
            <NavLink className="nav" to="/history">
              <History />
              History
            </NavLink>
            <button
              className="flex items-center gap-2"
              aria-label="My profile"
              onClick={() => set(true)}
            >
              <Avatar name={u.displayName} photo={u.photoURL} />
              <span className="hidden sm:block truncate max-w-40">
                {u.displayName}
              </span>
            </button>
          </div>
        </div>
      </header>
      <main className="wrap py-10">
        <Outlet />
      </main>
      {open && (
        <Modal title="My profile" close={() => set(false)}>
          <p className="mb-4">{u.email}</p>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await api("/users/me", { displayName: name }, "PATCH");
                await client.invalidateQueries({ queryKey: ["me"] });
                set(false);
              } catch (err) {
                show((err as Error).message);
              }
            }}
          >
            <label>
              Display name
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={64}
                required
              />
            </label>
            <Button className="w-full mt-5">Save changes</Button>
          </form>
          {!u.emailVerified && (
            <Button
              variant="ghost"
              onClick={() =>
                resend()
                  .then(() => show("Verification sent. Check your inbox."))
                  .catch(() => show("Please try again later."))
              }
            >
              Resend verification email
            </Button>
          )}
          <p role="status">{info}</p>
          <Button variant="ghost" onClick={logout}>
            <LogOut />
            Sign out
          </Button>
        </Modal>
      )}
    </>
  );
}
export function Dashboard({ user }: { user: Profile }) {
  const navigate = useNavigate();
  const [code, change] = useState(""),
    [open, set] = useState(false),
    [error, show] = useState(""),
    [busy, wait] = useState(false);
  return (
    <>
      <h1>Welcome back, {user.displayName.split(" ")[0]}</h1>
      <p className="mt-2 mb-8">Start a conversation or join your team.</p>
      {!user.emailVerified && (
        <p className="mb-6 text-sm">
          Check your inbox to verify your email. You can resend the link from
          your profile.
        </p>
      )}
      <div className="actions">
        <button
          className="new-call"
          onClick={() => {
            show("");
            set(true);
          }}
        >
          <span>
            <Video />
            New meeting
          </span>
          <Plus />
        </button>
        <form
          className="panel"
          onSubmit={(e) => {
            e.preventDefault();
            const match = code
              .trim()
              .toLowerCase()
              .match(
                /^(?:https?:\/\/[^/]+\/join\/)?([a-z0-9]{3}-[a-z0-9]{4}-[a-z0-9]{3})\/?(?:[?#].*)?$/,
              );
            if (match) navigate("/join/" + match[1]);
            else show("Enter a code like abc-defg-hij or an invitation link.");
          }}
        >
          <h2>Join a meeting</h2>
          <div className="flex gap-3 mt-4">
            <div className="field flex-1 min-w-0">
              <Keyboard />
              <input
                aria-label="Meeting code or link"
                placeholder="Enter meeting code or link"
                required
                value={code}
                onChange={(e) => change(e.target.value)}
              />
            </div>
            <Button>Join</Button>
          </div>
          {!open && error && <p className="error">{error}</p>}
        </form>
      </div>
      <div className="row mt-12 mb-5">
        <h2>Recent meetings</h2>
        <Link className="nav" to="/history">
          View all <ArrowRight />
        </Link>
      </div>
      <MeetingList recent />
      {open && (
        <Modal
          title="New meeting"
          close={() => {
            show("");
            set(false);
          }}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              wait(true);
              try {
                const m = await api<Connection>("/meetings", {
                  title: new FormData(e.currentTarget).get("title"),
                });
                navigate("/join/" + m.meetingCode);
              } catch (err) {
                show((err as Error).message);
              } finally {
                wait(false);
              }
            }}
          >
            <label>
              Meeting title
              <input
                name="title"
                required
                maxLength={100}
                defaultValue={user.displayName.split(" ")[0] + "’s meeting"}
              />
            </label>
            {error && <p className="error">{error}</p>}
            <Button disabled={busy} className="w-full mt-6">
              Continue to preview
              <ArrowRight />
            </Button>
          </form>
        </Modal>
      )}
    </>
  );
}
