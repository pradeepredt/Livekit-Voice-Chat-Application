import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 90000,
  expect: { timeout: 20000 },
  use: {
    baseURL: "http://127.0.0.1:15173",
    channel: process.env.CHROME_CHANNEL || "chromium",
    permissions: ["camera", "microphone"],
    launchOptions: {
      args: [
        "--use-fake-device-for-media-stream",
        "--use-fake-ui-for-media-stream",
        "--autoplay-policy=no-user-gesture-required",
        "--auto-select-desktop-capture-source=Entire screen",
        ...(process.env.WAKE_WAV
          ? ["--use-file-for-fake-audio-capture=" + process.env.WAKE_WAV]
          : []),
      ],
    },
  },
});
