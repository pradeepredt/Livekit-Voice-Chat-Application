import { token } from "./firebase";
import { QueryClient } from "@tanstack/react-query";
export const client = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});
const base =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";
export class ApiError extends Error {
  status: number;
  constructor(status: number, msg: string) {
    super(msg);
    this.status = status;
  }
}
export async function api<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  refresh = false,
): Promise<T> {
  const id = await token(refresh);
  const r = await fetch(base + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + id,
    },
    body: JSON.stringify(body),
  }).catch(() => {
    throw Error("Could not reach the server. Check your connection and retry.");
  });
  if (r.status === 401 && !refresh) return api(path, body, method, true);
  const data = await r.json().catch(() => ({}));
  if (!r.ok)
    throw new ApiError(
      r.status,
      typeof data.detail === "string"
        ? data.detail
        : "Unable to complete this request. Please try again.",
    );
  return data;
}
export const meeting = (id: string) => "/meetings/" + id;
export const invitation = (code: string) => location.origin + "/join/" + code;
export const copy = async (code: string) =>
  navigator.clipboard.writeText(invitation(code));
