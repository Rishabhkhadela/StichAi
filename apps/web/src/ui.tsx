import { useRef, useState, useEffect, createContext, useContext } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { X, ArrowLeft, LoaderCircle } from "lucide-react";
import { pretty, type P, type W, type HistoryRow } from "./domain";
export const WorkspaceContext = createContext<{
  w: W;
  projects: P[];
  jobs: HistoryRow[];
  limits: { bytes: number; side: number; pixels: number; preview: number };
  experimental?: boolean;
  switchTo: (id: string) => void;
  workspaces: W[];
} | null>(null);
export function useSpace() {
  return useContext(WorkspaceContext)!;
}
export const dirty = { current: false };
export function leave() {
  if (dirty.current && !confirm("Discard unsaved design settings?"))
    return false;
  dirty.current = false;
  return true;
}
export function useAction() {
  const [error, set] = useState(""),
    [busy, wait] = useState(false),
    guard = useRef(false);
  const router = useRouter(),
    cache = useQueryClient();
  async function run(fn: () => Promise<unknown>) {
    if (guard.current) return;
    guard.current = true;
    wait(true);
    set("");
    try {
      await fn();
    } catch (e) {
      set(e instanceof Error ? e.message : "Action failed");
    } finally {
      wait(false);
      guard.current = false;
    }
  }
  function go(path: string) {
    if (leave()) router.push(path);
  }
  return {
    busy,
    run,
    go,
    cache,
    set,
    notice: error ? (
      <p role="alert" className="warn">
        {error}
      </p>
    ) : null,
  };
}
export function Logo() {
  return (
    <a className="logo" href="/">
      <svg viewBox="0 0 36 36" width="34" height="34" aria-hidden>
        <rect width="36" height="36" rx="11" fill="#087766" />
        <path
          d="M8 22 19 9h8L12 27h7l10-12"
          fill="none"
          stroke="#fff"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="2.6"
        />
        <path
          d="m7 15 5-6m12 18 5-6"
          stroke="#8bf5ca"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
      </svg>
      StitchAI <span>Studio</span>
    </a>
  );
}
export function Badge({ value }: { value: string }) {
  return <span className={"badge " + value}>{pretty(value)}</span>;
}
export function Modal({
  title,
  close,
  children,
  wide = false,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      className={wide ? "wide" : ""}
      onCancel={close}
    >
      <div className="row between">
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function Loading() {
  return (
    <div role="status" className="loading">
      <LoaderCircle className="animate-spin" /> Loading workspace…
    </div>
  );
}
export function Back() {
  const { go } = useAction();
  return (
    <button
      onClick={() => go("/dashboard")}
      title="Dashboard"
      aria-label="Dashboard"
    >
      <ArrowLeft />
    </button>
  );
}
