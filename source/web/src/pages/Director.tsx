import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, BookOpen, CheckCircle2, Cloud, Cpu, FileDown, Play, RefreshCw, Square } from "lucide-react";
import { api, ApiError } from "../lib/api";
import type { DirectorAsset, DirectorOptions, DirectorProject, DirectorShot, DirectorThinkingLevel, MinimalProfile } from "../lib/types";
import { DIRECTOR_HASH } from "../lib/router";
import {
  Badge,
  Button,
  Card,
  CardBody,
  CopyButton,
  EmptyState,
  Field,
  ImageLightbox,
  Input,
  InlineAlert,
  Modal,
  Progress,
  Select,
  Spinner,
  Switch,
  usePageMeta,
} from "../components/ui";
import { useDirectorStream } from "../stores/director";
import { OutlineView } from "../components/director/OutlineView";
import { ScriptView } from "../components/director/ScriptView";
import { ModelReadDialog } from "../components/models/ModelReadDialog";
import { toast } from "../stores/toasts";

const STAGE_KEYS = ["g0", "outline", "script", "assets", "shots", "compile", "render"] as const;
type StageKey = (typeof STAGE_KEYS)[number];
const STAGE_LABELS: Record<StageKey, string> = {

  g0: "锁卡",
  outline: "大纲",
  script: "剧本",
  assets: "资产",
  shots: "分镜",
  compile: "提示词",
  render: "渲染",
};
const NEXT_STAGE: Partial<Record<StageKey, StageKey>> = {
  g0: "outline",
  outline: "script",
  script: "assets",
  assets: "shots",
  shots: "compile",
  compile: "render",
};
const STATUS_LABEL: Record<string, string> = {
  idle: "未开始",
  ready: "可编辑",
  running: "生成中",
  done: "已完成",
  confirmed: "已确认",
  failed: "失败",
  stale: "已过期",
};
const ROLE_LABEL: Record<string, string> = {
  character: "角色",
  scene: "场景",
  prop: "道具",
  frame: "帧锚",
  group: "群像",
};
const FALLBACK_MODEL_TIERS = [
  { id: "H3", maxSeconds: 15, durationTiers: [4, 5, 8, 10, 12, 15] },
  { id: "H3-Highspeed", maxSeconds: 30, durationTiers: [4, 5, 8, 10, 12, 15, 20, 25, 30] },
  { id: "H3-Lite", maxSeconds: 15, durationTiers: [4, 5, 8, 10, 12, 15] },
];
const FALLBACK_STYLE_BASES = [
  { id: "BASE_LIVE", label: "写实" },
  { id: "BASE_ANIME", label: "动画" },
  { id: "BASE_2D", label: "2D" },
  { id: "BASE_INK", label: "水墨" },
];
const FALLBACK_ASSET_MODES = [
  { id: "M1", label: "M1 文字档（无参考图）" },
  { id: "M2", label: "M2 参考图档（出图锁脸）" },
];
const MODE_LABELS: Record<string, string> = {
  Ref2VA: "Ref2VA · 多图参考（六段式）",
  T2VA: "T2VA · 纯文字（三字段）",
  I2VA: "I2VA · 首帧锚点（三字段）",
  L2VA: "L2VA · 尾帧锚点（三字段）",
  FL2VA: "FL2VA · 首尾帧锚点（三字段）",
};
const SEAM_LABELS: Record<string, string> = {
  "hard-cut": "硬切",
  "tail-anchor": "尾帧锚",
  "empty-transition": "空镜过渡",
};

function specModeFor(mode: string): string {
  if (mode === "T2VA") return "t2v";
  if (mode === "I2VA" || mode === "L2VA") return "i2v";
  if (mode === "FL2VA") return "fl2va-keyframes";
  return "ref2va-multi";
}

function parsePositions(text: string): { who: string; where: string }[] {
  return text
    .split(/[，,;；\n]/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const [who, ...rest] = part.split(/[=＝:：]/);
      return { who: who.trim(), where: rest.join("=").trim() };
    })
    .filter((item) => item.who && item.where);
}

function parseDoors(text: string): { name: string; state: string }[] {
  return text
    .split(/[，,;；\n]/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const [name, ...rest] = part.split(/[=＝:：]/);
      return { name: name.trim(), state: rest.join("=").trim() || "closed" };
    })
    .filter((item) => item.name);
}

function issueText(raw: string | { code?: string; message?: string }): string {
  if (typeof raw === "string") return raw;
  const prefix = raw.code ? `[${raw.code}] ` : "";
  return `${prefix}${raw.message || ""}`;
}

function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.detail ? `${error.message}（${error.detail}）` : error.message;
  return error instanceof Error ? error.message : "操作失败";
}

function isCancelled(error: unknown): boolean {
  return error instanceof ApiError && error.code === "LLM_CANCELLED";
}

