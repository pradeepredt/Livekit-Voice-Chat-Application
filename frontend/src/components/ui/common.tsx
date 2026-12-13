import { Link } from "react-router-dom";
import { LoaderCircle, X } from "lucide-react";
import { useRef, useEffect, type ReactNode } from "react";
import { Button } from "./button";
export const Brand = () => (
  <Link className="brand" to="/">
    <img src="/buddy.svg" alt="" width="40" />
    HelloBuddy
  </Link>
);
export function Avatar({ name, photo }: { name: string; photo?: string }) {
  return photo?.startsWith("https://") ? (
    <img src={photo} className="avatar" alt="" referrerPolicy="no-referrer" />
  ) : (
    <span className="avatar">
      {name
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((s) => s[0])
        .join("")
        .toUpperCase()}
    </span>
  );
}
export const Spin = () => (
  <LoaderCircle className="animate-spin mx-auto" aria-label="Loading" />
);
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={title}>
      <div className="row mb-6">
        <h2>{title}</h2>
        <Button size="icon" variant="ghost" onClick={close} aria-label="Close">
          <X />
        </Button>
      </div>
      {children}
    </dialog>
  );
}
export const time = (d: string) =>
  new Date(d).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
export const date = (d: string) =>
  new Date(d).toLocaleDateString([], {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
export const duration = (seconds: number) =>
  [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
