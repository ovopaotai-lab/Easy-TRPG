import React, { useEffect, useState } from "react";
import { Archive, FileText, Loader2, Minimize2, RotateCcw, Save, X } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";
import type { ChatFull } from "../../types/api";

export function SummaryModal({
  chat,
  summarizing,
  onCompress,
  onSaved,
  onClose,
}: {
  chat: ChatFull;
  summarizing: boolean;
  onCompress: (archiveChapter?: boolean) => Promise<void>;
  onSaved: () => Promise<void>;
  onClose: () => void;
}) {
  const { notify } = useAppStore();
  const [draft, setDraft] = useState(chat.summary || "");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setDraft(chat.summary || "");
  }, [chat.id, chat.summary]);

  const totalMsgs = chat.messages?.length || 0;
  const sumCount = Math.min(chat.summarized_count || 0, Math.max(0, totalMsgs));

  const saveSummary = async () => {
    setSaving(true);
    try {
      await apiFetch(`/api/chats/${chat.id}`, {
        method: "PUT",
        body: JSON.stringify({ summary: draft }),
      });
      await onSaved();
      notify("前情备忘已保存");
    } catch (err: any) {
      notify(err?.message || "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const resetPoint = async () => {
    setSaving(true);
    try {
      await apiFetch(`/api/chats/${chat.id}`, {
        method: "PUT",
        body: JSON.stringify({ summarized_count: 0 }),
      });
      await onSaved();
      notify("已重置压缩点");
    } catch (err: any) {
      notify(err?.message || "重置失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 sm:p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[88vh] w-full max-w-2xl flex-col rounded-2xl border shadow-2xl"
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-center justify-between border-b px-4 py-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <FileText className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span>前情备忘</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭"
            className="rounded-lg p-1 hover:opacity-80"
            style={{ color: "var(--text-muted)" }}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
          <div
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 py-2"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
          >
            <span style={{ color: "var(--text-secondary)" }}>
              已压缩 {sumCount} / {totalMsgs} 条消息
            </span>
            {sumCount > 0 && (
              <button
                type="button"
                disabled={saving || summarizing}
                onClick={() => void resetPoint()}
                className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] hover:opacity-80 disabled:opacity-50"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
              >
                <RotateCcw className="h-3 w-3" />
                重置压缩点
              </button>
            )}
          </div>

          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={7}
            placeholder="暂无前情备忘，可点击下方「压缩上下文」由 AI 自动生成，或手动输入要点…"
            className="w-full rounded-xl border p-3 text-xs leading-relaxed outline-none"
            style={{
              background: "var(--bg-input)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={summarizing}
                onClick={() => void onCompress(false)}
                className="inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 font-medium disabled:opacity-50"
                style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
              >
                {summarizing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Minimize2 className="h-3.5 w-3.5" />}
                {summarizing ? "压缩中" : "压缩上下文"}
              </button>
              <button
                type="button"
                disabled={summarizing}
                onClick={() => void onCompress(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 font-medium disabled:opacity-50"
                style={{
                  borderColor: "var(--border-subtle)",
                  background: "var(--bg-elevated)",
                  color: "var(--text-primary)",
                }}
              >
                <Archive className="h-3.5 w-3.5" />
                归档章节
              </button>
            </div>
            <button
              type="button"
              disabled={saving}
              onClick={() => void saveSummary()}
              className="inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 font-medium disabled:opacity-50"
              style={{
                borderColor: "var(--accent)",
                background: "var(--accent-soft)",
                color: "var(--accent)",
              }}
            >
              <Save className="h-3.5 w-3.5" />
              保存
            </button>
          </div>

          {(chat.chapters?.length ?? 0) > 0 && (
            <div className="space-y-2 border-t pt-3" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="font-semibold">已归档章节 ({chat.chapters.length})</div>
              <div className="space-y-1.5">
                {chat.chapters.map((ch) => (
                  <div
                    key={ch.id}
                    className="rounded-xl border p-2.5 space-y-1"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                  >
                    <div className="font-medium" style={{ color: "var(--accent)" }}>
                      {ch.title}
                    </div>
                    <div className="leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {ch.summary}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