function serviceHost(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

function selectedRenderModel(project: DirectorProject, profile: MinimalProfile | undefined) {
  const checkpoints = profile?.checkpoints ?? [];
  const value =
    project.render.checkpoint ||
    checkpoints.find((item) => item.selected)?.value ||
    profile?.defaultCheckpoint ||
    "";
  const item = checkpoints.find((entry) => entry.value === value);
  return { value, name: item?.name || value || "默认主模型", item };
}

function shortModelName(value: string, max = 28) {
  const name = value.replace(/\.safetensors$/i, "");
  return name.length > max ? `${name.slice(0, max - 1)}…` : name;
}

const SHOT_STATUS_LABEL: Record<string, string> = {
  pending: "等待中",
  queued: "排队中",
  rendering: "渲染中",
  succeeded: "已完成",
  failed: "失败",
  cancelled: "已取消",
  interrupted: "已中断",
};

const SHOT_STATUS_TONE: Record<string, "success" | "info" | "danger" | "warn" | "neutral"> = {
  pending: "neutral",
  queued: "info",
  rendering: "info",
  succeeded: "success",
  failed: "danger",
  cancelled: "warn",
  interrupted: "warn",
};

const LOCAL_STATE_LABEL: Record<string, string> = {
  stopped: "未启动",
  starting: "启动中",
  ready: "运行中",
  stopping: "停止中",
  failed: "启动失败",
};

function statusTone(status: string): "success" | "info" | "danger" | "warn" | "neutral" {
  if (status === "done" || status === "confirmed") return "success";
  if (status === "running") return "info";
  if (status === "failed") return "danger";
  if (status === "stale") return "warn";
  return "neutral";
}

export function DirectorPage({
  projectId,
  onNavigate,
}: {
  projectId: string;
  onNavigate: (hash: string) => void;
}) {
  usePageMeta("导演台", "锁卡 → 大纲 → 剧本 → 资产 → 分镜 → 提示词 → 渲染");
  const queryClient = useQueryClient();
  const [stage, setStage] = useState<StageKey>("g0");
  const projectQuery = useQuery({
    queryKey: ["director-project", projectId],
    queryFn: () => api.directorProject(projectId),
    refetchInterval: (query) => {
      const data = query.state.data?.project;
      const running = Boolean(data && Object.values(data.stages || {}).some((value) => value === "running"));
      return running ? 1500 : false;
    },
  });
  const optionsQuery = useQuery({ queryKey: ["director-options"], queryFn: () => api.directorOptions() });
  const renderCheckpoint = projectQuery.data?.project?.render?.checkpoint ?? "";
  const renderSpecMode = specModeFor(projectQuery.data?.project?.g0?.mode || "Ref2VA");
  const renderProfileQuery = useQuery({
    queryKey: ["director-render-profile", projectId, renderCheckpoint, renderSpecMode],
    queryFn: () => api.minimalProfile(renderSpecMode, renderCheckpoint),
    enabled: stage === "render" && Boolean(projectQuery.data?.project),
    staleTime: 30_000,
  });
  const renderJobId =
    projectQuery.data?.project?.shots?.find((shot) => shot.status === "rendering" && shot.jobId)?.jobId ?? "";
  const renderJobQuery = useQuery({
    queryKey: ["director-render-job", renderJobId],
    queryFn: () => api.job(renderJobId),
    enabled: stage === "render" && Boolean(renderJobId),
    refetchInterval: renderJobId ? 1000 : false,
  });
  const llmStatusQuery = useQuery({
    queryKey: ["llm"],
    queryFn: api.llm,
    staleTime: 0,
    refetchInterval: 4000,
  });
  const llmStatus = llmStatusQuery.data;
  const project = projectQuery.data?.project;
  const options = optionsQuery.data;
  const modelTiers = options?.g0?.modelTiers?.length ? options.g0.modelTiers : FALLBACK_MODEL_TIERS;
  const activeModelTier =
    modelTiers.find((tier) => tier.id === (project?.g0?.modelTier || "H3")) || modelTiers[0];
  const durationTiers = activeModelTier.durationTiers;
  const styleBases = options?.g0?.styleBases?.length ? options.g0.styleBases : FALLBACK_STYLE_BASES;
  const assetModes = options?.g0?.assetModes?.length ? options.g0.assetModes : FALLBACK_ASSET_MODES;
  const styleCards = options?.g0?.styleCards ?? [];
  const seamOptions = options?.g0?.seams?.length
    ? options.g0.seams
    : Object.entries(SEAM_LABELS).map(([id, label]) => ({ id, label }));
  const selectedStyleCard = styleCards.find((card) => card.id === project?.g0?.styleCard);
  const renderProfile = renderProfileQuery.data?.profile;
  const selectedRenderCheckpoint = project ? selectedRenderModel(project, renderProfile) : null;
  const stream = useDirectorStream();
  const streamHere = stream.projectId === projectId && stream.stage === stage;

  const act = useMutation({
    mutationFn: (fn: () => Promise<unknown>) => fn(),
    onError: (error) => {
      if (isCancelled(error)) return;
      toast.error("操作失败", errorText(error));
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["director-project", projectId] });
    },
  });
  const call = useCallback((fn: () => Promise<unknown>) => act.mutate(fn), [act]);
  const exportFeed = useMutation({
    mutationFn: () => api.directorExportFeed(projectId),
    onSuccess: (data) => {
      toast.success("投喂包已导出", `${data.files.length} 个文件 · ${data.dir}`);
      void queryClient.invalidateQueries({ queryKey: ["director-project", projectId] });
      void api.reveal(data.dir).catch(() => undefined);
    },
    onError: (error) => toast.error("导出失败", errorText(error)),
  });
  const cancelLlm = useMutation({
    mutationFn: () => api.directorCancelLlm(projectId),
    onSuccess: (data) => {
      if (data.cancelled) {
        toast.success("正在终止生成");
        useDirectorStream.getState().reset();
      }
    },
    onError: (error) => toast.error("终止失败", errorText(error)),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["director-project", projectId] });
    },
  });

  const [anchorOpen, setAnchorOpen] = useState(false);
  const [renderReadOpen, setRenderReadOpen] = useState(false);
  const [previewAsset, setPreviewAsset] = useState<DirectorAsset | null>(null);
  const [anchorName, setAnchorName] = useState("");
  const [anchorPrompt, setAnchorPrompt] = useState("");
  const [anchorKind, setAnchorKind] = useState<"first" | "last">("first");
  const [edit, setEdit] = useState<Record<string, { seed: string; prompt: string }>>({});

  useEffect(() => {
    if (!project) return;
    setEdit((current) => {
      const next: Record<string, { seed: string; prompt: string }> = {};
      for (const item of project.assets.items) {
        next[item.id] = {
          seed: current[item.id]?.seed ?? String(item.seed ?? ""),
          prompt: current[item.id]?.prompt ?? item.prompt,
        };
      }
      return next;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project?.id]);

  const running = useMemo(
    () => Boolean(project && Object.values(project.stages || {}).some((value) => value === "running")),
    [project],
  );
  const llmRunning = useMemo(
    () =>
      Boolean(
        project &&
          ["outline", "script", "shots", "compile"].some(
            (name) => (project.stages || {})[name] === "running",
          ),
      ),
    [project],
  );
  const canCancelLlm = llmRunning || (streamHere && stream.status === "streaming");

  if (projectQuery.isLoading) {
    return (
      <div className="page">
        <Spinner />
      </div>
    );
  }
  if (projectQuery.isError || !project) {
    return (
      <div className="page">
        <Card>
          <CardBody>
            <EmptyState
              title="导演项目不存在"
              description={errorText(projectQuery.error)}
              actions={
                <Button onClick={() => onNavigate(DIRECTOR_HASH)} icon={<ArrowLeft size={14} />}>
                  返回列表
                </Button>
              }
            />
          </CardBody>
        </Card>
      </div>
    );
  }

  const stages = project.stages || {};
  const renderFixed = renderProfile?.fixed;
  const selfLift = project.render.selfLift;
  const renderReadItems = [
    { label: "主模型", value: selectedRenderCheckpoint?.name || "默认主模型" },
    {
      label: "LoRA",
      value: renderFixed ? `${renderFixed.lora} · ${renderFixed.loraMode} · ${renderFixed.loraStrength}` : project.render.lora || "按默认模型组合",
    },
    { label: "采样器", value: project.render.sampler || renderFixed?.sampler || "euler" },
    { label: "步数", value: String(project.render.steps || renderFixed?.steps || 8) },
    {
      label: "SelfLift",
      value: `${selfLift.enabled ? "启用" : "关闭"} · ${renderFixed?.stage1Steps ?? 5}+${renderFixed?.stage2Steps ?? 3} · ${selfLift.scale}×（默认 ${renderFixed?.scale ?? 2}×）`,
    },
    { label: "DiT 精度", value: project.render.quantDit || renderFixed?.quantDit || "int8" },
    {
      label: "画幅 / 分辨率",
      value: `当前 ${project.g0.aspect} / ${project.render.megapixels} MP；默认 ${renderFixed?.aspect ?? "9:16"} / ${renderFixed?.megapixels ?? 0.5} MP`,
    },
    { label: "时长", value: `按分镜段 4–15 s；默认 ${renderFixed?.durationS ?? 5} s` },
    { label: "音频", value: "generate（逐段生成后合成保留）" },
    { label: "帧数", value: "导演帧网格：6 s=158 帧，8 s=192 帧" },
    { label: "seed / 元数据", value: "-1 / none" },
  ];
  const renderShots = [...project.shots].sort((a, b) => a.index - b.index);
  const renderTotal = renderShots.length;
  const renderDone = renderShots.filter((shot) => shot.status === "succeeded").length;
  const activeRenderShot = renderShots.find((shot) => shot.status === "rendering" || shot.status === "queued");
  const renderJob = renderJobQuery.data?.job;
  const activePct =
    typeof renderJob?.progress?.pct === "number"
      ? Math.max(0, Math.min(100, renderJob.progress.pct))
      : null;
  const overallPct = renderTotal
    ? Math.min(100, ((renderDone + (activePct ?? 0) / 100) / renderTotal) * 100)
    : 0;
  const renderFailedShot = renderShots.find((shot) => shot.status === "failed");
  const renderStopped = renderShots.some((shot) => shot.status === "cancelled" || shot.status === "interrupted");
  const allShotsDone = renderTotal > 0 && renderDone === renderTotal;
  const renderStatus = stages.render || "idle";
  let renderState = "尚未开始";
  let renderDetail = renderTotal ? `共 ${renderTotal} 段` : "";
  if (renderStatus === "running") {
    if (allShotsDone) {
      renderState = "正在合成成片";
      renderDetail = "各分镜已完成，正在拼接成片并保留音轨";
    } else if (activeRenderShot) {
      renderState = `正在渲染第 ${activeRenderShot.index} 段`;
      renderDetail = `已完成 ${renderDone} / ${renderTotal} 段`;
    } else {
      renderState = "正在准备渲染";
      renderDetail = `已完成 ${renderDone} / ${renderTotal} 段`;
    }
  } else if (renderStatus === "failed" || renderFailedShot) {
    renderState = "渲染失败";
    renderDetail = renderFailedShot?.error || "请查看分镜错误并重跑";
  } else if (renderStopped && !allShotsDone) {
    renderState = "渲染已停止";
    renderDetail = `已完成 ${renderDone} / ${renderTotal} 段`;
  } else if (allShotsDone) {
    renderState = "渲染完成";
    renderDetail = `共 ${renderTotal} 段`;
  } else if (renderDone > 0) {
    renderState = "已渲染部分片段";
    renderDetail = `已完成 ${renderDone} / ${renderTotal} 段`;
  }
  const activeProgress =
    activePct !== null && activeRenderShot
      ? `第 ${activeRenderShot.index} 段 ${renderJob?.progress?.phase || "生成中"} ${activePct}%`
      : "";
  const canStage = (name: StageKey) => stages[name] !== "running" && !running;
  const thinkingLevel: DirectorThinkingLevel = project.llm?.thinking ?? "off";
  const saveThinking = (value: DirectorThinkingLevel) => {
    void queryClient.setQueryData(
      ["director-project", projectId],
      (old: { project?: DirectorProject } | undefined) => {
        if (!old?.project) return old;
        return { ...old, project: { ...old.project, llm: { thinking: value } } };
      },
    );
    call(() => api.directorPatch(projectId, { llm: { thinking: value } }));
  };

  const saveG0 = (patch: Record<string, unknown>) => call(() => api.directorPatch(projectId, patch));
  const confirm = (name: StageKey) =>
    act.mutate(() => api.directorConfirm(projectId, name), {
      onSuccess: () => {
        const next = NEXT_STAGE[name];
        if (next) setStage(next);
      },
    });
  const reopen = (name: StageKey) => call(() => api.directorReopen(projectId, name));
  const generateOutline = () => {
    useDirectorStream.getState().begin(projectId, "outline", thinkingLevel);
    act.mutate(() => api.directorStage(projectId, "outline", { thinking: thinkingLevel }), {
      onSuccess: () => useDirectorStream.getState().finish(),
      onError: (error) => {
        if (isCancelled(error)) useDirectorStream.getState().reset();
        else useDirectorStream.getState().finish(errorText(error));
      },
    });
  };
  const generateScript = () => {
    useDirectorStream.getState().begin(projectId, "script", thinkingLevel);
    act.mutate(() => api.directorStage(projectId, "script", { thinking: thinkingLevel }), {
      onSuccess: () => useDirectorStream.getState().finish(),
      onError: (error) => {
        if (isCancelled(error)) useDirectorStream.getState().reset();
        else useDirectorStream.getState().finish(errorText(error));
      },
    });
  };
  const generateAssets = () => {
    useDirectorStream.getState().begin(projectId, "assets", thinkingLevel);
    act.mutate(() => api.directorStage(projectId, "assets/extract", { thinking: thinkingLevel }), {
      onSuccess: () => useDirectorStream.getState().finish(),
      onError: (error) => {
        if (isCancelled(error)) useDirectorStream.getState().reset();
        else useDirectorStream.getState().finish(errorText(error));
      },
    });
  };
  const generateShots = () => {
    useDirectorStream.getState().begin(projectId, "shots", thinkingLevel);
    act.mutate(() => api.directorStage(projectId, "shots/split", { thinking: thinkingLevel }), {
      onSuccess: () => useDirectorStream.getState().finish(),
      onError: (error) => {
        if (isCancelled(error)) useDirectorStream.getState().reset();
        else useDirectorStream.getState().finish(errorText(error));
      },
    });
  };
  const streamShowsReasoning = (stream.thinkingLevel || thinkingLevel) !== "off";
  let modelService: {
    kind: "local" | "cloud" | "off";
    label: string;
    model: string;
    state: string;
    endpoint: string;
  } | null = null;
  if (llmStatus) {
    if (llmStatus.provider === "local") {
      const local = llmStatus.local;
      const state = !local.installed ? "未安装" : LOCAL_STATE_LABEL[local.state] || local.state;
      modelService = {
        kind: "local",
        label: "本地 llama.cpp",
        model: local.modelLabel || local.runningModelLabel || "未选择模型",
        state: local.modelPendingRestart ? `${state} · 切换模型需重启` : state,
        endpoint: local.port ? `127.0.0.1:${local.port}` : "",
      };
    } else if (llmStatus.provider === "cloud") {
      modelService = {
        kind: "cloud",
        label: "云端 OpenAI 兼容",
        model: llmStatus.cloud.model || "未填写模型",
        state: llmStatus.cloud.keySet ? "已配置" : "缺少 API Key",
        endpoint: serviceHost(llmStatus.cloud.baseUrl || llmStatus.cloud.endpoint),
      };
    } else {
      modelService = {
        kind: "off",
        label: "未启用模型服务",
        model: "",
        state: "未配置",
        endpoint: "",
      };
    }
  }

  const streamNoun =
    stage === "shots" ? "分镜" : stage === "assets" ? "资产" : stage === "script" ? "剧本" : "大纲";
  const pendingAssetCount = project.assets.items.filter(
    (item) => Boolean(item.slot) && !item.textOnly && ["pending", "failed"].includes(item.status),
  ).length;
  const scriptCheckStreaming = stage === "script" && project.entry === "script";
  const assetStreaming = stage === "assets";
  const shotsStreaming = stage === "shots";
  const streamRunningLabel = scriptCheckStreaming
    ? "正在体检剧本"
    : assetStreaming
      ? "正在抽取资产"
      : shotsStreaming
        ? "正在切分镜"
        : `正在生成${streamNoun}`;
  const streamDoneLabel = scriptCheckStreaming
    ? "剧本体检完成"
    : assetStreaming
      ? "资产已抽取"
      : shotsStreaming
        ? "分镜已切分"
        : `${streamNoun}已生成`;
  const streamFailedLabel = scriptCheckStreaming
    ? "剧本体检失败"
    : assetStreaming
      ? "资产抽取失败"
      : shotsStreaming
        ? "分镜切分失败"
        : `${streamNoun}生成失败`;
  const streamIdleLabel = scriptCheckStreaming
    ? "剧本体检"
    : assetStreaming
      ? "资产抽取"
      : shotsStreaming
        ? "分镜切分"
        : streamNoun;
  const streamRetryLabel = scriptCheckStreaming
    ? "剧本体检"
    : assetStreaming
      ? "抽取资产"
      : shotsStreaming
        ? "切分镜"
        : `生成${streamNoun}`;
  const streamWaitingLabel = scriptCheckStreaming
    ? "等待模型输出体检 JSON…"
    : assetStreaming
      ? "等待模型输出资产 JSON…"
      : shotsStreaming
        ? "等待模型输出分镜 JSON…"
        : `等待模型输出${streamNoun} JSON…`;
  const streamPanel =
    streamHere && stream.status !== "idle" ? (
      <section
        className={`director-stream is-${stream.status}`}
        aria-live="polite"
        aria-busy={stream.status === "streaming"}
      >
        <header className="director-stream-head">
          <div className="row gap-2">
            {stream.status === "streaming" ? (
              <Spinner size={14} />
            ) : (
              <span className={`director-stream-dot is-${stream.status}`} aria-hidden />
            )}
            <strong>
              {stream.status === "streaming"
                ? streamRunningLabel
                : stream.status === "done"
                  ? streamDoneLabel
                  : stream.status === "failed"
                    ? streamFailedLabel
                    : streamIdleLabel}
            </strong>
            {stream.elapsedMs > 0 && (
              <span className="muted small tabular">{Math.round(stream.elapsedMs / 100) / 10} s</span>
            )}
          </div>
          {stream.phase && (
            <span className="muted small" role="status">
              {stream.phase}
            </span>
          )}
        </header>
        <div className="director-stream-grid">
          <div className="director-stream-pane">
            <div className="director-stream-pane-head">
              <strong>{streamShowsReasoning ? "思考过程" : "阶段进度"}</strong>
              <span className="muted small">
                {streamShowsReasoning ? (stream.thinking ? "模型推理" : "阶段进度") : "关闭思考"}
              </span>
            </div>
            <StreamText
              text={
                streamShowsReasoning
                  ? stream.thinking || stream.phases.join("\n") || stream.phase
                  : stream.phases.join("\n") || stream.phase
              }
              placeholder="等待模型推理或阶段进度…"
            />
          </div>
          <div className="director-stream-pane">
            <div className="director-stream-pane-head">
              <strong>生成结果</strong>
              <span className="muted small">实时输出</span>
            </div>
            <StreamText
              text={stream.content}
              placeholder={stream.status === "streaming" ? streamWaitingLabel : "暂无输出"}
            />
          </div>
        </div>
        {!streamShowsReasoning && stream.thinking && (
          <InlineAlert tone="warn" title="模型仍返回了推理内容">
            {llmStatus?.provider === "local" && modelService
              ? `本次已选择「关闭思考」，并向本地模型 ${modelService.model} 发送了预算 0，但模型仍返回了推理内容；该模型的对话模板可能不支持关闭思考。`
              : llmStatus?.provider === "cloud" && modelService
                ? `本次已选择「关闭思考」，云端端点（${modelService.model}）仍返回了推理内容；该端点可能不支持关闭思考或忽略了该参数。`
                : "本次已选择「关闭思考」，但模型仍返回了推理内容；当前模型服务可能不支持关闭思考。"}{" "}
            推理内容已折叠，仅显示阶段进度。
          </InlineAlert>
        )}
        {stream.status === "failed" && (
          <InlineAlert tone="danger" title="生成失败">
            {stream.error || `模型没有返回可用的${streamNoun}。`} 可修改输入或点击「{streamRetryLabel}」重试。
          </InlineAlert>
        )}
      </section>
    ) : null;

  return (
    <div className="page">
      <header className="director-head">
        <div className="row gap-2">
          <Button variant="ghost" size="sm" icon={<ArrowLeft size={14} />} onClick={() => onNavigate(DIRECTOR_HASH)}>
            返回
          </Button>
          <h1>{project.title}</h1>
          <Badge>{project.entry === "idea" ? "链 1 · 一句话创意" : "链 2 · 已有剧本"}</Badge>
          {running && <Spinner size={14} />}
        </div>
        <div className="director-head-meta">
          <p className="muted small">
            当前阶段：{STAGE_LABELS[stage]} · 共 {STAGE_KEYS.length} 步
          </p>
          <div className="director-head-actions">
            {canCancelLlm && (
              <Button
                variant="danger"
                size="sm"
                icon={<Square size={12} />}
                loading={cancelLlm.isPending}
                onClick={() => cancelLlm.mutate()}
              >
                终止生成
              </Button>
            )}
            <label
              className="director-thinking"
              title="作用于导演台所有大模型阶段（大纲 / 剧本 / 资产抽取 / 分镜 / 编译）。本地模型按思维预算映射；云端按 reasoning_effort 映射，端点不支持该字段时会自动回退。"
            >
              <span>思考强度</span>
              <Select
                className="director-thinking-select"
                aria-label="思考强度"
                value={thinkingLevel}
                disabled={running || act.isPending}
                onChange={(event) => saveThinking(event.target.value as DirectorThinkingLevel)}
              >
                <option value="off">关闭思考</option>
                <option value="low">低</option>
                <option value="medium">中</option>
                <option value="high">高</option>
              </Select>
            </label>
          </div>
        </div>
      </header>

      <div className="director-model-bar" aria-label="当前模型服务">
        <span className="director-model-bar-title">当前模型服务</span>
        {modelService ? (
          <>
            <span className={`director-model-kind is-${modelService.kind}`}>
              {modelService.kind === "local" ? <Cpu size={13} /> : <Cloud size={13} />}
              {modelService.label}
            </span>
            {modelService.model && <strong className="director-model-name">{modelService.model}</strong>}
            <span
              className={`director-model-state ${
                modelService.state.startsWith("运行中") || modelService.state === "已配置"
                  ? "is-ready"
                  : modelService.state.startsWith("启动中")
                    ? "is-pending"
                    : modelService.state === "启动失败"
                      ? "is-failed"
                      : ""
              }`}
            >
              {modelService.state}
            </span>
            {modelService.endpoint && <span className="director-model-endpoint">{modelService.endpoint}</span>}
          </>
        ) : (
          <Spinner size={12} />
        )}
        <button type="button" className="director-model-change" onClick={() => onNavigate("#/settings/prompt")}>
          更换模型
        </button>
      </div>

      <nav aria-label="导演流程">
        <ol className="director-steps">
          {STAGE_KEYS.map((name, index) => {
            const status = stages[name] || "idle";
            const complete = status === "confirmed" || status === "done";
            return (
              <li
                key={name}
                className={`director-step ${stage === name ? "is-current" : ""} ${complete ? "is-complete" : ""}`}
              >
                <button
                  type="button"
                  className="director-step-button"
                  aria-current={stage === name ? "step" : undefined}
                  aria-label={`${STAGE_LABELS[name]}（${STATUS_LABEL[status] || status}）`}
                  onClick={() => setStage(name)}
                >
                  <span className="director-step-index" aria-hidden>
                    {complete ? "✓" : index + 1}
                  </span>
                  <span className="director-step-body">
                    <span className="director-step-label">{STAGE_LABELS[name]}</span>
                    <span className={`director-step-status tone-${statusTone(status)}`}>
                      <span className="director-step-dot" aria-hidden />
                      {STATUS_LABEL[status] || status}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </nav>

      {stage === "g0" && (
        <Card>
          <CardBody>
            <h2>G0 锁卡</h2>
            <div className="row gap-2">
              <Field label="生成模式" hint="Ref2VA 走六段式多图参考；T2VA / I2VA / L2VA / FL2VA 走三字段（首尾帧锚点依赖帧锚图）。">
                <Select
                  value={project.g0.mode || "Ref2VA"}
                  onChange={(event) => {
                    const nextMode = event.target.value;
                    saveG0({
                      g0: {
                        ...project.g0,
                        mode: nextMode,
                        assetMode: nextMode === "Ref2VA" ? "M2" : "M1",
                      },
                    });
                  }}
                >
                  {(options?.g0?.modes ?? ["Ref2VA", "T2VA", "I2VA", "L2VA", "FL2VA"]).map((mode) => (
                    <option key={mode} value={mode}>
                      {MODE_LABELS[mode] || mode}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="模型档" hint={`上限 ${activeModelTier.maxSeconds} 秒。`}>
                <Select
                  value={project.g0.modelTier || "H3"}
                  onChange={(event) => {
                    const nextTier = modelTiers.find((tier) => tier.id === event.target.value) || modelTiers[0];
                    const nextDuration = nextTier.durationTiers.includes(project.g0.durationTier)
                      ? project.g0.durationTier
                      : nextTier.durationTiers.includes(8)
                        ? 8
                        : nextTier.durationTiers[nextTier.durationTiers.length - 1];
                    saveG0({
                      g0: { ...project.g0, modelTier: nextTier.id, durationTier: nextDuration },
                    });
                  }}
                >
                  {modelTiers.map((tier) => (
                    <option key={tier.id} value={tier.id}>
                      {tier.id}（≤{tier.maxSeconds}s）
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="画幅">
                <Select
                  value={project.g0.aspect}
                  onChange={(event) => saveG0({ g0: { ...project.g0, aspect: event.target.value } })}
                >
                  <option value="9:16">9:16</option>
                  <option value="16:9">16:9</option>
                </Select>
              </Field>
              <Field label="时长档（秒）">
                <Select
                  value={String(project.g0.durationTier)}
                  onChange={(event) => saveG0({ g0: { ...project.g0, durationTier: Number(event.target.value) } })}
                >
                  {durationTiers.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <div className="row gap-2">
              <Field label="画风基底">
                <Select
                  value={project.g0.styleBase}
                  onChange={(event) => saveG0({ g0: { ...project.g0, styleBase: event.target.value } })}
                >
                  <option value="">请选择</option>
                  {styleBases.map((base) => (
                    <option key={base.id} value={base.id}>
                      {base.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="影调美术卡（可选）" hint="24 张影调卡翻译成 H3 英文风格句；选择后自动注入每段编译首行。">
                <Select
                  value={project.g0.styleCard || ""}
                  onChange={(event) => saveG0({ g0: { ...project.g0, styleCard: event.target.value } })}
                >
                  <option value="">不选（只注入字幕防护）</option>
                  {styleCards.map((card) => (
                    <option key={card.id} value={card.id}>
                      {card.id} {card.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="素材形态" hint="Ref2VA 需 M2 出参考图；T2VA 用 M1 文字档；关键帧模式由帧锚图提供首尾帧。">
                <Select
                  value={project.g0.assetMode || "M1"}
                  onChange={(event) => saveG0({ g0: { ...project.g0, assetMode: event.target.value } })}
                >
                  {assetModes.map((mode) => (
                    <option key={mode.id} value={mode.id}>
                      {mode.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="段缝">
                <Select
                  value={project.g0.seam}
                  onChange={(event) => saveG0({ g0: { ...project.g0, seam: event.target.value } })}
                >
                  {seamOptions.map((seam) => (
                    <option key={seam.id} value={seam.id}>
                      {seam.label}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="语言">
                <Select
                  value={project.g0.language || "zh"}
                  onChange={(event) => saveG0({ g0: { ...project.g0, language: event.target.value } })}
                >
                  <option value="zh">中文（zh）</option>
                  <option value="en">英文（en）</option>
                </Select>
              </Field>
            </div>
            {selectedStyleCard && (
              <p className="muted small">
                {selectedStyleCard.id} · {selectedStyleCard.track} · 适配：{selectedStyleCard.fit}
                <br />
                H3 风格句：{selectedStyleCard.h3}
              </p>
            )}
            {project.g0.mode === "Ref2VA" && project.g0.assetMode === "M1" && (
              <InlineAlert tone="warn" title="Ref2VA 需要 M2 素材形态">
                切到 Ref2VA 时请把素材形态改为 M2，确认资产时会拦截。
              </InlineAlert>
            )}
            <h3>空间锚点</h3>
            <Field label="固定物（逗号分隔）">
              <Input
                key={`furniture-${project.space.furniture.join("|")}`}
                defaultValue={project.space.furniture.join("，")}
                onBlur={(event) =>
                  saveG0({
                    space: {
                      ...project.space,
                      furniture: event.target.value
                        .split(/[，,]/)
                        .map((value) => value.trim())
                        .filter(Boolean),
                    },
                  })
                }
              />
            </Field>
            <Field label="站位表（谁=哪里，逗号分隔）" hint="例如：顾深=书桌后，苏念=门口内侧。至少一条。">
              <Input
                key={`positions-${project.space.positions.map((item) => `${item.who}=${item.where}`).join("|")}`}
                defaultValue={project.space.positions.map((item) => `${item.who}=${item.where}`).join("，")}
                placeholder="顾深=书桌后"
                onBlur={(event) =>
                  saveG0({
                    space: {
                      ...project.space,
                      positions: parsePositions(event.target.value),
                    },
                  })
                }
              />
            </Field>
            <Field label="方位词（逗号分隔，至少 3 个）" hint="例如：左，右，中，门口。用于镜头左右定向与轴线一致。">
              <Input
                key={`directions-${project.space.directions.join("|")}`}
                defaultValue={project.space.directions.join("，")}
                placeholder="左，右，中"
                onBlur={(event) =>
                  saveG0({
                    space: {
                      ...project.space,
                      directions: event.target.value
                        .split(/[，,]/)
                        .map((value) => value.trim())
                        .filter(Boolean),
                    },
                  })
                }
              />
            </Field>
            <Field label="门/窗（名称=开合状态，逗号分隔）" hint="例如：木门=closed，窗=open。没有可留空。">
              <Input
                key={`doors-${project.space.doors.map((item) => `${item.name}=${item.state}`).join("|")}`}
                defaultValue={project.space.doors.map((item) => `${item.name}=${item.state}`).join("，")}
                placeholder="木门=closed"
                onBlur={(event) =>
                  saveG0({
                    space: {
                      ...project.space,
                      doors: parseDoors(event.target.value),
                    },
                  })
                }
              />
            </Field>
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("g0")}
                icon={<CheckCircle2 size={14} />}
                onClick={() => confirm("g0")}
              >
                确认锁卡
              </Button>
              <Button variant="ghost" onClick={() => reopen("g0")} disabled={!canStage("g0")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "outline" && (
        <Card>
          <CardBody>
            <h2>大纲</h2>
            {streamPanel}
            {project.outline ? (
              <OutlineView outline={project.outline} />
            ) : (
              <EmptyState title="还没有大纲" description="点击「生成大纲」调用现有提示词助手。" />
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("outline")}
                onClick={generateOutline}
              >
                生成大纲
              </Button>
              <Button onClick={() => confirm("outline")} disabled={!canStage("outline")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("outline")} disabled={!canStage("outline")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "script" && (
        <Card>
          <CardBody>
            <h2>剧本</h2>
            {streamPanel}
            {project.entry === "script" && (
              <InlineAlert tone={project.scriptCheck.status === "skipped" ? "warn" : "info"} title="剧本体检">
                {project.scriptCheck.status === "skipped"
                  ? `已跳过（${project.scriptCheck.at}）`
                  : project.scriptCheck.status === "done"
                    ? `已完成，${project.scriptCheck.issues.length} 条问题`
                    : "尚未体检"}
              </InlineAlert>
            )}
            {project.script ? (
              <ScriptView script={project.script} />
            ) : (
              <EmptyState title="还没有剧本" description="点击「生成剧本 / 体检」。" />
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("script")}
                onClick={generateScript}
              >
                {project.entry === "script" ? "剧本体检" : "生成剧本"}
              </Button>
              {project.entry === "script" && (
                <Button
                  variant="ghost"
                  disabled={!canStage("script")}
                  onClick={() => call(() => api.directorScriptSkip(projectId))}
                >
                  跳过体检
                </Button>
              )}
              <Button onClick={() => confirm("script")} disabled={!canStage("script")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("script")} disabled={!canStage("script")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "assets" && (
        <Card>
          <CardBody>
            <h2>资产（9 图预算）</h2>
            {streamPanel}
            <p className="muted small">
              已用 {project.assets.items.filter((item) => item.slot).length} / {project.assets.budget} 个图槽。
              资产图 = Ideogram 纯文生图 → RelayVSR ×2。
            </p>
            <p className="muted small">
              第一步「抽取资产」只生成资产清单与出图提示词；第二步用行内「生成」单图出图，或点「生成全部图」。
              当前待生成 {pendingAssetCount} 张。
            </p>
            {options && (!options.ideogram.ready || !options.upscale.ready) && (
              <InlineAlert tone="danger" title="出图依赖缺失">
                {[options.ideogram.reason, options.upscale.reason].filter(Boolean).join("；")}
              </InlineAlert>
            )}
            {project.assets.items.length === 0 ? (
              <EmptyState title="还没有资产清单" description="先「抽取资产」。" />
            ) : (
              <table className="director-table">
                <thead>
                  <tr>
                    <th>槽位</th>
                    <th>角色</th>
                    <th>名称</th>
                    <th>seed</th>
                    <th>状态</th>
                    <th>预览</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {project.assets.items.map((item: DirectorAsset) => (
                    <tr key={item.id}>
                      <td>{item.slot ?? "文字档"}</td>
                      <td>
                        {ROLE_LABEL[item.role] || item.role}
                        {item.role === "frame" ? ` · ${item.anchor === "last" ? "尾帧" : "首帧"}` : ""}
                      </td>
                      <td>{item.name}</td>
                      <td>
                        <Input
                          value={edit[item.id]?.seed ?? ""}
                          onChange={(event) =>
                            setEdit((current) => ({
                              ...current,
                              [item.id]: { ...(current[item.id] || { prompt: item.prompt }), seed: event.target.value },
                            }))
                          }
                        />
                      </td>
                      <td>
                        <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                      </td>
                      <td>
                        {item.image.path ? (
                          <button
                            type="button"
                            className="asset-thumb-btn"
                            onClick={() => setPreviewAsset(item)}
                            aria-label={`查看大图：${item.name}`}
                            title="点击查看大图"
                          >
                            <img
                              src={api.mediaUrl(item.image.path)}
                              alt={item.name}
                              style={{ width: 72, height: 72, objectFit: "cover" }}
                            />
                          </button>
                        ) : (
                          <span className="muted small">—</span>
                        )}
                      </td>
                      <td>
                        <Button
                          size="sm"
                          disabled={!item.slot || item.textOnly}
                          onClick={() =>
                            call(() =>
                              api.directorAssetRegenerate(projectId, item.id, {
                                seed: edit[item.id]?.seed ? Number(edit[item.id].seed) : undefined,
                                prompt: edit[item.id]?.prompt,
                              }),
                            )
                          }
                        >
                          {item.image.path ? "重出" : "生成"}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("assets")}
                onClick={generateAssets}
              >
                抽取资产
              </Button>
              <Button
                loading={act.isPending}
                disabled={!canStage("assets") || pendingAssetCount === 0}
                onClick={() => call(() => api.directorAssetsGenerate(projectId))}
              >
                生成全部图
              </Button>
              <Button onClick={() => setAnchorOpen(true)}>新增帧锚图</Button>
              <Button onClick={() => confirm("assets")} disabled={!canStage("assets")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("assets")} disabled={!canStage("assets")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      <Modal
        open={anchorOpen}
        onOpenChange={setAnchorOpen}
        title="新增帧锚图"
        description="帧锚图用于锁定首帧或构图；会占用一个 9 图预算槽。"
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setAnchorOpen(false)}>
              取消
            </Button>
            <Button
              disabled={!anchorName.trim() || !anchorPrompt.trim()}
              onClick={() => {
                const next = {
                  items: [
                    ...project.assets.items,
                    {
                      role: "frame",
                      name: anchorName,
                      anchor: anchorKind,
                      prompt: anchorPrompt,
                      definition: anchorPrompt,
                      seed: null,
                    },
                  ],
                  budget: project.assets.budget,
                  warnings: [],
                };
                setAnchorName("");
                setAnchorPrompt("");
                setAnchorOpen(false);
                saveG0({ assets: next });
              }}
            >
              添加帧锚
            </Button>
          </>
        }
      >
        <Field label="名称">
          <Input value={anchorName} onChange={(event) => setAnchorName(event.target.value)} />
        </Field>
        <Field label="锚点类型" hint="I2VA 取首帧、L2VA 取尾帧、FL2VA 需各一张首帧与尾帧。">
          <Select value={anchorKind} onChange={(event) => setAnchorKind(event.target.value as "first" | "last")}>
            <option value="first">首帧（first）</option>
            <option value="last">尾帧（last）</option>
          </Select>
        </Field>
        <Field label="出图提示词" hint="可多行填写主体、构图、光线、风格与禁止项。">
          <textarea
            className="input textarea"
            rows={6}
            value={anchorPrompt}
            onChange={(event) => setAnchorPrompt(event.target.value)}
            placeholder="例如：稻田水边，小孩蹲着，手指伸进泥水，水面浮起铜扣和半湿信件…"
          />
        </Field>
      </Modal>

      <ImageLightbox
        open={previewAsset !== null}
        onOpenChange={(open) => {
          if (!open) setPreviewAsset(null);
        }}
        src={previewAsset ? api.mediaUrl(previewAsset.image.path) : ""}
        alt={previewAsset?.name || ""}
        title="资产预览"
        caption={previewAsset ? `${ROLE_LABEL[previewAsset.role] || previewAsset.role} · ${previewAsset.name}` : ""}
      />

      <ModelReadDialog
        open={renderReadOpen}
        onOpenChange={setRenderReadOpen}
        title={
          <span className="row gap-2">
            <BookOpen size={18} /> 渲染 · 必读
          </span>
        }
        description="生成视频的模型组合、默认参数、依赖模型与目录结构。"
        items={renderReadItems}
        dependencies={renderProfile?.dependencies ?? []}
        modelsRoot={renderProfile?.modelsRoot ?? ""}
        selectedCheckpointName={selectedRenderCheckpoint?.name}
        onOpenAssets={() => onNavigate("#/assets")}
      />

      {stage === "shots" && (
        <Card>
          <CardBody>
            <h2>分镜段</h2>
            {streamPanel}
            {project.shots.length === 0 ? (
              <EmptyState title="还没有分镜段" description="点击「切分镜」。" />
            ) : (
              <div className="director-stack">
                {project.shots.map((shot: DirectorShot) => (
                  <div key={shot.index} className="wb-card">
                    <header className="wb-card-head">
                      <strong>
                        段 {shot.index} · {shot.title}
                      </strong>
                      <Badge>{shot.durationS}s</Badge>
                      <Badge>{shot.cuts.length} 镜</Badge>
                    </header>
                    <div className="wb-card-body">
                      {shot.cuts.map((cut) => (
                        <p key={cut.n} className="small">
                          [{cut.n}] {cut.at.toFixed(2)}s · {cut.framing} · {cut.angle} · {cut.camera} — {cut.action}
                        </p>
                      ))}
                      <p className="muted small">环境声：{shot.ambient || "—"} · 音乐：{shot.music}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="row gap-2">
              <Button
                variant="primary"
                loading={act.isPending}
                disabled={!canStage("shots")}
                onClick={generateShots}
              >
                切分镜
              </Button>
              <Button onClick={() => confirm("shots")} disabled={!canStage("shots")}>
                确认并继续
              </Button>
              <Button variant="ghost" onClick={() => reopen("shots")} disabled={!canStage("shots")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "compile" && (
        <Card>
          <CardBody>
            <h2>H3 提示词</h2>
            {project.shots.length === 0 ? (
              <EmptyState title="没有分镜段" description="先完成分镜。" />
            ) : (
              <div className="director-stack">
                {project.shots.map((shot) => (
                  <div key={shot.index} className="wb-card">
                    <header className="wb-card-head">
                      <strong>
                        段 {shot.index} · {shot.title}
                      </strong>
                      {shot.prompt.stale && <Badge tone="warn">过期</Badge>}
                      {shot.prompt.defects.length > 0 && <Badge tone="danger">{shot.prompt.defects.length} 缺陷</Badge>}
                      {shot.prompt.warnings.length > 0 && <Badge tone="warn">{shot.prompt.warnings.length} 警告</Badge>}
                    </header>
                    <div className="wb-card-body">
                      {shot.prompt.defects.length > 0 && (
                        <InlineAlert tone="danger" title={`编译阻断（${shot.prompt.defects.length}）`}>
                          <ul style={{ margin: 0, paddingLeft: 18 }}>
                            {shot.prompt.defects.map((item, index) => (
                              <li key={`defect-${index}`}>{issueText(item)}</li>
                            ))}
                          </ul>
                        </InlineAlert>
                      )}
                      {shot.prompt.warnings.length > 0 && (
                        <InlineAlert tone="warn" title={`机检警告（${shot.prompt.warnings.length}）`}>
                          <ul style={{ margin: 0, paddingLeft: 18 }}>
                            {shot.prompt.warnings.map((item, index) => (
                              <li key={`warning-${index}`}>{issueText(item)}</li>
                            ))}
                          </ul>
                        </InlineAlert>
                      )}
                      <textarea
                        className="input textarea mono"
                        rows={12}
                        value={shot.prompt.text}
                        onChange={(event) => {
                          const value = event.target.value;
                          void queryClient.setQueryData(
                            ["director-project", projectId],
                            (old: { project?: DirectorProject } | undefined) => {
                              if (!old?.project) return old;
                              return {
                                project: {
                                  ...old.project,
                                  shots: old.project.shots.map((item) =>
                                    item.index === shot.index
                                      ? { ...item, prompt: { ...item.prompt, text: value } }
                                      : item,
                                  ),
                                },
                              };
                            },
                          );
                        }}
                        onBlur={(event) =>
                          call(() => api.directorPatchShot(projectId, shot.index, { promptText: event.target.value }))
                        }
                      />
                      <div className="row gap-2">
                        <Button
                          size="sm"
                          loading={act.isPending}
                          disabled={!canStage("compile")}
                          onClick={() => call(() => api.directorCompile(projectId, shot.index, { thinking: thinkingLevel }))}
                        >
                          编译
                        </Button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
            <div className="row gap-2">
              <Button variant="primary" onClick={() => confirm("compile")} disabled={!canStage("compile")}>
                确认提示词
              </Button>
              <Button variant="ghost" onClick={() => reopen("compile")} disabled={!canStage("compile")}>
                打回重开
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {stage === "render" && (
        <Card>
          <CardBody>
            <div className="render-head">
              <h2>渲染</h2>
              <div className="render-combo">
                <span className="render-combo-title">生成模型组合</span>
                <span title={selectedRenderCheckpoint?.name || "默认主模型"}>
                  <Badge tone="accent" className="render-combo-badge">
                    {shortModelName(selectedRenderCheckpoint?.name || "默认主模型")}
                  </Badge>
                </span>
                {(project.render.lora || renderFixed?.lora) && (
                  <span title={project.render.lora || renderFixed?.lora}>
                    <Badge tone="neutral" className="render-combo-badge">
                      LoRA {shortModelName(project.render.lora || renderFixed?.lora || "")}
                    </Badge>
                  </span>
                )}
                <Badge tone="neutral">
                  {project.render.sampler || renderFixed?.sampler || "euler"} · {project.render.steps || renderFixed?.steps || 8} 步
                </Badge>
                <Badge tone="neutral">SelfLift {selfLift.enabled ? `${selfLift.scale}×` : "关闭"}</Badge>
                <Badge tone="neutral">DiT {project.render.quantDit || renderFixed?.quantDit || "int8"}</Badge>
                <Button
                  size="sm"
                  variant="secondary"
                  icon={<BookOpen size={14} />}
                  disabled={renderProfileQuery.isLoading}
                  onClick={() => setRenderReadOpen(true)}
                >
                  必读
                </Button>
              </div>
            </div>
            <div className="render-settings-row">
              <RenderSettings
                project={project}
                options={options}
                profile={renderProfile}
                onSave={(patch) => call(() => api.directorRenderSettings(projectId, patch))}
              />
              <div className="render-settings-actions">
                <Button
                  variant="primary"
                  icon={<Play size={14} />}
                  loading={act.isPending}
                  disabled={running || stages.compile !== "confirmed"}
                  onClick={() => call(() => api.directorRender(projectId))}
                >
                  开始生成
                </Button>
                <Button icon={<Square size={14} />} disabled={!running} onClick={() => call(() => api.directorStop(projectId))}>
                  停止
                </Button>
                <Button icon={<RefreshCw size={14} />} onClick={() => call(() => api.directorRegenerate(projectId, 0))}>
                  重跑首段
                </Button>
                <Button onClick={() => call(() => api.directorMerge(projectId))}>重新合成</Button>
                <Button variant="ghost" onClick={() => call(() => api.directorResetRender(projectId))}>
                  重置渲染
                </Button>
                <Button
                  icon={<FileDown size={14} />}
                  loading={exportFeed.isPending}
                  onClick={() => exportFeed.mutate()}
                >
                  导出投喂包
                </Button>
              </div>
            </div>
            <div className="render-progress" aria-live="polite">
              <div className="render-progress-head">
                <div className="render-progress-title">
                  <strong>{renderState}</strong>
                  <span className="muted small">{renderDetail}</span>
                </div>
                <span className="muted small">
                  {renderDone} / {renderTotal} 段
                  {activeProgress ? ` · ${activeProgress}` : ""}
                </span>
              </div>
              <Progress
                value={overallPct}
                tone={renderStatus === "failed" ? "danger" : allShotsDone ? "success" : "accent"}
              />
              {renderShots.length > 0 && (
                <div className="render-shot-list">
                  {renderShots.map((shot) => (
                    <div key={shot.index} className="render-shot-row">
                      <span className="render-shot-index">第 {shot.index} 段</span>
                      <Badge tone={SHOT_STATUS_TONE[shot.status] || "neutral"}>
                        {SHOT_STATUS_LABEL[shot.status] || shot.status}
                      </Badge>
                      {shot.error && <span className="render-shot-error small">{shot.error}</span>}
                    </div>
                  ))}
                </div>
              )}
            </div>
            {project.final.path && (
              <div className="render-preview">
                <div className="render-preview-head">
                  <h3>渲染结果</h3>
                  <span className="muted small">成片预览</span>
                </div>
                <video
                  key={`${project.final.path}-${project.updatedAt || ""}`}
                  controls
                  controlsList="nodownload"
                  disablePictureInPicture
                  onContextMenu={(event) => event.preventDefault()}
                  preload="metadata"
                  src={api.mediaUrl(project.final.path)}
                />
                <ul className="artifact-list">
                  <li className="artifact-row">
                    <Badge tone="neutral">成片</Badge>
                    <span className="mono truncate artifact-path" title={project.final.path}>
                      {project.final.path}
                    </span>
                    <CopyButton value={project.final.path} label="路径" />
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => void api.reveal(project.final.path).catch(() => undefined)}
                    >
                      定位
                    </Button>
                  </li>
                </ul>
              </div>
            )}
            {project.feed.dir && (
              <ul className="artifact-list">
                <li className="artifact-row">
                  <Badge tone="neutral">投喂包</Badge>
                  <span className="mono truncate artifact-path" title={project.feed.dir}>
                    {project.feed.dir}
                  </span>
                  <CopyButton value={project.feed.dir} label="路径" />
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void api.reveal(project.feed.dir).catch(() => undefined)}
                  >
                    定位
                  </Button>
                </li>
              </ul>
            )}
          </CardBody>
        </Card>
      )}
    </div>
  );
}

function StreamText({ text, placeholder }: { text: string; placeholder: string }) {
  const ref = useRef<HTMLPreElement>(null);
  useEffect(() => {
    const node = ref.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [text]);
  return (
    <pre ref={ref} className={`director-stream-text ${text ? "" : "is-empty"}`}>
      {text || placeholder}
    </pre>
  );
}

function RenderSettings({
  project,
  options,
  profile,
  onSave,
}: {
  project: DirectorProject;
  options: DirectorOptions | undefined;
  profile?: MinimalProfile;
  onSave: (patch: Record<string, unknown>) => void;
}) {
  const dims = options?.dimensions.find(
    (item) => item.aspect === project.g0.aspect && Math.abs(item.megapixels - project.render.megapixels) < 1e-6,
  );
  const model = selectedRenderModel(project, profile);
  const checkpoints = profile?.checkpoints ?? [];
  return (
    <div className="render-settings-main">
      <label className="render-inline-field render-model-field">
        <span className="field-label">基础模型</span>
        <Select
          aria-label="基础模型"
          value={model.value}
          disabled={checkpoints.length === 0}
          onChange={(event) => onSave({ checkpoint: event.target.value })}
        >
          {checkpoints.length === 0 && (
            <option value={model.value}>{profile ? "没有可用基础模型" : "正在读取模型…"}</option>
          )}
          {checkpoints.length > 0 && !model.item && <option value={model.value}>{model.value}</option>}
          {checkpoints.map((item) => (
            <option key={item.value || item.name} value={item.value}>
              {item.name}
              {item.experimental ? "（实验）" : ""}
            </option>
          ))}
        </Select>
      </label>
      <label className="render-inline-field">
        <span className="field-label">分辨率</span>
        <Select
          aria-label="分辨率"
          value={String(project.render.megapixels)}
          onChange={(event) => onSave({ megapixels: Number(event.target.value) })}
        >
          {[0.3, 0.4, 0.5, 0.6, 0.8, 1.0].map((value) => (
            <option key={value} value={value}>
              {value} MP
            </option>
          ))}
        </Select>
      </label>
      <Switch
        checked={project.render.selfLift.enabled}
        onCheckedChange={(value) => onSave({ selfLift: { ...project.render.selfLift, enabled: value } })}
        label="SelfLift ×2"
      />
      <span className="muted small">
        {dims
          ? project.render.selfLift.enabled
            ? `${dims.width2x}×${dims.height2x}`
            : `${dims.width}×${dims.height}`
          : ""}
      </span>
    </div>
  );
}
