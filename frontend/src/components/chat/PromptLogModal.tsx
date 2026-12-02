import React, { useCallback, useEffect, useState } from "react";
import { Copy, RefreshCw, Terminal, X } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";
import type { PromptLogEntry } from "../../types/api";

export function PromptLogModal({ chatId, onClose }: { chatId: string; onClose: () => void }) {
  const { notify } = useAppStore();
  const [logs, setLogs] = useState<PromptLogEntry[]>([]);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [loading, setLoading] = useState(true);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiFetch<{ prompt_log?: PromptLogEntry; logs?: PromptLogEntry[] }>(
        `/api/chats/${chatId}/prompt_log`
      );
      const list = Array.isArray(res.logs) && res.logs.length > 0
        ? res.logs
        : res.prompt_log && res.prompt_log.timestamp
        ? [res.prompt_log]
        : [];
      setLogs(list);
      setSelectedIdx(0);
    } catch (err: any) {
      notify(err?.message || "读取日志失败");
    } finally {
      setLoading(false);
    }
  }, [chatId, notify]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const activeLog = logs[selectedIdx] || null;

  const copyJson = (val: unknown, label = "已复制") => {
    const txt = typeof val === "string" ? val : JSON.stringify(val, null, 2);
    navigator.clipboard.writeText(txt);
    notify(label);
  };

  const roleStyle = (role: string) => {
    if (role === "system") return { background: "var(--accent-soft)", color: "var(--accent)" };
    if (role === "assistant") return { background: "var(--success-soft)", color: "var(--success)" };
    return { background: "var(--bg-hover)", color: "var(--text-primary)" };
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 sm:p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[88vh] w-full max-w-4xl flex-col rounded-2xl border shadow-2xl"
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Terminal className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span>Prompt 日志</span>
          </div>
          <div className="flex items-center gap-2 text-xs">
            {activeLog && (
              <button
                type="button"
                onClick={() => copyJson(activeLog, "已复制完整日志 JSON")}
                className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 hover:opacity-80"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
              >
                <Copy className="h-3.5 w-3.5" />
                复制全部
              </button>
            )}
            <button
              type="button"
              onClick={() => void loadLogs()}
              className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 hover:opacity-80"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              刷新
            </button>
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
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3 text-xs">
          {loading ? (
            <div className="py-12 text-center" style={{ color: "var(--text-muted)" }}>
              读取中...
            </div>
          ) : !activeLog ? (
            <div className="py-12 text-center" style={{ color: "var(--text-muted)" }}>
              暂无日志，发送一条消息后生成
            </div>
          ) : (
            <>
              {logs.length > 1 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  {logs.map((_, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setSelectedIdx(idx)}
                      className="rounded-lg border px-2.5 py-1 text-[11px] font-medium"
                      style={{
                        borderColor: selectedIdx === idx ? "var(--accent)" : "var(--border-subtle)",
                        background: selectedIdx === idx ? "var(--accent-soft)" : "var(--bg-elevated)",
                        color: selectedIdx === idx ? "var(--accent)" : "var(--text-secondary)",
                      }}
                    >
                      {idx === 0 ? "最新" : `#${idx + 1}`}
                    </button>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                {activeLog.timestamp && (
                  <span
                    className="rounded-lg border px-2.5 py-1 text-[11px]"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                  >
                    时间: {new Date(activeLog.timestamp * 1000).toLocaleString("zh-CN", { hour12: false })}
                  </span>
                )}
                {activeLog.model && (
                  <span
                    className="rounded-lg border px-2.5 py-1 font-mono text-[11px]"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                  >
                    {activeLog.model}
                  </span>
                )}
                <span
                  className="rounded-lg border px-2.5 py-1 text-[11px]"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                >
                  上下文 ~{activeLog.estimated_context_tokens ?? 0} tok
                </span>
                <span
                  className="rounded-lg border px-2.5 py-1 text-[11px]"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                >
                  前缀 ~{activeLog.immutable_prefix_tokens ?? 0} tok
                </span>
                <span
                  className="rounded-lg border px-2.5 py-1 text-[11px]"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                >
                  历史 {activeLog.history_turns_included ?? 0}/{activeLog.history_turns_total ?? 0} 条
                </span>
                {(activeLog.summarized_count ?? 0) > 0 && (
                  <span
                    className="rounded-lg border px-2.5 py-1 text-[11px]"
                    style={{ borderColor: "var(--accent)", background: "var(--accent-soft)", color: "var(--accent)" }}
                  >
                    已压 {activeLog.summarized_count} 条
                  </span>
                )}
                {activeLog.history_optimization?.enabled && (activeLog.history_optimization.saved_tokens ?? 0) > 0 && (
                  <span
                    className="rounded-lg border px-2.5 py-1 text-[11px]"
                    style={{ borderColor: "var(--success)", background: "var(--success-soft)", color: "var(--success)" }}
                  >
                    面板精简 {activeLog.history_optimization.optimized_turns} 条 · 省 ~{activeLog.history_optimization.saved_tokens} tok
                  </span>
                )}
              </div>

              {(activeLog.triggered_worldbooks?.length ?? 0) > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                    触发世界书:
                  </span>
                  {activeLog.triggered_worldbooks!.map((w, i) => (
                    <span
                      key={i}
                      className="rounded-full px-2 py-0.5 text-[11px]"
                      style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                    >
                      {w.name || "条目"}
                    </span>
                  ))}
                </div>
              )}

              {activeLog.auto_dice_roll && (
                <details
                  className="rounded-xl border p-2.5 space-y-1.5"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                >
                  <summary className="cursor-pointer font-medium select-none">
                    后台暗骰裁定 · 1d100 = {activeLog.auto_dice_roll.total} ·{" "}
                    {activeLog.auto_dice_roll.skill || "行动判定"} (
                    {activeLog.auto_dice_roll.primary_attr} {activeLog.auto_dice_roll.primary_rank}) · 难度{" "}
                    {activeLog.auto_dice_roll.game_difficulty || "普通"} · 成功率{" "}
                    {activeLog.auto_dice_roll.success_prob}% → {activeLog.auto_dice_roll.tier_label}
                  </summary>
                  {Array.isArray(activeLog.auto_dice_roll.factors) && activeLog.auto_dice_roll.factors.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-1">
                      {activeLog.auto_dice_roll.factors.map((f: string, idx: number) => (
                        <span
                          key={idx}
                          className="rounded-md border px-2 py-0.5 text-[11px]"
                          style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                        >
                          {f}
                        </span>
                      ))}
                    </div>
                  )}
                </details>
              )}

              {activeLog.completion_params && Object.keys(activeLog.completion_params).length > 0 && (
                <details
                  className="rounded-xl border p-2.5"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                >
                  <summary className="cursor-pointer font-medium select-none">模型参数</summary>
                  <pre className="mt-2 overflow-x-auto text-[11px] font-mono" style={{ color: "var(--text-secondary)" }}>
                    {JSON.stringify(activeLog.completion_params, null, 2)}
                  </pre>
                </details>
              )}

              <div className="space-y-2">
                <div className="font-semibold">
                  请求消息 ({activeLog.assembled_messages?.length ?? 0})
                </div>
                {(activeLog.assembled_messages || []).map((m, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border p-2.5 space-y-1.5"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className="rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                          style={roleStyle(m.role)}
                        >
                          #{idx + 1} [{(m.role || "user").toUpperCase()}]
                        </span>
                        <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {(m.content || "").length} 字
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => copyJson(m.content || "", "已复制消息")}
                        className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] hover:opacity-80"
                        style={{ color: "var(--text-secondary)", background: "var(--bg-elevated)" }}
                      >
                        <Copy className="h-2.5 w-2.5" />
                        复制
                      </button>
                    </div>
                    <pre
                      className="max-h-64 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {m.content}
                    </pre>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
