import { useMutation } from "@tanstack/react-query";
import { Film, Image as ImageIcon, Maximize2, Play } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../lib/api";
import { bytes } from "../lib/format";
import { roleOptions } from "../lib/modelOptions";
import type { ModelOption } from "../lib/modelOptions";
import { useCommandPreview, useModels, useValidation } from "../lib/queries";
import { queueHash } from "../lib/router";
import type { AssetProbe, Spec } from "../lib/types";
import { toast } from "../stores/toasts";
import { PathPicker } from "../components/PathPicker";
import { LibraryPickerDialog } from "../components/library/LibraryPickerDialog";
import { CommandBlock } from "../components/queue/LogPanel";
import { IssueList } from "../components/workbench/IssueList";
import {
  Badge,
  Button,
  Card,
  CardBody,
  Input,
  Select,
  Spinner,
  usePageMeta,
} from "../components/ui";

const PREVIEW_DEBOUNCE_MS = 300;

type UpscaleBlock = NonNullable<Spec["upscale"]>;

const EMPTY_UPSCALE: UpscaleBlock = {
  source: "",
  model: "",
  vae: "",
  scale: 2,
  quant: "",
  detail: null,
  colorFix: "off",
  noise: null,
  seed: null,
  tile: 0,
  tileOverlap: 0,
  batch: 0,
  overlap: 0,
  interval: 0,
};

function basename(path: string): string {
  return path.split(/[\\/]/).pop() ?? "";
}

/**
 * `roleOptions` writes a bare filename for files directly under the primary
 * root's role dir. The upscale page always sends the full path instead: tela
 * accepts it everywhere, and validation then checks the same file the engine
 * will open.
 */
function withAbsoluteValues(options: ModelOption[]): ModelOption[] {
  return options.map((option) => ({
    ...option,
    value: option.entry?.path || option.value,
  }));
}

/** Find the catalog option behind a value that may still be a bare filename. */
function matchOption(options: ModelOption[], value: string): ModelOption | undefined {
  const want = value.trim();
  if (!want) return undefined;
  const exact = options.find((option) => option.value === want);
  if (exact) return exact;
  const named = options.find(
    (option) => option.entry?.name === want || option.entry?.relPath === want,
  );
  if (named) return named;
  const lower = want.toLowerCase();
  return options.find((option) => {
    const candidate = option.value.toLowerCase();
    return candidate.endsWith(`/${lower}`) || candidate.endsWith(`\\${lower}`);
  });
}

/**
 * `#/tools/upscale` — standalone image / video super-resolution.
 *
 * The engine runs `render -i <source> --upscaler <model> -o <out>`: there is no
 * prompt, sampler or size. The page therefore has three cards only: source,
 * model, and output/validation. `initialSource` comes from the `?source=` hash
 * when opened from a job artifact or the library; it pre-fills the field but
 * never auto-submits.
 */
