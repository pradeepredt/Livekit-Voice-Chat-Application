import { useState, useEffect, useRef, lazy, Suspense } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Mic,
  MicOff,
  Video,
  VideoOff,
  ArrowLeft,
  Copy,
  AudioLines,
} from "lucide-react";
import type { Connection, Devices, Profile } from "../types";
import { api, copy } from "../services/api";
import { Button } from "../components/ui/button";
import { Brand, Avatar, Spin } from "../components/ui/common";
import "./room.css";
const Room = lazy(() => import("./MeetingPage"));
export default function PreJoin({ user }: { user: Profile }) {
  const code = useParams().code!;
  const { data: m, error } = useQuery({
    queryKey: ["join", code],
    queryFn: () => api<Connection>("/meetings/join", { meetingCode: code }),
    retry: false,
  });
  const [devices, set] = useState<Devices>({
    mic: false,
    cam: false,
    wake: false,
    audioinput: "",
    videoinput: "",
    audiooutput: "",
  });
  const [live, enter] = useState<Connection>(),
    [options, update] = useState<MediaDeviceInfo[]>([]),
    [notice, show] = useState(""),
    [busy, wait] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const { mic, cam, videoinput, audioinput } = devices;
  useEffect(() => {
    if (live || !m) return;
    let cancelled = false;
    const tracks: MediaStreamTrack[] = [];
    const media = navigator.mediaDevices;
    const refresh = () =>
      media
        ?.enumerateDevices()
        .then((devices) => {
          if (!cancelled) update(devices);
        })
        .catch(() => {});
    refresh();
    media?.addEventListener("devicechange", refresh);
    async function preview(kind: "mic" | "cam", id: string) {
      try {
        const constraints = id ? { deviceId: { exact: id } } : true;
        const stream = await media.getUserMedia(
          kind === "cam" ? { video: constraints } : { audio: constraints },
        );
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        tracks.push(...stream.getTracks());
        if (kind === "cam" && video.current) video.current.srcObject = stream;
        refresh();
      } catch {
        if (!cancelled) {
          show("Device unavailable. Check permissions or join with it off.");
          set((prev) => ({ ...prev, [kind]: false }));
        }
      }
    }
    if (cam) void preview("cam", videoinput);
    if (mic) void preview("mic", audioinput);
    return () => {
      cancelled = true;
      tracks.forEach((t) => t.stop());
      media?.removeEventListener("devicechange", refresh);
    };
  }, [cam, mic, videoinput, audioinput, live, m]);
  if (live)
    return (
      <Suspense
        fallback={
          <div className="center">
            <Spin />
          </div>
        }
      >
        <Room m={live} devices={devices} user={user} />
      </Suspense>
    );
  return (
    <main className="wrap py-7">
      <div className="row">
        <Brand />
        <Link to="/" className="nav">
          <ArrowLeft />
          Dashboard
        </Link>
      </div>
      {error ? (
        <p role="alert" className="error">
          {error.message}
        </p>
      ) : !m ? (
        <Spin />
      ) : (
        <div className="prejoin">
          <section>
            <div className="preview">
              {cam ? (
                <video ref={video} autoPlay muted playsInline />
              ) : (
                <Avatar name={user.displayName} photo={user.photoURL} />
              )}
              <div className="preview-buttons">
                {(["mic", "cam"] as const).map((k) => (
                  <Button
                    key={k}
                    variant={devices[k] ? "outline" : "danger"}
                    size="icon"
                    aria-label={
                      (devices[k] ? "Disable " : "Enable ") +
                      (k === "mic" ? "microphone" : "camera")
                    }
                    onClick={() => {
                      show("");
                      set({ ...devices, [k]: !devices[k] });
                    }}
                  >
                    {k === "mic" ? (
                      mic ? (
                        <Mic />
                      ) : (
                        <MicOff />
                      )
                    ) : cam ? (
                      <Video />
                    ) : (
                      <VideoOff />
                    )}
                  </Button>
                ))}
              </div>
            </div>
            <div className="devices">
              {(["audioinput", "videoinput", "audiooutput"] as const).map(
                (kind, i) =>
                  i === 2 &&
                  !("setSinkId" in HTMLMediaElement.prototype) ? null : (
                    <label key={kind}>
                      {["Microphone", "Camera", "Speaker"][i]}
                      <select
                        value={devices[kind]}
                        onChange={(e) =>
                          set({ ...devices, [kind]: e.target.value })
                        }
                      >
                        <option value="">System default</option>
                        {options
                          .filter((d) => d.kind === kind && d.deviceId)
                          .map((d, j) => (
                            <option key={d.deviceId} value={d.deviceId}>
                              {d.label || "Device " + (j + 1)}
                            </option>
                          ))}
                      </select>
                    </label>
                  ),
              )}
            </div>
          </section>
          <section>
            <h1>{m.title}</h1>
            <button
              className="nav mt-3 mb-5"
              onClick={() =>
                copy(code)
                  .then(() => show("Invitation copied."))
                  .catch(() => show(location.href))
              }
            >
              <Copy />
              {code}
            </button>
            <p>
              Joining as{" "}
              <strong className="text-white">{user.displayName}</strong>
            </p>
            <label className="wake">
              <AudioLines /> Listen for “Hello Buddy”{" "}
              <input
                type="checkbox"
                checked={devices.wake}
                onChange={(e) => set({ ...devices, wake: e.target.checked })}
              />
            </label>
            <p className="text-sm">
              Wake detection runs on this device while unmuted. When anyone
              calls Buddy, the assistant processes unmuted microphones using
              Deepgram and NVIDIA.
            </p>
            {notice && (
              <p role="status" className="mt-4">
                {notice}
              </p>
            )}
            <Button
              className="mt-6 w-full"
              disabled={busy}
              onClick={async () => {
                wait(true);
                try {
                  enter(
                    await api<Connection>("/meetings/join", {
                      meetingCode: code,
                    }),
                  );
                } catch (err) {
                  show((err as Error).message);
                } finally {
                  wait(false);
                }
              }}
            >
              Join meeting
            </Button>
          </section>
        </div>
      )}
    </main>
  );
}
