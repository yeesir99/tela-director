import type { ReactNode } from "react";
import { Badge } from "../ui";

type AnyRecord = Record<string, unknown>;

function record(value: unknown): AnyRecord {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as AnyRecord) : {};
}

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : value == null ? "" : String(value).trim();
}

function textList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.map(text).filter(Boolean);
}

function recordList(value: unknown): AnyRecord[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is AnyRecord => Boolean(item) && typeof item === "object");
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="outline-field">
      <span className="outline-field-label">{label}</span>
      <div className="outline-field-body">{children}</div>
    </div>
  );
}

/**
 * Human-readable outline renderer. The model returns JSON, but directors should
 * read story beats as cards rather than raw keys and braces.
 */
export function OutlineView({ outline }: { outline: AnyRecord }) {
  const logline = text(outline.logline);
  const episodes = recordList(outline.episodes);
  const space = record(outline.spaceProposal);
  const furniture = textList(space.furniture);
  const positions = recordList(space.positions);
  const directions = textList(space.directions);
  const doors = recordList(space.doors);
  const hasSpace = furniture.length > 0 || positions.length > 0 || directions.length > 0 || doors.length > 0;
  if (!logline && episodes.length === 0 && !hasSpace) {
    return <p className="muted small">大纲没有可展示的结构化内容。</p>;
  }

  return (
    <div className="outline-view">
      {logline && (
        <div className="outline-logline">
          <span className="outline-logline-label">一句话故事</span>
          <p>{logline}</p>
        </div>
      )}

      {episodes.length > 0 && (
        <section className="outline-section" aria-label="分集大纲">
          <div className="outline-section-head">
            <h3>分集大纲</h3>
            <span className="muted small">{episodes.length} 集</span>
          </div>
          <div className="outline-episode-grid">
            {episodes.map((episode, index) => {
              const episodeIndex = text(episode.index) || String(index + 1);
              const fn = text(episode.function);
              const opening = text(episode.opening3s);
              const hooks = textList(episode.hooks);
              const paywall = text(episode.paywall);
              const endState = text(episode.endState);
              const synopsis = text(episode.synopsis);
              return (
                <article className="outline-episode" key={`${episodeIndex}-${index}`}>
                  <header className="outline-episode-head">
                    <Badge>第 {episodeIndex} 集</Badge>
                    {fn && <strong>{fn}</strong>}
                  </header>
                  {opening && (
                    <Field label="开场 3 秒">
                      <p>{opening}</p>
                    </Field>
                  )}
                  {hooks.length > 0 && (
                    <Field label="钩子">
                      <ul className="outline-hooks">
                        {hooks.map((hook, hookIndex) => (
                          <li key={hookIndex}>{hook}</li>
                        ))}
                      </ul>
                    </Field>
                  )}
                  {paywall && (
                    <Field label="付费卡点">
                      <p>{paywall}</p>
                    </Field>
                  )}
                  {endState && (
                    <Field label="结尾悬念">
                      <p>{endState}</p>
                    </Field>
                  )}
                  {synopsis && (
                    <Field label="本集梗概">
                      <p>{synopsis}</p>
                    </Field>
                  )}
                </article>
              );
            })}
          </div>
        </section>
      )}

      {hasSpace && (
        <section className="outline-section outline-space" aria-label="空间锚点建议">
          <div className="outline-section-head">
            <h3>空间锚点建议</h3>
            <span className="muted small">确认锁卡前可参考</span>
          </div>
          <div className="outline-space-grid">
            {furniture.length > 0 && (
              <Field label="固定物">
                <div className="outline-tags">
                  {furniture.map((item) => (
                    <span className="outline-tag" key={item}>
                      {item}
                    </span>
                  ))}
                </div>
              </Field>
            )}
            {positions.length > 0 && (
              <Field label="人物站位">
                <ul className="outline-positions">
                  {positions.map((position, index) => (
                    <li key={index}>
                      <strong>{text(position.who) || "人物"}</strong>
                      {text(position.where) && <span>{text(position.where)}</span>}
                    </li>
                  ))}
                </ul>
              </Field>
            )}
            {directions.length > 0 && (
              <Field label="方位">
                <div className="outline-tags">
                  {directions.map((item) => (
                    <span className="outline-tag" key={item}>
                      {item}
                    </span>
                  ))}
                </div>
              </Field>
            )}
            {doors.length > 0 && (
              <Field label="门 / 开合状态">
                <ul className="outline-doors">
                  {doors.map((door, index) => (
                    <li key={index}>
                      <strong>{text(door.name) || "门"}</strong>
                      {text(door.state) && <Badge>{text(door.state)}</Badge>}
                    </li>
                  ))}
                </ul>
              </Field>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
