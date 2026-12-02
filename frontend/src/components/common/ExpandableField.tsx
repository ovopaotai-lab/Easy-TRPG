import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Maximize2, Minimize2, X } from "lucide-react";

export interface ExpandableFieldProps {
  label?: string;
  value: string;
  onChange: (val: string) => void;
  placeholder?: string;
  rows?: number;
  expandedRows?: number;
  mono?: boolean;
  modalTitle?: string;
  className?: string;
  compact?: boolean;
}

export function ExpandableField({
  label,
  value,
  onChange,
  placeholder,
  rows = 3,
  expandedRows,
  mono = false,
  modalTitle,
  className = "",
  compact = false,
}: ExpandableFieldProps) {
  const [focused, setFocused] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [fontSize, setFontSize] = useState<12 | 14 | 16>(14);

  const safeText = value ?? "";
  const targetExpandedRows = expandedRows ?? Math.max(rows + 5, 8);
  const collapsedHeight = rows === 1 ? 38 : Math.max(58, rows * 22 + 16);
  const focusedHeight = Math.min(440, Math.max(collapsedHeight, targetExpandedRows * 22 + 18));

  useEffect(() => {
    if (!modalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        setModalOpen(false);
      } else if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        e.stopPropagation();
        setModalOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [modalOpen]);

  const lineCount = safeText ? safeText.split(/\r?\n/).length : 0;
  const effectiveTitle = modalTitle || label || "全屏文本编辑";

  return (
    <div className={`space-y-1 ${className}`}>
      {label && !compact && (
        <div className="flex items-center justify-between gap-2">
          <span style={{ color: "var(--text-secondary)" }}>{label}</span>
          <div className="flex items-center gap-2 shrink-0">
            {safeText.length > 0 && (
              <span className="text-[10px] font-mono" style={{ color: "var(--text-muted)" }}>
                {safeText.length} 字
              </span>
            )}
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => setModalOpen(true)}
              className="inline-flex items-center justify-center rounded border p-1 transition hover:opacity-90"
              style={{
                borderColor: focused ? "var(--accent)" : "var(--border-subtle)",
                background: focused ? "var(--accent-soft)" : "var(--bg-input)",
                color: focused ? "var(--accent)" : "var(--text-secondary)",
              }}
              title="放大编辑"
              aria-label="放大编辑"
            >
              <Maximize2 className="h-3 w-3" />
            </button>
          </div>
        </div>
      )}

      <div className="relative">
        <textarea
          value={safeText}
          onChange={(e) => onChange(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          placeholder={placeholder}
          rows={focused ? targetExpandedRows : rows}
          className={`w-full rounded-lg border outline-none transition-all duration-150 resize-y ${
            mono ? "font-mono" : ""
          } ${compact || !label ? "pr-8" : ""}`}
          style={{
            background: "var(--bg-input)",
            borderColor: focused ? "var(--accent)" : "var(--border-subtle)",
            color: "var(--text-primary)",
            minHeight: `${focused ? focusedHeight : collapsedHeight}px`,
            maxHeight: "480px",
            padding: rows === 1 && !focused ? "7px 10px" : "8px 10px",
            lineHeight: "1.55",
          }}
        />
        {(compact || !label) && (
          <button
            type="button"
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => setModalOpen(true)}
            className="absolute right-1.5 top-1.5 inline-flex items-center justify-center rounded border p-1 opacity-80 hover:opacity-100"
            style={{
              borderColor: "var(--border-subtle)",
              background: "var(--bg-panel)",
              color: "var(--text-secondary)",
            }}
            title="放大编辑"
            aria-label="放大编辑"
          >
            <Maximize2 className="h-3 w-3" />
          </button>
        )}
      </div>

      {modalOpen &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed inset-0 z-[80] flex items-center justify-center bg-black/75 p-2 sm:p-5 backdrop-blur-sm"
            onClick={() => setModalOpen(false)}
          >
            <div
              onClick={(e) => e.stopPropagation()}
              className="flex h-[86dvh] w-[94vw] max-w-5xl flex-col rounded-2xl border shadow-2xl"
              style={{
                background: "var(--bg-panel)",
                borderColor: "var(--border-strong)",
                color: "var(--text-primary)",
              }}
            >
              <div
                className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <Maximize2 className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                  <h3 className="text-sm font-semibold truncate">{effectiveTitle}</h3>
                  <span className="text-[11px] font-mono shrink-0" style={{ color: "var(--text-muted)" }}>
                    {safeText.length} 字 · {lineCount} 行
                  </span>
                </div>

                <div className="flex items-center gap-2 shrink-0 text-xs">
                  <div
                    className="inline-flex rounded-lg border p-0.5"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
                  >
                    {(
                      [
                        [12, "小"],
                        [14, "中"],
                        [16, "大"],
                      ] as Array<[12 | 14 | 16, string]>
                    ).map(([sz, lbl]) => (
                      <button
                        key={sz}
                        type="button"
                        onClick={() => setFontSize(sz)}
                        className="rounded px-2 py-0.5 text-[11px]"
                        style={{
                          background: fontSize === sz ? "var(--accent-soft)" : "transparent",
                          color: fontSize === sz ? "var(--accent)" : "var(--text-secondary)",
                        }}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>

                  <button
                    type="button"
                    onClick={() => setModalOpen(false)}
                    className="inline-flex items-center gap-1 rounded-lg px-3 py-1 font-medium"
                    style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                  >
                    <Minimize2 className="h-3.5 w-3.5" />
                    完成收起
                  </button>
                  <button
                    type="button"
                    onClick={() => setModalOpen(false)}
                    className="rounded p-1 hover:opacity-80"
                    style={{ color: "var(--text-muted)" }}
                    title="关闭 (Esc)"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>

              <div className="flex-1 p-3 sm:p-4 overflow-hidden">
                <textarea
                  autoFocus
                  value={safeText}
                  onChange={(e) => onChange(e.target.value)}
                  placeholder={placeholder}
                  className={`h-full w-full resize-none rounded-xl border p-3.5 outline-none ${
                    mono ? "font-mono" : ""
                  }`}
                  style={{
                    background: "var(--bg-input)",
                    borderColor: "var(--border-subtle)",
                    color: "var(--text-primary)",
                    fontSize: `${fontSize}px`,
                    lineHeight: "1.65",
                  }}
                />
              </div>

              <div
                className="flex items-center justify-between border-t px-4 py-2 text-[11px]"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}
              >
                <span>内容与原表单实时双向同步，收起后记得点击外层「保存」生效</span>
                <span>快捷键：Esc / Ctrl+Enter 收起</span>
              </div>
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}
