// WebSocket client for the L7 progress endpoint
// (Phase 4 W4, ADR-0022 §6.1).
//
// Wraps the native WebSocket API with auto-reconnect (exponential
// back-off capped at 30s), a typed event stream, and an explicit
// close() to clean up on Vue component unmount.

export type ProgressKind = "commit" | "revise" | "gate" | "failed";

export type ProgressEvent = {
  kind: ProgressKind;
  ts: string;
  project_id: string;
  chapter_id: string;
  event_id: string;
  round?: number;
  payload: Record<string, unknown>;
  progress: { current: number; total: number };
};

export type ProgressFrame =
  | { type: "ready"; project_id: string; chapter_id: string }
  | { type: "event"; event: ProgressEvent }
  | { type: "pong" }
  | { type: "keepalive" }
  | { type: "eos"; reason: string };

export type ProgressHandler = (frame: ProgressFrame) => void;

/** Build the absolute WS URL for a chapter progress subscription. */
export function progressUrl(
  projectId: string,
  chapterId: string,
  base?: string,
): string {
  // Vite dev proxy exposes the backend on the same origin; in prod the
  // FastAPI static mount serves both.  The caller can override the host
  // for tests.
  const host = base ?? `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}`;
  return `${host}/ws/projects/${encodeURIComponent(projectId)}/chapters/${encodeURIComponent(chapterId)}/progress`;
}

/**
 * Connect to the progress endpoint and dispatch decoded frames to the
 * handler.  Reconnects with exponential back-off (1s → 30s cap) until
 * `close()` is called.
 */
export class ProgressStream {
  private ws: WebSocket | null = null;
  private closed = false;
  private attempt = 0;
  private readonly timer: { id: ReturnType<typeof setTimeout> | null } = { id: null };
  private readonly keepaliveTimer: { id: ReturnType<typeof setInterval> | null } = { id: null };

  constructor(
    private readonly projectId: string,
    private readonly chapterId: string,
    private readonly handler: ProgressHandler,
  ) {}

  open(): void {
    if (this.closed) return;
    const url = progressUrl(this.projectId, this.chapterId);
    this.ws = new WebSocket(url);
    this.ws.onopen = () => {
      this.attempt = 0;
      // Heartbeat: ping every 25s so reverse proxies don't drop idle
      // sockets (matches the server-side 30s wait timeout).
      this.keepaliveTimer.id = setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25_000);
    };
    this.ws.onmessage = (ev: MessageEvent<string>) => {
      let frame: ProgressFrame;
      try {
        frame = JSON.parse(ev.data);
      } catch {
        return;
      }
      // Promote nested "event" payload into typed shape.
      if (frame.type === "event") {
        frame = { type: "event", event: ev.data ? (JSON.parse(ev.data) as ProgressEvent) : (frame as never) };
      }
      this.handler(frame);
    };
    this.ws.onclose = () => {
      this.clearKeepalive();
      if (this.closed) return;
      this.attempt += 1;
      const delay = Math.min(30_000, 1_000 * 2 ** Math.min(this.attempt, 5));
      this.timer.id = setTimeout(() => this.open(), delay);
    };
    this.ws.onerror = () => {
      // onclose will fire and trigger the reconnect.
    };
  }

  close(): void {
    this.closed = true;
    this.clearKeepalive();
    if (this.timer.id !== null) {
      clearTimeout(this.timer.id);
      this.timer.id = null;
    }
    if (this.ws && this.ws.readyState <= WebSocket.OPEN) {
      this.ws.close();
    }
    this.ws = null;
  }

  private clearKeepalive(): void {
    if (this.keepaliveTimer.id !== null) {
      clearInterval(this.keepaliveTimer.id);
      this.keepaliveTimer.id = null;
    }
  }
}