import { useEffect, useState, useRef } from "react";
import type { Model, KaldiRecognizer } from "vosk-browser";
let engine: Promise<Model> | undefined;
async function loadModel() {
  const check = await fetch("/english.tar.gz", { method: "HEAD" });
  if (!check.ok || check.headers.get("content-type")?.includes("text/html"))
    throw Error("No model");
  const vosk = await import("vosk-browser");
  return vosk.createModel(location.origin + "/english.tar.gz", -1);
}
export function WakeWordDetector({
  track,
  onWake,
}: {
  track: MediaStreamTrack;
  onWake: () => void;
}) {
  const [label, set] = useState("Loading wake detection…");
  const callback = useRef(onWake);
  useEffect(() => {
    callback.current = onWake;
  }, [onWake]);
  useEffect(() => {
    let closed = false,
      rec: KaldiRecognizer | undefined,
      processor: ScriptProcessorNode | undefined;
    const ctx = new AudioContext();
    async function start() {
      try {
        await ctx.resume();
        const model = await (engine ??= loadModel());
        if (closed) return;
        rec = new model.KaldiRecognizer(
          ctx.sampleRate,
          JSON.stringify(["hello buddy", "[unk]"]),
        );
        const detect = (s: string) => {
          if (
            !closed &&
            track.enabled &&
            track.readyState === "live" &&
            /\bhello\s*buddy\b/i.test(s)
          )
            callback.current();
        };
        rec.on("result", (m) => {
          if (m.event === "result") detect(m.result.text);
        });
        rec.on("partialresult", (m) => {
          if (m.event === "partialresult") detect(m.result.partial);
        });
        processor = ctx.createScriptProcessor(4096, 1, 1);
        processor.onaudioprocess = (e) => {
          if (!closed && track.enabled) rec?.acceptWaveform(e.inputBuffer);
        };
        ctx
          .createMediaStreamSource(new MediaStream([track]))
          .connect(processor);
        processor.connect(ctx.destination);
        set("Wake word on");
      } catch {
        engine = undefined;
        if (!closed) set("Wake unavailable · Use Buddy button");
      }
    }
    void start();
    return () => {
      closed = true;
      processor?.disconnect();
      rec?.remove();
      void ctx.close();
    };
  }, [track]);
  return <small role="status">{label}</small>;
}
