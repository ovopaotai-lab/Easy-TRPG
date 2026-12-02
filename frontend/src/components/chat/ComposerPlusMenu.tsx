import React, { useEffect, useRef } from "react";
import {
  Brain,
  FileText,
  Film,
  FolderOpen,
  ImagePlus,
  Loader2,
  Minimize2,
  Plus,
  Scissors,
  Sparkles,
  Users,
} from "lucide-react";
import { useAppStore } from "../../stores/useAppStore";
import type { ExperienceMode } from "../../types/api";

export interface ComposerPlusMenuProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  experienceMode: ExperienceMode;
  disabled?: boolean;
  uploadingVideo?: boolean;
  summarizing?: boolean;
  hasSummary?: boolean;
  hasAuthorNote?: boolean;
  selectedCardsCount?: number;
  cotEnabled: boolean;
  historyOptEnabled?: boolean;
  historyOptSavedTokens?: number;
  contextTokensEst?: number;
  maxContextTokens?: number;
  contextClampedByEngine?: boolean;
  summarizedCount?: number;
  onPickImage: () => void;
  onPickVideo: () => void;
  onOpenGallery: () => void;
  onOpenCards: () => void;
  onOpenSummary: () => void;
  onOpenAuthorNote: () => void;
  onToggleCot: () => void;
  onToggleHistoryOpt?: () => void;
  onCompressContext: () => void;
}

