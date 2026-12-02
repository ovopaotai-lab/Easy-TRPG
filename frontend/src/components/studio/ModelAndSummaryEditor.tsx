import React from "react";
import { Cpu, RotateCcw, Scissors } from "lucide-react";
import { ExpandableField } from "../common/ExpandableField";

const DEFAULT_COMPRESS_TPL =
  "请将「已有前情摘要」与「新增剧情片段」合并压缩为 400 字以内的紧凑前情纪要，保留关键事件、角色状态、道具变化、NPC 关系与未解伏笔，不要遗漏重要事实：\n\n【已有前情摘要】\n{{existing_summary}}\n\n【新增剧情片段】\n{{transcript}}";

interface ModelAndSummaryEditorProps {
  useGlobalParams: boolean;
  completionParams: Record<string, any>;
  autoSummarize: boolean;
  autoSummarizeRatio: number;
  summarizePrompt: string;
  onChange: (patch: {
    use_global_params?: boolean;
    completion_params?: Record<string, any>;
    auto_summarize?: boolean;
    auto_summarize_ratio?: number;
    summarize_prompt?: string;
  }) => void;
}

export function ModelAndSummaryEditor({
  useGlobalParams,
  completionParams,
  autoSummarize,
  autoSummarizeRatio,
  summarizePrompt,
  onChange,
}: ModelAndSummaryEditorProps) {
  const cp = completionParams || {};
  const isIndependent = !useGlobalParams;
  const pct = autoSummarizeRatio > 0 ? Math.round(autoSummarizeRatio * 100) : 0;

  const setComp = (k: string, v: any) => {
    onChange({ completion_params: { ...cp, [k]: v } });
  };

  return (
    <div className="space-y-3 text-xs">
      {/* A. Independent Per-Card Sampling & Context Parameters */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-semibold">
            <Cpu className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>A. 单卡独立模型采样与上下文参数</span>
          </div>
          <label className="inline-flex items-center gap-2 font-medium cursor-pointer">
            <input
              type="checkbox"
              checked={isIndependent}
              onChange={(e) => onChange({ use_global_params: !e.target.checked })}
            />
            <span>启用本剧本独立参数（优先覆盖全局模型参数）</span>
          </label>
        </div>

        {!isIndependent ? (
          <div className="rounded-xl border px-3 py-2 text-[11px]" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)", color: "var(--text-muted)" }}>
            当前设为「跟随全局模型参数」。勾选上方开关后，即可为该剧本单独指定温度、惩罚、最大输出与上下文窗大小（例如特警2 专设 24K 上下文，不影响其他剧本）。
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {(
              [
                ["temperature", "温度 (temperature)", 0.7, 0.05],
                ["top_p", "Top P", 0.95, 0.05],
                ["top_k", "Top K", 40, 1],
                ["min_p", "Min P", 0.05, 0.01],
                ["repetition_penalty", "重复惩罚", 1.0, 0.05],
                ["frequency_penalty", "频率惩罚", 0.0, 0.05],
                ["presence_penalty", "存在惩罚", 0.0, 0.05],
                ["max_tokens", "单轮输出上限", 8192, 256],
                ["thinking_budget", "思考预算 tokens", 1024, 128],
                ["max_context_k", "上下文窗 (K)", 96, 4],
                ["keep_recent_messages", "保底保留消息数", 6, 1],
                ["worldbook_scan_depth", "世界书扫描深度", 5, 1],
              ] as const
            ).map(([key, label, defVal, step]) => (
              <label key={key} className="space-y-1">
                <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
                  {label}
                </span>
                <input
                  type="number"
                  step={step}
                  value={cp[key] ?? defVal}
                  onChange={(e) => setComp(key, Number(e.target.value))}
                  className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
            ))}

            <label className="space-y-1">
              <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
                上下文限制模式
              </span>
              <select
                value={cp.context_mode || "tokens"}
                onChange={(e) => setComp("context_mode", e.target.value)}
                className="w-full rounded-lg border px-2 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <option value="tokens">按 Token 窗 (tokens)</option>
                <option value="turns">按对话轮数 (turns)</option>
              </select>
            </label>

            <label className="space-y-1">
              <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
                按轮数模式上限
              </span>
              <input
                type="number"
                value={cp.context ?? 96}
                onChange={(e) => setComp("context", Number(e.target.value))}
                className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </label>
          </div>
        )}
      </div>

      {/* B. Summarization & Compression Strategy */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-semibold">
            <Scissors className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>B. 摘要压缩策略与 Prompt 自定义</span>
          </div>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={autoSummarize}
              onChange={(e) => onChange({ auto_summarize: e.target.checked })}
            />
            <span>启用自动摘要压缩</span>
          </label>
        </div>

        <div className="space-y-1.5 rounded-xl border p-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span style={{ color: "var(--text-secondary)" }}>
              自动压缩触发阈值：{" "}
              <strong className="font-mono" style={{ color: "var(--accent)" }}>
                {pct > 0 ? `${pct}%（本卡独立）` : "跟随全局（默认 75%）"}
              </strong>
            </span>
            <div className="flex items-center gap-2">
              {pct > 0 && (
                <button
                  type="button"
                  onClick={() => onChange({ auto_summarize_ratio: 0 })}
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px]"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  <RotateCcw className="h-2.5 w-2.5" />
                  恢复跟随全局
                </button>
              )}
            </div>
          </div>
          <input
            type="range"
            min={50}
            max={95}
            step={5}
            value={pct > 0 ? pct : 75}
            onChange={(e) => onChange({ auto_summarize_ratio: Number(e.target.value) / 100 })}
            className="w-full"
          />
          <div className="flex justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
            <span>50%（更早压缩省显存）</span>
            <span>75%（均衡推荐）</span>
            <span>95%（极限保原文）</span>
          </div>
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              可用占位符：<code className="px-1">{"{{existing_summary}}"}</code>（已有摘要）、<code className="px-1">{"{{transcript}}"}</code>（新增对话原文）。留空沿用全局/内置压缩提示词。
            </span>
            <button
              type="button"
              onClick={() => onChange({ summarize_prompt: DEFAULT_COMPRESS_TPL })}
              className="shrink-0 rounded border px-2 py-0.5 text-[10px]"
              style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
            >
              填入默认模板改写
            </button>
          </div>
          <ExpandableField
            label="自定义本卡摘要压缩提示词"
            value={summarizePrompt}
            onChange={(val) => onChange({ summarize_prompt: val })}
            rows={3}
            expandedRows={10}
            placeholder="留空则跟随全局设置或内置默认压缩指令..."
          />
        </div>
      </div>
    </div>
  );
}