export function UpscalePage({
  initialSource = "",
  onNavigate,
}: {
  initialSource?: string;
  onNavigate: (hash: string) => void;
}) {
  usePageMeta("图像 / 视频超分", "放大图像或视频；视频保留帧率与音轨");
  const [spec, setSpec] = useState<Spec | null>(null);
  const [error, setError] = useState("");
  const [probe, setProbe] = useState<AssetProbe | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const modelsQuery = useModels();
  const [debounced, setDebounced] = useState<Spec | null>(null);
  const validation = useValidation(debounced, { keepPrevious: true });
  const preview = useCommandPreview(debounced, Boolean(debounced), { keepPrevious: true });

  useEffect(() => {
    if (!spec) {
      setDebounced(null);
      return;
    }
    const timer = window.setTimeout(() => setDebounced(spec), PREVIEW_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [spec]);

  useEffect(() => {
    let cancelled = false;
    api
      .defaults("upscale")
      .then((result) => {
        if (cancelled) return;
        const next = result.spec;
        if (initialSource && next.upscale) next.upscale.source = initialSource;
        setSpec(next);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [initialSource]);

  const sourcePath = spec?.upscale?.source?.trim() ?? "";
  useEffect(() => {
    if (!sourcePath) {
      setProbe(null);
      return;
    }
    let cancelled = false;
    api
      .probeAssets([sourcePath])
      .then((result) => {
        if (!cancelled) setProbe(result.assets[0] ?? null);
      })
      .catch(() => {
        if (!cancelled) setProbe(null);
      });
    return () => {
      cancelled = true;
    };
  }, [sourcePath]);

  const modelOptions = useMemo(
    () => withAbsoluteValues(roleOptions(modelsQuery.data?.models, "upscale")),
    [modelsQuery.data],
  );
  const vaeOptions = useMemo(
    () =>
      withAbsoluteValues(
        roleOptions(modelsQuery.data?.models, "vae").filter((option) =>
          /relayvsr|seedvr/i.test(option.value),
        ),
      ),
    [modelsQuery.data],
  );
  const block = spec?.upscale ?? EMPTY_UPSCALE;
  const modelValue = matchOption(modelOptions, block.model)?.value ?? block.model;
  const vaeValue = matchOption(vaeOptions, block.vae)?.value ?? block.vae;
  const issues = validation.data?.issues ?? [];
  const blocks = validation.data?.summary.block ?? 0;

  const patch = (fn: (draft: Spec) => void) => {
    if (!spec) return;
    setSpec((current) => {
      if (!current) return current;
      const draft = structuredClone(current);
      fn(draft);
      return draft;
    });
  };

  // Older drafts hold bare filenames; the engine resolves them under the role
  // dir, but the CLI contract we want is always an absolute path. Promote them
  // once the catalog is loaded so validation and argv see the same file.
  useEffect(() => {
    if (!spec || modelOptions.length === 0) return;
    const model = spec.upscale?.model ?? "";
    const vae = spec.upscale?.vae ?? "";
    const nextModel = matchOption(modelOptions, model)?.value ?? model;
    const nextVae = matchOption(vaeOptions, vae)?.value ?? vae;
    if (nextModel === model && nextVae === vae) return;
    setSpec((current) => {
      if (!current?.upscale) return current;
      const draft = structuredClone(current);
      draft.upscale!.model = nextModel;
      draft.upscale!.vae = nextVae;
      return draft;
    });
    // `spec` is intentionally omitted: re-running on every keystroke would
    // rewrite the field while the user edits the model path by hand.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modelsQuery.data]);

  const pickSource = async () => {
    try {
      const result = await api.pick({
        kind: "file",
        title: "选择要超分的图像或视频",
        filters: [
          {
            label: "图像 / 视频",
            pattern:
              "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tif;*.tiff;*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v",
          },
          { label: "图像", pattern: "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tif;*.tiff" },
          { label: "视频", pattern: "*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v" },
        ],
      });
      const path = result.paths[0];
      if (!path) return;
      patch((draft) => {
        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), source: path };
      });
    } catch (err) {
      toast.error("无法选择源文件", err instanceof ApiError ? err.message : String(err));
    }
  };

  const submit = useMutation({
    mutationFn: () => api.createJob(spec!, `超分 · ${basename(sourcePath) || "source"}`),
    onSuccess: (result) => {
      toast.success("超分任务已入队", "视频会保留帧率与音轨。");
      onNavigate(queueHash(result.job.id));
    },
    onError: (err) => toast.error("无法开始超分", err instanceof ApiError ? err.message : String(err)),
  });

  if (error) {
    return (
      <div className="page">
        <Card>
          <CardBody>
            <p className="warn-text">{error}</p>
          </CardBody>
        </Card>
      </div>
    );
  }
  if (!spec) {
    return (
      <div className="page page-loading">
        <Spinner />
        <span className="muted">正在准备超分任务…</span>
      </div>
    );
  }

  return (
    <div className="page dub-page">
      <div className="dub-head">
        <div className="dub-head-title">
          <h2>
            <Maximize2 size={18} /> 图像 / 视频超分
          </h2>
          <p className="muted small">
            用超分模型放大图像或视频；视频保留帧率与音轨，不需要提示词、采样器或尺寸。
          </p>
        </div>
        <div className="dub-head-actions">
          <Button variant="ghost" onClick={() => onNavigate("#/tools")}>
            返回工具
          </Button>
          <Button
            variant="primary"
            icon={<Play size={14} />}
            loading={submit.isPending}
            disabled={blocks > 0 || !sourcePath}
            onClick={() => submit.mutate()}
          >
            开始超分
          </Button>
        </div>
      </div>

      <div className="dub-grid">
        <Card>
          <CardBody>
            <div className="field" data-field="upscale.source">
              <span className="field-label">源图像 / 视频</span>
              <div className="row gap-2">
                <Input
                  value={block.source}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), source: event.target.value };
                    })
                  }
                  placeholder="选择一张图片或一段视频"
                  spellCheck={false}
                />
                <Button variant="secondary" icon={<ImageIcon size={13} />} onClick={() => void pickSource()}>
                  选择
                </Button>
                <Button variant="ghost" onClick={() => setPickerOpen(true)}>
                  从作品库选
                </Button>
              </div>
              {probe?.exists && (
                <span className="field-hint">
                  {probe.kind === "video" ? "视频" : "图像"}
                  {probe.width && probe.height ? ` · ${probe.width}×${probe.height}` : ""}
                  {probe.durationS ? ` · ${probe.durationS.toFixed(1)}s` : ""}
                  {probe.sizeBytes ? ` · ${bytes(probe.sizeBytes)}` : ""}
                  {probe.kind === "video" && probe.hasAudio ? " · 含音轨" : ""}
                </span>
              )}
              {probe && !probe.exists && <span className="field-hint warn-text">文件不存在：{probe.error || block.source}</span>}
            </div>

            {probe?.exists && (
              <div className="upscale-preview">
                {probe.kind === "video" ? (
                  <video src={api.mediaUrl(block.source)} controls controlsList="nodownload" preload="metadata" />
                ) : (
                  <img src={api.mediaUrl(block.source)} alt={block.source} />
                )}
              </div>
            )}

            <label className="field" data-field="upscale.model">
              <span className="field-label">超分模型</span>
              <Select
                value={modelValue}
                onChange={(event) =>
                  patch((draft) => {
                    draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), model: event.target.value };
                  })
                }
              >
                <option value="">选择超分模型…</option>
                {modelOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
                {modelValue && !modelOptions.some((option) => option.value === modelValue) && (
                  <option value={modelValue}>{modelValue}（未在模型目录中）</option>
                )}
              </Select>
              <span className="field-hint">
                {modelOptions.length === 0
                  ? "upscale_models/ 里没有超分权重，去「模型资产 → 下载中心」按需下载 RelayVSR / SeedVR2。"
                  : "应用以绝对路径传 --upscaler；RelayVSR x2 / x4 的倍率必须与文件名一致。"}
              </span>
            </label>

            <div className="form-grid-2">
              <label className="field" data-field="upscale.scale">
                <span className="field-label">放大倍率</span>
                <Input
                  type="number"
                  min={0.5}
                  max={8}
                  step={0.5}
                  value={block.scale}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), scale: Number(event.target.value) };
                    })
                  }
                />
              </label>
              <label className="field" data-field="upscale.vae">
                <span className="field-label">VAE（可留空自动发现）</span>
                <Select
                  value={vaeValue}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), vae: event.target.value };
                    })
                  }
                >
                  <option value="">（留空由引擎自动发现）</option>
                  {vaeOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                  {vaeValue && !vaeOptions.some((option) => option.value === vaeValue) && (
                    <option value={vaeValue}>{vaeValue}</option>
                  )}
                </Select>
              </label>
            </div>

            <div className="form-grid-2">
              <label className="field" data-field="upscale.quant">
                <span className="field-label">量化</span>
                <Select
                  value={block.quant}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), quant: event.target.value };
                    })
                  }
                >
                  <option value="">自动</option>
                  <option value="int8">int8</option>
                  <option value="bf16">bf16</option>
                </Select>
              </label>
              <label className="field" data-field="output.name">
                <span className="field-label">输出文件名</span>
                <Input
                  value={spec.output.name}
                  onChange={(event) =>
                    patch((draft) => {
                      draft.output.name = event.target.value;
                    })
                  }
                  placeholder="留空自动命名"
                  spellCheck={false}
                />
              </label>
            </div>

            <div className="field">
              <span className="field-label">输出目录</span>
              <PathPicker
                value={spec.output.dir}
                onChange={(value) =>
                  patch((draft) => {
                    draft.output.dir = value;
                  })
                }
                hint="留空使用设置里的默认输出目录"
              />
            </div>

            <details
              className="upscale-advanced"
              open={advanced}
              onToggle={(event) => setAdvanced((event.currentTarget as HTMLDetailsElement).open)}
            >
              <summary className="field-label">高级参数</summary>
              <div className="form-grid-2">
                <label className="field" data-field="upscale.detail">
                  <span className="field-label">detail (0–1)</span>
                  <Input
                    type="number"
                    min={0}
                    max={1}
                    step={0.05}
                    value={block.detail ?? ""}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          detail: event.target.value === "" ? null : Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.colorFix">
                  <span className="field-label">色彩修复</span>
                  <Select
                    value={block.colorFix}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), colorFix: event.target.value };
                      })
                    }
                  >
                    <option value="off">关闭</option>
                    <option value="lab">lab</option>
                    <option value="wavelet">wavelet</option>
                    <option value="adain">adain</option>
                  </Select>
                </label>
                <label className="field" data-field="upscale.noise">
                  <span className="field-label">noise（仅 SeedVR2，0–2）</span>
                  <Input
                    type="number"
                    min={0}
                    max={2}
                    step={0.05}
                    value={block.noise ?? ""}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          noise: event.target.value === "" ? null : Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.seed">
                  <span className="field-label">超分 seed</span>
                  <Input
                    type="number"
                    value={block.seed ?? ""}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          seed: event.target.value === "" ? null : Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.tile">
                  <span className="field-label">tile (px)</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.tile}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), tile: Number(event.target.value) };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.tileOverlap">
                  <span className="field-label">tile-overlap (px)</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.tileOverlap}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = {
                          ...(draft.upscale ?? EMPTY_UPSCALE),
                          tileOverlap: Number(event.target.value),
                        };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.batch">
                  <span className="field-label">batch（仅 SeedVR2）</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.batch}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), batch: Number(event.target.value) };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.overlap">
                  <span className="field-label">overlap（仅 SeedVR2）</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.overlap}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), overlap: Number(event.target.value) };
                      })
                    }
                  />
                </label>
                <label className="field" data-field="upscale.interval">
                  <span className="field-label">interval（仅 SeedVR2）</span>
                  <Input
                    type="number"
                    min={0}
                    value={block.interval}
                    onChange={(event) =>
                      patch((draft) => {
                        draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), interval: Number(event.target.value) };
                      })
                    }
                  />
                </label>
              </div>
            </details>
          </CardBody>
        </Card>

        <Card>
          <CardBody>
            <div className="row gap-2 wrap">
              <Badge tone="neutral">
                <Film size={11} /> 独立超分
              </Badge>
              <Badge tone={blocks > 0 ? "danger" : "success"}>
                {blocks > 0 ? `${blocks} 个阻断` : "可以开始"}
              </Badge>
            </div>
            <p className="muted small">
              引擎使用 <code className="mono">render -i</code> 与{' '}
              <code className="mono">--upscaler</code>，不会发送 checkpoint、提示词、采样器、宽高或帧数。
            </p>

            <IssueList issues={issues} onNavigate={onNavigate} compact />

            <span className="field-label">命令预览</span>
            {preview.data?.preview ? (
              <CommandBlock argv={preview.data.preview.argv} display={preview.data.preview.display} />
            ) : (
              <pre className="command-preview mono small">（准备中）</pre>
            )}
          </CardBody>
        </Card>
      </div>

      <LibraryPickerDialog
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        existingPaths={sourcePath ? [sourcePath] : []}
        onPick={(items) => {
          const picked = items.find((item) => item.kind === "image" || item.kind === "video");
          if (!picked) return;
          patch((draft) => {
            draft.upscale = { ...(draft.upscale ?? EMPTY_UPSCALE), source: picked.path };
          });
          setPickerOpen(false);
        }}
      />
    </div>
  );
}
