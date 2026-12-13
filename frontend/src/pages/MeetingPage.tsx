import { useCallback, useEffect, useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  StartAudio,
  useConnectionState,
  useLocalParticipant,
  useParticipants,
  useRoomContext,
} from "@livekit/components-react";
import { ConnectionState } from "livekit-client";
import {
  Mic,
  MicOff,
  Video,
  VideoOff,
  MonitorUp,
  Users,
  MessageSquare,
  PhoneOff,
  Copy,
  X,
  Sparkles,
  LoaderCircle,
} from "lucide-react";
import { api, meeting, copy, client } from "../services/api";
import { useEvents } from "../services/websocket";
import { useUI, type Panel } from "../stores/meeting";
import { Button } from "../components/ui/button";
import { Modal, duration } from "../components/ui/common";
import { Transcript, Composer } from "../components/meeting/ChatPanel";
import { VideoGrid, People } from "../components/meeting/VideoGrid";
import { WakeWordDetector } from "../components/meeting/WakeWordDetector";
import type { Connection, Devices, Profile } from "../types";
import "./room.css";
type Props = { m: Connection; devices: Devices; user: Profile };
function Timer({ start }: { start: string }) {
  const [seconds, tick] = useState(0);
  useEffect(() => {
    const id = setInterval(
      () =>
        tick(Math.max(0, Math.floor((Date.now() - Date.parse(start)) / 1000))),
      1000,
    );
    return () => clearInterval(id);
  }, [start]);
  return <span className="timer">{duration(seconds)}</span>;
}
const labels: Record<string, string> = {
  dispatching: "Connecting",
  joining: "Connecting",
  inactive: "Inactive",
  searching: "Searching the web",
  thinking: "Thinking",
  speaking: "Speaking",
  listening: "Listening",
  error: "Error",
};
export default function MeetingPage(props: Props) {
  const { m, devices: d } = props;
  const [error, set] = useState("");
  const nav = useNavigate();
  const leave = useCallback(() => {
    void client.invalidateQueries({ queryKey: ["history"] });
    nav("/", { replace: true });
  }, [nav]);
  return (
    <LiveKitRoom
      className="live"
      serverUrl={m.livekitUrl}
      token={m.livekitToken}
      audio={d.mic ? { deviceId: d.audioinput || undefined } : false}
      video={d.cam ? { deviceId: d.videoinput || undefined } : false}
      onDisconnected={leave}
      onError={() =>
        set(
          "Connection or device error. Check your network and media permissions.",
        )
      }
      onMediaDeviceFailure={() =>
        set("A media device is unavailable. Check permissions and retry.")
      }
    >
      <RoomAudioRenderer />
      <StartAudio label="Enable meeting audio" />
      <Room {...props} end={leave} error={error} clear={() => set("")} />
    </LiveKitRoom>
  );
}
function Room({
  m,
  devices: d,
  user,
  end,
  error,
  clear,
}: Props & { end: () => void; error: string; clear: () => void }) {
  const room = useRoomContext(),
    state = useConnectionState(),
    people = useParticipants();
  const {
    localParticipant: p,
    isMicrophoneEnabled: mic,
    isCameraEnabled: cam,
    isScreenShareEnabled: share,
    microphoneTrack,
  } = useLocalParticipant();
  const { unread, panel, open } = useUI(),
    [confirm, setConfirm] = useState(false),
    [wake, setWake] = useState(d.wake);
  const path = meeting(m.meetingId),
    host = m.role === "host";
  const events = useEvents(m.meetingId, user.firebaseUid, m.agentState, end);
  const { agent, show, status } = events;
  const inactive = agent === "inactive" || agent === "error",
    loading = agent === "dispatching" || agent === "joining";
  const next = useRef(0),
    cooldown = useRef(5);
  const [started] = useState(m.startedAt || new Date().toISOString());
  useEffect(() => {
    void api<{ status: string; cooldown: number }>(path + "/agent/status")
      .then((result) => {
        cooldown.current = result.cooldown;
        status(result.status);
      })
      .catch(() => {});
  }, [path, status]);
  useEffect(() => {
    if (d.audiooutput)
      void room
        .switchActiveDevice("audiooutput", d.audiooutput)
        .catch(() => show("Could not switch speakers."));
  }, [room, d, show]);
  async function run(action: () => Promise<unknown>) {
    try {
      await action();
    } catch (e) {
      show((e as Error).message);
    }
  }
  async function activate(trigger: string) {
    if (!inactive) return;
    if (Date.now() < next.current) {
      if (trigger === "manual") show("Wait a few seconds before retrying.");
      return;
    }
    next.current = Date.now() + cooldown.current * 1000;
    status("dispatching");
    try {
      const result = await api<{ cooldown: number }>(path + "/agent/activate", {
        trigger,
      });
      cooldown.current = result.cooldown;
    } catch (e) {
      show((e as Error).message);
      status("error");
    }
  }
  async function leave(all = false) {
    if (all) await api(path + "/end", {});
    else
      void api(path + "/leave?sid=" + encodeURIComponent(p.sid), {}).catch(
        () => {},
      );
    await room.disconnect();
    end();
  }
  const toggle = (k: Panel) => open(k);
  const media = microphoneTrack?.track?.mediaStreamTrack;
  return (
    <div className="room">
      <header className="row">
        <div className="flex gap-3 items-center min-w-0">
          <img src="/buddy.svg" alt="" width="33" />
          <h2 className="truncate">{m.title}</h2>
          <Timer start={started} />
        </div>
        <Button
          size="small"
          variant="outline"
          aria-label="Copy invite"
          onClick={() =>
            run(async () => {
              await copy(m.meetingCode);
              show("Invitation copied.");
            })
          }
        >
          <Copy />
          <span className="hidden sm:block">Copy invite</span>
        </Button>
      </header>
      <div className="room-info">
        {state !== ConnectionState.Connected && <span>Video {state}…</span>}
        {!events.connected && <span>Connecting to chat…</span>}
        {inactive && wake && mic && media && (
          <WakeWordDetector
            track={media}
            onWake={() => activate("wake_word")}
          />
        )}
        {!inactive && (
          <button className="accent" onClick={() => open("buddy")}>
            HelloBuddy · {labels[agent]} · Unmuted audio is shared with AI
          </button>
        )}
        {(events.notice || error) && (
          <button
            className="flex gap-2 items-center"
            onClick={() => {
              show("");
              clear();
            }}
          >
            {events.notice || error}
            <X />
          </button>
        )}
      </div>
      <div className="stage">
        <VideoGrid agent={labels[agent]} />
        {panel && (
          <aside className="side">
            <div className="row">
              <h2>
                {panel === "people"
                  ? "Participants (" + people.length + ")"
                  : panel === "chat"
                    ? "Meeting chat"
                    : "HelloBuddy"}
              </h2>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Close panel"
                onClick={() => open(null)}
              >
                <X />
              </Button>
            </div>
            {panel === "people" ? (
              <People participants={people} host={m.hostUid} />
            ) : panel === "chat" ? (
              <>
                <p className="text-sm">
                  Mention <strong className="accent">@hellobuddy</strong> to ask
                  AI.
                </p>
                <Transcript
                  messages={events.messages}
                  earlier={events.earlier}
                  more={events.more}
                />
                {events.failed.length > 0 && (
                  <Button
                    variant="ghost"
                    size="small"
                    disabled={!events.connected}
                    onClick={events.retryFailed}
                  >
                    Retry unsent messages ({events.failed.length})
                  </Button>
                )}
                {events.typing && <small>{events.typing} is typing…</small>}
                <Composer send={events.send} typing={events.notify} />
              </>
            ) : (
              <>
                <div className="buddy-avatar">
                  <img src="/buddy.svg" alt="" />
                  {labels[agent]}
                </div>
                <p className="text-sm">
                  Ask a question after the greeting. Say “Goodbye Buddy” to stop
                  listening. While active, Buddy processes unmuted microphones
                  with Deepgram and NVIDIA.
                </p>
                <label className="wake">
                  Listen for “Hello Buddy”
                  <input
                    type="checkbox"
                    checked={wake}
                    onChange={(e) => setWake(e.target.checked)}
                  />
                </label>
                {inactive ? (
                  <Button onClick={() => activate("manual")}>
                    {agent === "error" ? "Retry" : "Call HelloBuddy"}
                  </Button>
                ) : (
                  host && (
                    <Button
                      variant="outline"
                      onClick={() =>
                        run(() => api(path + "/agent/deactivate", {}))
                      }
                    >
                      Dismiss Buddy
                    </Button>
                  )
                )}
              </>
            )}
          </aside>
        )}
      </div>
      <footer className="controls">
        <Button
          variant={mic ? "outline" : "danger"}
          aria-label={mic ? "Mute" : "Unmute"}
          onClick={() =>
            run(() =>
              p.setMicrophoneEnabled(!mic, {
                deviceId: d.audioinput || undefined,
              }),
            )
          }
        >
          {mic ? <Mic /> : <MicOff />}
        </Button>
        <Button
          variant={cam ? "outline" : "danger"}
          aria-label={cam ? "Turn camera off" : "Turn camera on"}
          onClick={() =>
            run(() =>
              p.setCameraEnabled(!cam, { deviceId: d.videoinput || undefined }),
            )
          }
        >
          {cam ? <Video /> : <VideoOff />}
        </Button>
        <Button
          variant={share ? "primary" : "outline"}
          aria-label={share ? "Stop sharing" : "Share screen"}
          onClick={() => run(() => p.setScreenShareEnabled(!share))}
        >
          <MonitorUp />
          <span>{share ? "Stop" : "Share"}</span>
        </Button>
        <Button
          variant={panel === "people" ? "primary" : "outline"}
          aria-label="Participants"
          onClick={() => toggle("people")}
        >
          <Users />
          <span>{people.length}</span>
        </Button>
        <Button
          variant={panel === "chat" ? "primary" : "outline"}
          aria-label="Chat"
          onClick={() => toggle("chat")}
        >
          <MessageSquare />
          <span>Chat</span>
          {unread > 0 && <b>{unread}</b>}
        </Button>
        <Button
          variant="outline"
          className="buddy-control"
          aria-label="HelloBuddy"
          onClick={() => toggle("buddy")}
        >
          {loading ? <LoaderCircle className="animate-spin" /> : <Sparkles />}
          <span>Buddy</span>
        </Button>
        <Button
          variant="danger"
          aria-label="Leave"
          onClick={() => (host ? setConfirm(true) : void leave())}
        >
          <PhoneOff />
          <span>Leave</span>
        </Button>
      </footer>
      {confirm && (
        <Modal title="Leave meeting?" close={() => setConfirm(false)}>
          <p>
            You’re the host. You can leave the others connected or end the call
            for everyone.
          </p>
          <Button
            className="w-full mt-5"
            variant="danger"
            onClick={() => run(() => leave(true))}
          >
            End for everyone
          </Button>
          <Button
            variant="outline"
            className="mt-3 w-full"
            onClick={() => leave()}
          >
            Leave meeting
          </Button>
        </Modal>
      )}
    </div>
  );
}
