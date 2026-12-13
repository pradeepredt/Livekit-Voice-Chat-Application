import { mergeConfig } from "vite";
import { fileURLToPath } from "node:url";
import config from "../vite.config.ts";
export default mergeConfig(config, {
  cacheDir: "node_modules/.vite-test",
  resolve: {
    alias: [
      {
        find: /^(?:\.\/firebase|\.\.?\/services\/firebase)$/,
        replacement: fileURLToPath(new URL("./identity.ts", import.meta.url)),
      },
    ],
  },
  define: {
    "import.meta.env.VITE_API_BASE_URL": JSON.stringify(
      "http://127.0.0.1:18000/api/v1",
    ),
    "import.meta.env.VITE_WS_BASE_URL": JSON.stringify(
      "ws://127.0.0.1:18000/api/v1",
    ),
  },
  server: { host: "127.0.0.1", port: 15173 },
});
