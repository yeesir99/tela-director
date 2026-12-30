import { InlineAlert, Badge } from "../ui";

type AnyRecord = Record<string, unknown>;

function record(value: unknown): AnyRecord {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as AnyRecord) : {};
}

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : value == null ? "" : String(value).trim();
}

function recordList(value: unknown): AnyRecord[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is AnyRecord => Boolean(item) && typeof item === "object");
}

/**
 * Readable script renderer: episodes/scenes as screenplay cards and the cut
 * points as segment cards, so the director never has to read raw JSON.
 */
export function ScriptView({ script }: { script: AnyRecord }) {
  const episodes = recordList(script.episodes);
  const segments = recordList(script.segments);
  const check = record(script.check);
  const issues = recordList(check.issues);

  if (episodes.length === 0 && segments.length === 0) {
    return <p className="muted small">剧本没有可展示的结构化内容。</p>;
  }

  return (
    <div className="script-view">
      {issues.length > 0 && (
        <InlineAlert tone="warn" title={`剧本体检：${issues.length} 条问题`}>
          <ul className="script-issues">
            {issues.map((issue, index) => (
              <li key={index}>
                {text(issue.scene) ? `第 ${text(issue.scene)} 场：` : ""}
                {text(issue.message) || text(issue.code) || "有一条待处理问题"}
              </li>
            ))}
          </ul>
        </InlineAlert>
      )}
      {episodes.length === 0 && (
        <InlineAlert tone="warn" title="缺少分集场次">
          这份结果只有分镜段切分，没有剧本正文。请重新生成剧本，直到出现分集与场次。
        </InlineAlert>
      )}
      {segments.length === 0 && (
        <InlineAlert tone="warn" title="缺少分镜段切分">
          这份结果有剧本正文，但没有每段 4–15 秒的分镜段切分，后续分镜阶段无法直接使用。
        </InlineAlert>
      )}

      {episodes.length > 0 && (
        <section className="script-section" aria-label="分集剧本">
          <div className="script-section-head">
            <h3>分集剧本</h3>
            <span className="muted small">{episodes.length} 集</span>
          </div>
          <div className="script-episode-list">
            {episodes.map((episode, episodeIndex) => {
              const episodeIndexText = text(episode.index) || String(episodeIndex + 1);
              const scenes = recordList(episode.scenes);
              return (
                <article className="script-episode" key={`${episodeIndexText}-${episodeIndex}`}>
                  <header className="script-episode-head">
                    <Badge>第 {episodeIndexText} 集</Badge>
                    <span className="muted small">{scenes.length} 场</span>
                  </header>
                  {scenes.length === 0 && (
                    <p className="muted small">这一集还没有场次内容。</p>
                  )}
                  {scenes.map((scene, sceneIndex) => {
                    const sceneIndexText = text(scene.index) || String(sceneIndex + 1);
                    const slug = text(scene.slug);
                    const conflict = text(scene.conflict);
                    const body = typeof scene.text === "string" ? scene.text.trim() : text(scene.text);
                    return (
                      <section className="script-scene" key={`${sceneIndexText}-${sceneIndex}`}>
                        <header className="script-scene-head">
                          <span className="script-scene-number">第 {sceneIndexText} 场</span>
                          {slug && <strong>{slug}</strong>}
                        </header>
                        {conflict && (
                          <p className="script-conflict">
                            <span className="script-field-label">冲突</span>
                            {conflict}
                          </p>
                        )}
                        {body ? (
                          <div className="script-text">{body}</div>
                        ) : (
                          <p className="muted small">本场缺少剧本正文。</p>
                        )}
                      </section>
                    );
                  })}
                </article>
              );
            })}
          </div>
        </section>
      )}

      {segments.length > 0 && (
        <section className="script-section" aria-label="分镜段切分">
          <div className="script-section-head">
            <h3>分镜段切分</h3>
            <span className="muted small">{segments.length} 段</span>
          </div>
          <div className="script-segment-grid">
            {segments.map((segment, index) => {
              const segmentIndex = text(segment.index) || String(index + 1);
              const ep = text(segment.episode) || "1";
              const sc = text(segment.scene) || "1";
              const fn = text(segment.function);
              const duration = text(segment.durationS);
              const hook = text(segment.hook);
              return (
                <article className="script-segment" key={`${segmentIndex}-${index}`}>
                  <header className="script-segment-head">
                    <Badge>段 {segmentIndex}</Badge>
                    <span className="muted small tabular">
                      第 {ep} 集 · 第 {sc} 场
                    </span>
                  </header>
                  {fn && <strong>{fn}</strong>}
                  <div className="script-segment-meta">
                    {duration && <span>{duration} s</span>}
                    {hook && <span>钩子：{hook}</span>}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
