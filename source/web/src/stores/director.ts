import { create } from "zustand";

export type DirectorStreamKind = "start" | "phase" | "reasoning" | "content" | "done" | "error";

export interface DirectorStreamEvent {
  projectId: string;
  stage: string;
  requestId?: string;
  kind: DirectorStreamKind;
  text?: string;
  message?: string;
  detail?: string;
  elapsedMs?: number;
  meta?: Record<string, unknown>;
  thinking?: string;
}

interface DirectorStreamState {
  projectId: string;
  stage: string;
  requestId: string;
  status: "idle" | "streaming" | "done" | "failed";
  thinkingLevel: string;
  phase: string;
  phases: string[];
  thinking: string;
  content: string;
  error: string;
  elapsedMs: number;
  begin: (projectId: string, stage: string, thinkingLevel?: string) => void;
  apply: (event: DirectorStreamEvent) => void;
  finish: (error?: string) => void;
  reset: () => void;
}

const initial = {
  projectId: "",
  stage: "",
  requestId: "",
  status: "idle" as const,
  thinkingLevel: "",
  phase: "",
  phases: [] as string[],
  thinking: "",
  content: "",
  error: "",
  elapsedMs: 0,
};

/**
 * Live outline stream (``director.stream`` SSE). Kept outside the page so a
 * long generation keeps accumulating while the user switches stage tabs.
 */
export const useDirectorStream = create<DirectorStreamState>((set) => ({
  ...initial,
  begin: (projectId, stage, thinkingLevel = "") =>
    set({
      ...initial,
      projectId,
      stage,
      thinkingLevel,
      status: "streaming",
      phase: "正在准备大纲提示词…",
    }),
  apply: (event) =>
    set((state) => {
      if (event.projectId !== state.projectId || event.stage !== state.stage) return state;
      if (event.kind === "start") {
        return {
          ...state,
          requestId: event.requestId || state.requestId,
          status: "streaming",
          thinkingLevel: event.thinking || state.thinkingLevel,
          phase: event.message || "开始生成大纲…",
          phases: [],
          thinking: "",
          content: "",
          error: "",
          elapsedMs: event.elapsedMs || 0,
        };
      }
      if (event.requestId && state.requestId && event.requestId !== state.requestId) {
        return state;
      }
      if (event.kind === "phase") {
        const message = event.message || "";
        const phases = message && state.phases[state.phases.length - 1] !== message
          ? [...state.phases, message].slice(-6)
          : state.phases;
        return { ...state, phase: message || state.phase, phases };
      }
      if (event.kind === "reasoning") {
        return { ...state, status: "streaming", thinking: state.thinking + (event.text || "") };
      }
      if (event.kind === "content") {
        return { ...state, status: "streaming", content: state.content + (event.text || "") };
      }
      if (event.kind === "done") {
        return { ...state, status: "done", phase: "大纲生成完成", elapsedMs: event.elapsedMs || state.elapsedMs };
      }
      if (event.kind === "error") {
        const detail = event.detail ? `（${event.detail}）` : "";
        return {
          ...state,
          status: "failed",
          error: `${event.message || "生成失败"}${detail}`,
          elapsedMs: event.elapsedMs || state.elapsedMs,
        };
      }
      return state;
    }),
  finish: (error) =>
    set((state) => {
      if (error) return { ...state, status: "failed", error };
      // The HTTP request settled but the SSE `done` frame may not have arrived
      // yet; don't overwrite a terminal status.
      return state.status === "streaming" ? { ...state, status: "done" } : state;
    }),
  reset: () => set({ ...initial }),
}));
