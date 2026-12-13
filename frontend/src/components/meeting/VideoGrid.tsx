import {
  useTracks,
  useIsSpeaking,
  useConnectionQualityIndicator,
  VideoTrack,
  isTrackReference,
} from "@livekit/components-react";
import { Track, type Participant } from "livekit-client";
import { MicOff, Signal } from "lucide-react";
import { Avatar } from "../ui/common";
type Ref = ReturnType<typeof useTracks>[number];
function Tile({ track, agent }: { track: Ref; agent: string }) {
  const p = track.participant;
  const speaking = useIsSpeaking(p),
    { quality } = useConnectionQualityIndicator({ participant: p });
  const buddy = p.identity.startsWith("buddy:"),
    share = track.source === Track.Source.ScreenShare;
  return (
    <div
      className={
        "tile " + (speaking ? "speaking " : "") + (share ? "share" : "")
      }
    >
      {buddy ? (
        <div className="buddy-avatar">
          <img src="/buddy.svg" alt="" />
          {agent}
        </div>
      ) : isTrackReference(track) && !track.publication.isMuted ? (
        <VideoTrack
          trackRef={track}
          className={p.isLocal && !share ? "mirror" : ""}
        />
      ) : (
        <Avatar name={p.name || "Participant"} />
      )}
      <span className="tile-label">
        {!p.isMicrophoneEnabled && !share && <MicOff />}
        {p.name}
        {p.isLocal ? " (you)" : ""}
        {share ? " · Screen" : ""}
      </span>
      <span className={"signal " + quality} title={"Connection " + quality}>
        <Signal />
      </span>
    </div>
  );
}
export function VideoGrid({ agent }: { agent: string }) {
  const tracks = useTracks(
    [
      { source: Track.Source.Camera, withPlaceholder: true },
      { source: Track.Source.ScreenShare, withPlaceholder: false },
    ],
    { onlySubscribed: false },
  );
  const count = tracks.length;
  return (
    <div className={"tiles " + (count < 2 ? "solo" : count > 4 ? "many" : "")}>
      {tracks.map((t) => (
        <Tile key={t.participant.identity + t.source} track={t} agent={agent} />
      ))}
    </div>
  );
}
export function People({
  participants,
  host,
}: {
  participants: Participant[];
  host: string;
}) {
  return participants.map((p) => (
    <div key={p.identity} className="person">
      <Avatar name={p.name || "Guest"} />
      {p.name} {p.isLocal ? " (you)" : ""}
      {p.identity === "u:" + host && <b className="tag">Host</b>}
      {!p.isMicrophoneEnabled && <MicOff className="ml-auto" />}
    </div>
  ));
}
