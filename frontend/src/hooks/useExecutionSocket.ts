import { useEffect, useRef, useState } from "react";
import { api } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import type { LiveExecutionEvent } from "@/types";

export type SocketStatus = "connecting" | "connected" | "disconnected";

function buildWsUrl(ticket: string): string {
  const envUrl = import.meta.env.VITE_WS_BASE_URL as string | undefined;
  if (envUrl) {
    return `${envUrl.replace(/\/$/, "")}/executions?ticket=${encodeURIComponent(ticket)}`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/ws/executions?ticket=${encodeURIComponent(ticket)}`;
}

export function useExecutionSocket(onEvent?: (event: LiveExecutionEvent) => void): SocketStatus {
  const accessToken = useAuthStore((s) => s.accessToken);
  const [status, setStatus] = useState<SocketStatus>("disconnected");
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    if (!accessToken) {
      setStatus("disconnected");
      return;
    }

    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let attempt = 0;
    let disposed = false;

    const scheduleReconnect = () => {
      if (disposed) return;
      setStatus("disconnected");
      const delay = Math.min(1000 * 2 ** attempt, 15000);
      attempt += 1;
      reconnectTimer = window.setTimeout(() => {
        void connect();
      }, delay);
    };

    const connect = async () => {
      if (disposed) return;
      setStatus("connecting");
      let ticket: string;
      try {
        const res = await api.createWsTicket();
        ticket = res.ticket;
      } catch {
        scheduleReconnect();
        return;
      }

      if (disposed) return;

      try {
        socket = new WebSocket(buildWsUrl(ticket));
      } catch {
        scheduleReconnect();
        return;
      }

      socket.onopen = () => {
        attempt = 0;
        setStatus("connected");
        pingTimer = window.setInterval(() => {
          if (socket?.readyState === WebSocket.OPEN) {
            socket.send("ping");
          }
        }, 25000);
      };

      socket.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data) as LiveExecutionEvent;
          if (parsed.event !== "pong") {
            callbackRef.current?.(parsed);
          }
        } catch {
          // ignore malformed messages
        }
      };

      socket.onclose = () => {
        if (pingTimer) window.clearInterval(pingTimer);
        scheduleReconnect();
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    void connect();

    return () => {
      disposed = true;
      if (pingTimer) window.clearInterval(pingTimer);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, [accessToken]);

  return status;
}