export function ComposerPlusMenu({
  open,
  onOpenChange,
  experienceMode,
  disabled,
  uploadingVideo,
  summarizing,
  hasSummary,
  hasAuthorNote,
  selectedCardsCount = 0,
  cotEnabled,
  historyOptEnabled = true,
  historyOptSavedTokens = 0,
  contextTokensEst = 0,
  maxContextTokens = 98304,
  contextClampedByEngine = false,
  summarizedCount = 0,
  onPickImage,
  onPickVideo,
  onOpenGallery,
  onOpenCards,
  onOpenSummary,
  onOpenAuthorNote,
  onToggleCot,
  onToggleHistoryOpt,
  onCompressContext,
}: ComposerPlusMenuProps) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const lang = useAppStore((s) => s.lang);
  const isEn = lang === "en-US";

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest("[data-plus-popover-toggle='true']")) return;
      if (wrapRef.current && target && !wrapRef.current.contains(target)) {
        onOpenChange(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onOpenChange(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onOpenChange]);

  const maxTok = Math.max(2048, maxContextTokens);
  const ratio = Math.min(1, Math.max(0, contextTokensEst / maxTok));
  const pct = contextTokensEst > 0 ? Math.max(2, Math.round(ratio * 100)) : 0;
  const estK = (Math.round(contextTokensEst / 100) / 10).toFixed(1).replace(/\.0$/, "");
  const maxK = Math.round(maxTok / 1024);
  const meterColor = ratio >= 0.9 ? "var(--danger)" : ratio >= 0.75 ? "var(--warn)" : "var(--accent)";
  const hasIndicator =
    experienceMode === "pro" && (selectedCardsCount > 0 || Boolean(hasSummary) || Boolean(hasAuthorNote));

  const runAndClose = (fn: () => void) => {
    onOpenChange(false);
    fn();
  };

  return (
    <div ref={wrapRef} className="relative">
      <button
        type="button"
        data-plus-popover-toggle="true"
        onClick={() => onOpenChange(!open)}
        className="relative inline-flex h-7 w-7 sm:h-8 sm:w-8 items-center justify-center rounded-lg border transition hover:opacity-90"
        style={{
          borderColor: open ? "var(--accent)" : "var(--border-subtle)",
          background: open ? "var(--accent-soft)" : "var(--bg-elevated)",
          color: open ? "var(--accent)" : "var(--text-secondary)",
        }}
        title={isEn ? "More tools" : "更多工具"}
        aria-expanded={open}
        aria-label={isEn ? "More tools" : "更多工具"}
      >
        <Plus className={`h-4 w-4 transition-transform duration-150 ${open ? "rotate-45" : ""}`} />
        {!open && hasIndicator && (
          <span
            className="absolute right-1 top-1 h-1.5 w-1.5 rounded-full"
            style={{ background: "var(--accent)" }}
          />
        )}
      </button>

      {open && (
        <div
          className={`absolute bottom-full left-0 z-30 mb-2 max-w-[calc(100vw-24px)] rounded-2xl border p-2.5 shadow-2xl ${
            experienceMode === "simple" ? "w-[260px] sm:w-[280px]" : "w-[320px] sm:w-[360px]"
          }`}
          style={{
            background: "var(--bg-panel)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          {experienceMode === "simple" ? (
            <>
              <div className="grid grid-cols-3 gap-1.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => runAndClose(onPickImage)}
                  className="flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                >
                  <ImagePlus className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                  <span className="truncate">{isEn ? "Image" : "图片"}</span>
                </button>

                <button
                  type="button"
                  disabled={uploadingVideo}
                  onClick={() => runAndClose(onPickVideo)}
                  className="flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110 disabled:opacity-50"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                >
                  <Film className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                  <span className="truncate">{uploadingVideo ? (isEn ? "Uploading" : "上传中") : isEn ? "Video" : "视频"}</span>
                </button>

                <button
                  type="button"
                  onClick={() => runAndClose(onOpenGallery)}
                  className="flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                >
                  <FolderOpen className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                  <span className="truncate">{isEn ? "Gallery" : "图库"}</span>
                </button>
              </div>

              <div
                className="mt-2 border-t pt-2 text-xs"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <button
                  type="button"
                  onClick={onToggleCot}
                  className="flex w-full items-center justify-between gap-1 rounded-xl border px-3 py-2 text-left transition hover:brightness-110"
                  style={{
                    borderColor: cotEnabled ? "var(--accent)" : "var(--border-subtle)",
                    background: cotEnabled ? "var(--accent-soft)" : "var(--bg-elevated)",
                    color: cotEnabled ? "var(--accent)" : "var(--text-secondary)",
                  }}
                >
                  <span className="inline-flex items-center gap-1.5 min-w-0">
                    <Brain className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{isEn ? "Thinking" : "思考"}</span>
                  </span>
                  <span className="text-[10px] font-semibold">{cotEnabled ? (isEn ? "On" : "开") : isEn ? "Off" : "关"}</span>
                </button>
              </div>
            </>
          ) : (
            <>
              <div>
                <div className="mb-1 px-0.5 text-[10px] font-medium" style={{ color: "var(--text-muted)" }}>
                  {isEn ? "Attach" : "插入"}
                </div>
                <div className="grid grid-cols-4 gap-1.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => runAndClose(onPickImage)}
                    className="relative flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                  >
                    <ImagePlus className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                    <span className="truncate">{isEn ? "Image" : "图片"}</span>
                  </button>

                  <button
                    type="button"
                    disabled={uploadingVideo}
                    onClick={() => runAndClose(onPickVideo)}
                    className="relative flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110 disabled:opacity-50"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                  >
                    <Film className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                    <span className="truncate">{uploadingVideo ? (isEn ? "Uploading" : "上传中") : isEn ? "Video" : "视频"}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => runAndClose(onOpenGallery)}
                    className="relative flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                  >
                    <FolderOpen className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                    <span className="truncate">{isEn ? "Gallery" : "图库"}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => runAndClose(onOpenCards)}
                    className="relative flex flex-col items-center justify-center gap-1 rounded-xl border py-2 px-1 transition hover:brightness-110"
                    style={{
                      borderColor: selectedCardsCount > 0 ? "var(--accent)" : "var(--border-subtle)",
                      background: selectedCardsCount > 0 ? "var(--accent-soft)" : "var(--bg-elevated)",
                      color: selectedCardsCount > 0 ? "var(--accent)" : "var(--text-primary)",
                    }}
                  >
                    <Users className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                    <span className="truncate">{isEn ? "Cards" : "角色卡"}</span>
                    {selectedCardsCount > 0 && (
                      <span
                        className="absolute right-1.5 top-1 rounded-full px-1 text-[9px] font-semibold leading-tight"
                        style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                      >
                        {selectedCardsCount}
                      </span>
                    )}
                  </button>
                </div>
              </div>

              <div className="mt-2 border-t pt-2" style={{ borderColor: "var(--border-subtle)" }}>
                <div className="mb-1 px-0.5 text-[10px] font-medium" style={{ color: "var(--text-muted)" }}>
                  {isEn ? "TRPG Tools" : "跑团辅助"}
                </div>
                <div className="grid grid-cols-2 gap-1.5 text-xs">
                  <button
                    type="button"
                    onClick={() => runAndClose(onOpenSummary)}
                    className="flex items-center justify-between gap-1 rounded-xl border px-2.5 py-2 text-left transition hover:brightness-110"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                  >
                    <span className="inline-flex items-center gap-1.5 min-w-0">
                      <FileText className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
                      <span className="truncate">{isEn ? "Summary" : "前情备忘"}</span>
                    </span>
                    {hasSummary && (
                      <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: "var(--accent)" }} />
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={() => runAndClose(onOpenAuthorNote)}
                    className="flex items-center justify-between gap-1 rounded-xl border px-2.5 py-2 text-left transition hover:brightness-110"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-primary)" }}
                  >
                    <span className="inline-flex items-center gap-1.5 min-w-0">
                      <Sparkles className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
                      <span className="truncate">{isEn ? "Author Note" : "导演备注"}</span>
                    </span>
                    {hasAuthorNote && (
                      <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: "var(--accent)" }} />
                    )}
                  </button>
                </div>
              </div>

              <div
                className="mt-2 border-t pt-2 grid grid-cols-2 gap-1.5 text-xs"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <button
                  type="button"
                  onClick={onToggleCot}
                  className="flex items-center justify-between gap-1 rounded-xl border px-2.5 py-2 text-left transition hover:brightness-110"
                  style={{
                    borderColor: cotEnabled ? "var(--accent)" : "var(--border-subtle)",
                    background: cotEnabled ? "var(--accent-soft)" : "var(--bg-elevated)",
                    color: cotEnabled ? "var(--accent)" : "var(--text-secondary)",
                  }}
                >
                  <span className="inline-flex items-center gap-1.5 min-w-0">
                    <Brain className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{isEn ? "Thinking" : "思考"}</span>
                  </span>
                  <span className="text-[10px] font-semibold">{cotEnabled ? (isEn ? "On" : "开") : isEn ? "Off" : "关"}</span>
                </button>

                {onToggleHistoryOpt && (
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => onToggleHistoryOpt()}
                    className="flex items-center justify-between gap-1 rounded-xl border px-2.5 py-2 text-left transition hover:brightness-110 disabled:opacity-40"
                    style={{
                      borderColor: historyOptEnabled ? "var(--accent)" : "var(--border-subtle)",
                      background: historyOptEnabled ? "var(--accent-soft)" : "var(--bg-elevated)",
                      color: historyOptEnabled ? "var(--accent)" : "var(--text-secondary)",
                    }}
                    title={
                      isEn
                        ? "Strip stale status panels and choices from older turns in the prompt"
                        : "自动剔除历史回合的旧代码与旧状态栏，仅保留历史正文与最新状态栏（不改存档与界面显示）"
                    }
                  >
                    <span className="inline-flex items-center gap-1.5 min-w-0">
                      <Scissors className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{isEn ? "Trim History" : "历史精简"}</span>
                    </span>
                    <span className="text-[10px] font-semibold">{historyOptEnabled ? (isEn ? "On" : "开") : isEn ? "Off" : "关"}</span>
                  </button>
                )}
              </div>

              <div
                className="mt-2.5 flex items-center justify-between gap-2.5 border-t pt-2.5"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <div className="flex-1 min-w-0 space-y-1">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-medium" style={{ color: "var(--text-secondary)" }}>
                      {isEn ? "Context" : "上下文"}
                      {summarizedCount > 0 && (
                        <span className="ml-1.5 text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {isEn ? `Summarized ${summarizedCount}` : `已压 ${summarizedCount} 条`}
                        </span>
                      )}
                      {historyOptSavedTokens >= 200 && (
                        <span className="ml-1.5 text-[10px]" style={{ color: "var(--success)" }}>
                          {isEn ? "Saved " : "已省 "}
                          {(Math.round(historyOptSavedTokens / 100) / 10).toFixed(1).replace(/\.0$/, "")}K
                        </span>
                      )}
                    </span>
                    <span
                      className="font-mono text-[10px]"
                      style={{ color: "var(--text-muted)" }}
                      title={
                        contextClampedByEngine
                          ? isEn
                            ? "Clamped to local engine context limit"
                            : "已按本地引擎实际窗口自动锁定安全上限，防止超窗报错或爆显存"
                          : undefined
                      }
                    >
                      {estK}K / {maxK}K
                      {contextClampedByEngine && (
                        <span className="ml-1 rounded px-1 py-0 text-[9px]" style={{ background: "var(--bg-input)" }}>
                          {isEn ? "Cap" : "锁"}
                        </span>
                      )}
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ background: "var(--bg-input)" }}>
                    <div
                      className="h-full rounded-full transition-all"
                      style={{ width: `${pct}%`, background: meterColor }}
                    />
                  </div>
                </div>
                <button
                  type="button"
                  disabled={summarizing || disabled}
                  onClick={() => runAndClose(onCompressContext)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-medium transition hover:brightness-110 disabled:opacity-50"
                  style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                >
                  {summarizing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Minimize2 className="h-3.5 w-3.5" />}
                  {summarizing ? (isEn ? "Compressing" : "压缩中") : isEn ? "Compress" : "压缩"}
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
