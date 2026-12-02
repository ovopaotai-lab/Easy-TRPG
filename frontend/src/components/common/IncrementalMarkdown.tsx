import React, { memo, useMemo, useState } from "react";
import { marked } from "marked";
import DOMPurify from "dompurify";
import { Brain, Database } from "lucide-react";
import { t } from "../../i18n";
import { useAppStore } from "../../stores/useAppStore";

marked.setOptions({ breaks: true, gfm: true });

function normalizeDetailsMarkdown(markdown: string): string {
  let s = (markdown || "").replace(/<!--[\s\S]*?-->/g, "");
  // Ensure blank lines around summary/details tags so marked renders inner Markdown (bold, lists, blockquotes) cleanly
  s = s.replace(/(<details\b[^>]*>)[ \t]*\n(?!\n)/gi, "$1\n");
  s = s.replace(/(<\/summary>)[ \t]*\n(?!\n)/gi, "$1\n\n");
  s = s.replace(/\n(?!\n)[ \t]*(<\/details>)/gi, "\n\n$1");
  return s.replace(/\n{3,}/g, "\n\n").trim();
}

function splitMarkdownBlocks(body: string): string[] {
  if (!body) return [];
  const lines = body.split("\n");
  const blocks: string[] = [];
  let buf: string[] = [];
  let detailsDepth = 0;
  let inFence = false;

  const flush = () => {
    const joined = buf.join("\n").trim();
    if (joined) blocks.push(joined);
    buf = [];
  };

  for (const ln of lines) {
    const trimmed = ln.trim();
    if (/^```/.test(trimmed)) {
      inFence = !inFence;
    }
    if (!inFence && trimmed === "" && detailsDepth === 0) {
      flush();
      continue;
    }
    buf.push(ln);
    if (!inFence) {
      const opens = (ln.match(/<details\b[^>]*>/gi) || []).length;
      const closes = (ln.match(/<\/details>/gi) || []).length;
      detailsDepth = Math.max(0, detailsDepth + opens - closes);
    }
  }
  flush();
  return blocks;
}

const CompletedBlock = memo(function CompletedBlock({ markdown }: { markdown: string }) {
  const html = useMemo(() => {
    const normalized = normalizeDetailsMarkdown(markdown);
    const raw = marked.parse(normalized) as string;
    return DOMPurify.sanitize(raw, {
      FORBID_TAGS: ["script", "style", "iframe", "object", "embed", "form", "input"],
    });
  }, [markdown]);

  return <div className="prose-trpg" dangerouslySetInnerHTML={{ __html: html }} />;
});

function splitStructuredSegments(rawText: string, stripTrailingChoices = false) {
  let working = rawText || "";

  // Extract <think>...</think> (handles multiple closed, unclosed, and orphan closing tags)
  const thinkParts: string[] = [];
  working = working.replace(/<think(?:ing)?>([\s\S]*?)<\/think(?:ing)?>/gi, (_, inner) => {
    const cleanInner = String(inner || "").trim();
    if (cleanInner) thinkParts.push(cleanInner);
    return "";
  });
  const openThink = working.match(/<think(?:ing)?>([\s\S]*)$/i);
  if (openThink) {
    const cleanOpen = String(openThink[1] || "").trim();
    if (cleanOpen) thinkParts.push(cleanOpen);
    working = working.slice(0, openThink.index);
  }
  const orphanClose = working.match(/<\/think(?:ing)?>/i);
  if (orphanClose && orphanClose.index !== undefined) {
    const beforeClose = working.slice(0, orphanClose.index).trim();
    if (beforeClose) thinkParts.push(beforeClose);
    working = working.slice(orphanClose.index + orphanClose[0].length);
  }
  const think = thinkParts.join("\n\n").trim();
  working = working.trim();

  // Extract <memory>...</memory>
  let memory = "";
  const closedMem = working.match(/<memory>([\s\S]*?)<\/memory>/i);
  if (closedMem) {
    memory = closedMem[1].trim();
    working = working.replace(/<memory>[\s\S]*?<\/memory>/gi, "").trim();
  }

  // Strip <state_patch>, <status>, and immersion-breaking [System Notice: ...]/[系统提示：...] banners
  working = working
    .replace(/<state_patch>[\s\S]*?<\/state_patch>/gi, "")
    .replace(/<status(?:\s+[^>]*)?>[\s\S]*?<\/status>/gi, "")
    .replace(/＜status＞[\s\S]*?＜\/status＞/gi, "")
    .replace(/^[ \t]*(?:>[ \t]*)?(?:\*{1,2})?[【\[](?:系统提示|系统播报|系统公告|GM提示|主持人提示|System Notice|System Prompt|GM Notice|GM Hint)\s*[：:][^\n\]】]*(?:[】\]](?:\*{1,2})?)?[ \t]*$/gim, "")
    .replace(/[【\[](?:系统提示|系统播报|系统公告|GM提示|主持人提示|System Notice|System Prompt|GM Notice|GM Hint)\s*[：:][^\n\]】]*[】\]]/gi, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();

  // Strip trailing contiguous option block ONLY when rendered as cards in bottom dock
  if (stripTrailingChoices) {
    working = working.replace(
      /<details[^>]*>\s*<summary>\s*行动推荐\s*<\/summary>[\s\S]*?<\/details>/gi,
      ""
    ).trim();

    const lines = working.split("\n");
    let endIdx = lines.length - 1;
    while (
      endIdx >= 0 &&
      (!lines[endIdx].trim() ||
        /^(?:[【\[]\s*)?(?:自定义行动|自由行动|自由输入|自动行动)|你可以无视以上建议/.test(lines[endIdx].trim()))
    ) {
      endIdx--;
    }
    let optCount = 0;
    let firstOptIdx = -1;
    for (let i = endIdx; i >= 0; i--) {
      if (/^\s*[1-9][\.、．\)]\s+/.test(lines[i])) {
        optCount++;
        firstOptIdx = i;
      } else if (!lines[i].trim() && optCount > 0) {
        continue;
      } else {
        break;
      }
    }
    if (optCount >= 2 && firstOptIdx >= 0) {
      let cut = firstOptIdx;
      while (cut > 0 && !lines[cut - 1].trim()) {
        cut--;
      }
      if (
        cut > 0 &&
        /^(?:[*#>\s]*)(?:你打算怎么做|接下来|可选行动|行动建议|你可以|---|\*\*\*)/.test(lines[cut - 1].trim())
      ) {
        cut--;
        while (cut > 0 && !lines[cut - 1].trim()) {
          cut--;
        }
      }
      working = lines.slice(0, cut).join("\n").trim();
    }
  }

  // Extract fenced ```html blocks for sandboxed iframe rendering
  const htmlBlocks: string[] = [];
  working = working.replace(/```html\s*\n([\s\S]*?)```/gi, (_, inner) => {
    const idx = htmlBlocks.length;
    htmlBlocks.push(inner);
    return `\n\n__HTML_SANDBOX_${idx}__\n\n`;
  });

  return { think, memory, body: working, htmlBlocks };
}

interface Props {
  content: string;
  isStreaming?: boolean;
  stripTrailingChoices?: boolean;
  variant?: string;
}

export function IncrementalMarkdown({ content, isStreaming, stripTrailingChoices = false, variant }: Props) {
  const [thinkOpen, setThinkOpen] = useState(false);
  const [memOpen, setMemOpen] = useState(false);
  const lang = useAppStore((s) => s.lang);

  const { think, memory, body, htmlBlocks } = useMemo(
    () => splitStructuredSegments(content, stripTrailingChoices),
    [content, stripTrailingChoices]
  );

  // Split body on blank lines OUTSIDE <details> blocks so nested tactical panels never break
  const paragraphs = useMemo(() => splitMarkdownBlocks(body), [body]);

  const completedCount = isStreaming && paragraphs.length > 0 ? paragraphs.length - 1 : paragraphs.length;
  const variantCls = variant === "tactical-terminal" ? "prose-tactical" : "";
  const isThinkingLive = Boolean(isStreaming && think && !body);

  return (
    <div className={`space-y-2.5 ${variantCls}`.trim()}>
      {think && (
        <div
          className="rounded-lg border px-3 py-2 text-xs"
          style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
        >
          <button
            type="button"
            onClick={() => setThinkOpen((v) => !v)}
            className="flex w-full items-center gap-1.5 font-medium"
            style={{ color: "var(--text-secondary)" }}
          >
            <Brain className={`h-3.5 w-3.5 ${isThinkingLive ? "animate-pulse" : ""}`} style={{ color: "var(--accent)" }} />
            <span>{isThinkingLive ? t(lang, "chat.thinkingLive") : t(lang, "chat.thinking")}</span>
            <span className="ml-auto text-[11px]">{thinkOpen ? t(lang, "chat.hide") : t(lang, "chat.show")}</span>
          </button>
          {thinkOpen && (
            <pre className="mt-2 whitespace-pre-wrap text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {think}
            </pre>
          )}
        </div>
      )}

      {!isStreaming && think && !body && (
        <div className="text-xs italic" style={{ color: "var(--text-muted)" }}>
          {t(lang, "chat.thinkOnlyFallback")}
        </div>
      )}

      <div className="space-y-2">
        {paragraphs.slice(0, completedCount).map((p, idx) => {
          const m = p.trim().match(/^__HTML_SANDBOX_(\d+)__$/);
          if (m) {
            const rawHtml = htmlBlocks[Number(m[1])] || "";
            return (
              <iframe
                key={`hb-${idx}`}
                sandbox="allow-scripts"
                srcDoc={`<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{margin:0;padding:8px;color:#e8e6e1;background:transparent;font-family:system-ui;}</style></head><body>${rawHtml}</body></html>`}
                className="w-full min-h-[140px] rounded-lg border"
                style={{ borderColor: "var(--border-subtle)" }}
              />
            );
          }
          return <CompletedBlock key={`p-${idx}`} markdown={p} />;
        })}

        {isStreaming && paragraphs.length > completedCount && (
          <div
            className="prose-trpg"
            dangerouslySetInnerHTML={{
              __html: DOMPurify.sanitize(marked.parse(normalizeDetailsMarkdown(paragraphs[paragraphs.length - 1])) as string, {
                FORBID_TAGS: ["script", "style", "iframe", "object", "embed", "form", "input"],
              }),
            }}
          />
        )}
      </div>

      {memory && (
        <div
          className="rounded-lg border px-3 py-2 text-xs"
          style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
        >
          <button
            type="button"
            onClick={() => setMemOpen((v) => !v)}
            className="flex w-full items-center gap-1.5 font-medium"
            style={{ color: "var(--text-secondary)" }}
          >
            <Database className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>{t(lang, "chat.memory")}</span>
            <span className="ml-auto text-[11px]">{memOpen ? t(lang, "chat.hide") : t(lang, "chat.view")}</span>
          </button>
          {memOpen && (
            <pre className="mt-2 whitespace-pre-wrap text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {memory}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}
