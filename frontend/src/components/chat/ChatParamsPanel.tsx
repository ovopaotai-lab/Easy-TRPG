import React, { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, RotateCcw, Save, Sliders } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";

type ParamSource = "chat" | "project" | "global";

interface InheritedEntry {
  value: any;
  source: "project" | "global";
}

const ADVANCED_KEYS = new Set([
  "top_k",
  "min_p",
  "frequency_penalty",
  "presence_penalty",
  "max_context_k",
  "context_mode",
  "context",
  "keep_recent_messages",
  "worldbook_scan_depth",
  "auto_summarize",
  "auto_summarize_ratio",
]);

function SourcePill({ source, isEn }: { source: ParamSource; isEn: boolean }) {
  if (source === "chat") {
    return (
      <span
        className="rounded px-1.5 py-0.5 text-[10px] font-medium"
        style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
      >
        {isEn ? "Chat" : "本对话"}
      </span>
    );
  }
  return (
    <span
      className="rounded px-1.5 py-0.5 text-[10px]"
      style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
    >
      {source === "project" ? (isEn ? "Card" : "剧本") : isEn ? "Global" : "全局"}
    </span>
  );
}

export function ChatParamsPanel() {
  const { activeChat, projects, activeProjectId, settings, lang, selectChat, notify } = useAppStore();
  const isEn = lang === "en-US";
  const [draft, setDraft] = useState<Record<string, any>>({});
  const [saving, setSaving] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const activeProj = useMemo(
    () => projects.find((p) => p.id === (activeChat?.project_id || activeProjectId)),
    [projects, activeChat?.project_id, activeProjectId]
  );

  useEffect(() => {
    const raw = activeChat?.chat_params && typeof activeChat.chat_params === "object" ? activeChat.chat_params : {};
    const cleaned: Record<string, any> = {};
    for (const [k, v] of Object.entries(raw)) {
      if (v !== null && v !== undefined && v !== "") cleaned[k] = v;
    }
    setDraft(cleaned);
    if (Object.keys(cleaned).some((k) => ADVANCED_KEYS.has(k))) {
      setShowAdvanced(true);
    }
  }, [activeChat?.id, activeChat?.chat_params]);

  const inherited = useMemo<Record<string, InheritedEntry>>(() => {
    const effModel = String(activeChat?.model || settings?.model || "");
    const modelOverrides = ((settings?.model_params || {}) as Record<string, Record<string, any>>)[effModel] || {};
    const projComp = (activeProj?.completion_params || {}) as Record<string, any>;
    const projIndependent = activeProj ? !activeProj.use_global_params : false;

    const getGlobal = (k: string, fallback: any) => {
      if (modelOverrides[k] !== undefined && modelOverrides[k] !== null) return modelOverrides[k];
      const sVal = (settings as Record<string, any> | undefined)?.[k];
      if (sVal !== undefined && sVal !== null && sVal !== "") return sVal;
      return fallback;
    };

    const resolveField = (k: string, fallback: any): InheritedEntry => {
      if (projIndependent && projComp[k] !== undefined && projComp[k] !== null && projComp[k] !== "") {
        return { value: projComp[k], source: "project" };
      }
      return { value: getGlobal(k, fallback), source: "global" };
    };

    const resolveSumEnabled = (): InheritedEntry => {
      if (projIndependent && activeProj?.auto_summarize !== undefined) {
        return { value: Boolean(activeProj.auto_summarize), source: "project" };
      }
      return { value: settings?.auto_summarize ?? true, source: "global" };
    };

    const resolveSumRatio = (): InheritedEntry => {
      const pRatio = Number(activeProj?.auto_summarize_ratio || 0);
      if (pRatio > 0) return { value: Math.max(0.45, Math.min(0.95, pRatio)), source: "project" };
      const gRatio = Number(settings?.auto_summarize_ratio || 0.75);
      return { value: Math.max(0.45, Math.min(0.95, gRatio > 0 ? gRatio : 0.75)), source: "global" };
    };

    return {
      temperature: resolveField("temperature", 0.7),
      top_p: resolveField("top_p", 0.95),
      top_k: resolveField("top_k", 40),
      min_p: resolveField("min_p", 0.05),
      repetition_penalty: resolveField("repetition_penalty", 1.0),
      frequency_penalty: resolveField("frequency_penalty", 0.0),
      presence_penalty: resolveField("presence_penalty", 0.0),
      max_tokens: resolveField("max_tokens", 8192),
      thinking_budget: resolveField("thinking_budget", 1024),
      max_context_k: resolveField("max_context_k", 96),
      context_mode: resolveField("context_mode", "tokens"),
      context: resolveField("context", activeProj?.max_context_turns ?? 96),
      keep_recent_messages: resolveField("keep_recent_messages", 6),
      worldbook_scan_depth: resolveField("worldbook_scan_depth", 5),
      auto_summarize: resolveSumEnabled(),
      auto_summarize_ratio: resolveSumRatio(),
    };
  }, [activeChat?.model, activeProj, settings]);

  if (!activeChat) return null;

  const overrideCount = Object.keys(draft).length;
  const isOverridden = (k: string) => draft[k] !== undefined && draft[k] !== null;
  const effValue = (k: string) => (isOverridden(k) ? draft[k] : inherited[k]?.value);
  const effSource = (k: string): ParamSource => (isOverridden(k) ? "chat" : inherited[k]?.source || "global");

  const setNumField = (k: string, raw: string) => {
    if (raw.trim() === "") return;
    const n = Number(raw);
    if (!Number.isFinite(n)) return;
    setDraft((prev) => ({ ...prev, [k]: n }));
  };

  const clearField = (k: string) => {
    setDraft((prev) => {
      const next = { ...prev };
      delete next[k];
      return next;
    });
  };

  const handleApply = async () => {
    setSaving(true);
    try {
      await apiFetch(`/api/chats/${activeChat.id}/params`, {
        method: "PUT",
        body: JSON.stringify({ chat_params: draft }),
      });
      await selectChat(activeChat.id);
      notify(
        overrideCount > 0
          ? isEn
            ? `Applied ${overrideCount} chat override(s)`
            : `已应用 ${overrideCount} 项本对话临时参数（不影响剧本与全局）`
          : isEn
          ? "Restored inherited defaults"
          : "本对话已恢复继承剧本/全局参数"
      );
    } catch (e: any) {
      notify(e?.message || (isEn ? "Failed to save chat params" : "保存对话参数失败"));
    } finally {
      setSaving(false);
    }
  };

  const handleResetAll = async () => {
    setSaving(true);
    try {
      setDraft({});
      await apiFetch(`/api/chats/${activeChat.id}/params`, {
        method: "PUT",
        body: JSON.stringify({ chat_params: {} }),
      });
      await selectChat(activeChat.id);
      notify(isEn ? "Cleared chat overrides" : "已清空本对话临时覆盖，恢复继承默认参数");
    } catch (e: any) {
      notify(e?.message || (isEn ? "Reset failed" : "重置失败"));
    } finally {
      setSaving(false);
    }
  };

  const coreSliders: Array<{
    key: string;
    label: string;
    min: number;
    max: number;
    step: number;
  }> = [
    { key: "temperature", label: isEn ? "Temperature" : "温度 (Temperature)", min: 0, max: 2, step: 0.05 },
    { key: "top_p", label: isEn ? "Top P" : "核采样 (Top P)", min: 0.05, max: 1, step: 0.05 },
    { key: "repetition_penalty", label: isEn ? "Repeat Penalty" : "重复惩罚", min: 0.8, max: 1.5, step: 0.02 },
  ];

  const coreNumbers: Array<{ key: string; label: string; min: number; max: number; step: number }> = [
    { key: "max_tokens", label: isEn ? "Max Output" : "单轮输出上限", min: 256, max: 65536, step: 256 },
    { key: "thinking_budget", label: isEn ? "Think Budget" : "思考预算", min: 0, max: 32768, step: 128 },
  ];

  const advNumbers: Array<{ key: string; label: string; min: number; max: number; step: number }> = [
    { key: "top_k", label: "Top K", min: 0, max: 500, step: 1 },
    { key: "min_p", label: "Min P", min: 0, max: 1, step: 0.01 },
    { key: "frequency_penalty", label: isEn ? "Freq Penalty" : "频率惩罚", min: -2, max: 2, step: 0.05 },
    { key: "presence_penalty", label: isEn ? "Pres Penalty" : "存在惩罚", min: -2, max: 2, step: 0.05 },
    { key: "max_context_k", label: isEn ? "Context (K)" : "上下文窗 (K)", min: 4, max: 512, step: 4 },
    { key: "context", label: isEn ? "Max Turns" : "轮数上限", min: 1, max: 512, step: 2 },
    { key: "keep_recent_messages", label: isEn ? "Keep Recent" : "保底消息数", min: 2, max: 32, step: 1 },
    { key: "worldbook_scan_depth", label: isEn ? "WB Depth" : "世界书扫描深度", min: 1, max: 30, step: 1 },
  ];

  const ratioPct = Math.round(Number(effValue("auto_summarize_ratio") || 0.75) * 100);

  return (
    <div className="space-y-3 text-xs">
      {/* Priority Banner */}
      <div
        className="rounded-xl border p-2.5 space-y-1.5"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 font-semibold" style={{ color: "var(--accent)" }}>
            <Sliders className="h-3.5 w-3.5" />
            {isEn ? "Chat Parameter Overrides" : "本对话临时参数"}
          </span>
          <span
            className="rounded-full px-2 py-0.5 text-[10px] font-medium"
            style={{
              background: overrideCount > 0 ? "var(--accent-soft)" : "var(--bg-elevated)",
              color: overrideCount > 0 ? "var(--accent)" : "var(--text-muted)",
            }}
          >
            {overrideCount > 0 ? (isEn ? `${overrideCount} overridden` : `已覆盖 ${overrideCount} 项`) : isEn ? "Inherited" : "跟随继承"}
          </span>
        </div>
        <div className="text-[11px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          {isEn ? (
            <>
              Precedence: <strong style={{ color: "var(--text-primary)" }}>Chat</strong> &gt; Card &gt; Global
            </>
          ) : (
            <>
              优先级：<strong style={{ color: "var(--text-primary)" }}>对话参数</strong> &gt; 剧本参数 &gt; 全局参数
            </>
          )}
        </div>
        <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
          {isEn ? "Applies to this chat only; card and global settings stay unchanged." : "仅对当前对话生效，不会修改剧本卡设定或全局配置。"}
        </div>
      </div>

      {/* Core Sampling & Output */}
      <div className="space-y-2.5">
        <div className="text-[11px] font-semibold" style={{ color: "var(--text-secondary)" }}>
          {isEn ? "Core Sampling & Output" : "核心采样与输出"}
        </div>

        {coreSliders.map((item) => {
          const val = Number(effValue(item.key));
          const src = effSource(item.key);
          const overridden = isOverridden(item.key);
          return (
            <div
              key={item.key}
              className="rounded-xl border p-2 space-y-1.5"
              style={{
                borderColor: overridden ? "var(--accent)" : "var(--border-subtle)",
                background: "var(--bg-input)",
              }}
            >
              <div className="flex items-center justify-between gap-1.5">
                <div className="flex items-center gap-1.5 min-w-0">
                  <span className="truncate font-medium">{item.label}</span>
                  <SourcePill source={src} isEn={isEn} />
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <input
                    type="number"
                    min={item.min}
                    max={item.max}
                    step={item.step}
                    value={Number.isFinite(val) ? val : ""}
                    onChange={(e) => setNumField(item.key, e.target.value)}
                    className="w-16 rounded border px-1.5 py-0.5 text-right font-mono text-[11px] outline-none"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  {overridden && (
                    <button
                      type="button"
                      onClick={() => clearField(item.key)}
                      title={isEn ? "Reset to inherited" : "恢复继承值"}
                      className="rounded p-1 hover:opacity-80"
                      style={{ color: "var(--text-muted)" }}
                    >
                      <RotateCcw className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>
              <input
                type="range"
                min={item.min}
                max={item.max}
                step={item.step}
                value={Number.isFinite(val) ? val : item.min}
                onChange={(e) => setDraft((prev) => ({ ...prev, [item.key]: Number(e.target.value) }))}
                className="w-full accent-[var(--accent)]"
              />
            </div>
          );
        })}

        <div className="grid grid-cols-2 gap-2">
          {coreNumbers.map((item) => {
            const val = Number(effValue(item.key));
            const src = effSource(item.key);
            const overridden = isOverridden(item.key);
            return (
              <div
                key={item.key}
                className="rounded-xl border p-2 space-y-1"
                style={{
                  borderColor: overridden ? "var(--accent)" : "var(--border-subtle)",
                  background: "var(--bg-input)",
                }}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] truncate" style={{ color: "var(--text-secondary)" }}>
                    {item.label}
                  </span>
                  {overridden ? (
                    <button
                      type="button"
                      onClick={() => clearField(item.key)}
                      title={isEn ? "Reset to inherited" : "恢复继承值"}
                      className="rounded p-0.5 hover:opacity-80"
                      style={{ color: "var(--accent)" }}
                    >
                      <RotateCcw className="h-2.5 w-2.5" />
                    </button>
                  ) : (
                    <SourcePill source={src} isEn={isEn} />
                  )}
                </div>
                <input
                  type="number"
                  min={item.min}
                  max={item.max}
                  step={item.step}
                  value={Number.isFinite(val) ? val : ""}
                  onChange={(e) => setNumField(item.key, e.target.value)}
                  className="w-full rounded border px-2 py-1 font-mono text-[11px] outline-none"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* Collapsible Advanced Sampling & Context */}
      <div className="border-t pt-2.5 space-y-2.5" style={{ borderColor: "var(--border-subtle)" }}>
        <button
          type="button"
          onClick={() => setShowAdvanced((v) => !v)}
          className="flex w-full items-center justify-between text-[11px] font-semibold hover:opacity-85"
          style={{ color: "var(--text-secondary)" }}
        >
          <span>{isEn ? "Advanced Sampling & Context" : "进阶采样与上下文控制"}</span>
          {showAdvanced ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        </button>

        {showAdvanced && (
          <div className="space-y-2">
            <div className="grid grid-cols-2 gap-2">
              {advNumbers.map((item) => {
                const val = Number(effValue(item.key));
                const src = effSource(item.key);
                const overridden = isOverridden(item.key);
                return (
                  <div
                    key={item.key}
                    className="rounded-xl border p-2 space-y-1"
                    style={{
                      borderColor: overridden ? "var(--accent)" : "var(--border-subtle)",
                      background: "var(--bg-input)",
                    }}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[10px] truncate" style={{ color: "var(--text-secondary)" }}>
                        {item.label}
                      </span>
                      {overridden ? (
                        <button
                          type="button"
                          onClick={() => clearField(item.key)}
                          title={isEn ? "Reset to inherited" : "恢复继承值"}
                          className="rounded p-0.5 hover:opacity-80"
                          style={{ color: "var(--accent)" }}
                        >
                          <RotateCcw className="h-2.5 w-2.5" />
                        </button>
                      ) : (
                        <SourcePill source={src} isEn={isEn} />
                      )}
                    </div>
                    <input
                      type="number"
                      min={item.min}
                      max={item.max}
                      step={item.step}
                      value={Number.isFinite(val) ? val : ""}
                      onChange={(e) => setNumField(item.key, e.target.value)}
                      className="w-full rounded border px-2 py-1 font-mono text-[11px] outline-none"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div
                className="rounded-xl border p-2 space-y-1"
                style={{
                  borderColor: isOverridden("context_mode") ? "var(--accent)" : "var(--border-subtle)",
                  background: "var(--bg-input)",
                }}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px]" style={{ color: "var(--text-secondary)" }}>
                    {isEn ? "Context Mode" : "上下文模式"}
                  </span>
                  <SourcePill source={effSource("context_mode")} isEn={isEn} />
                </div>
                <select
                  value={isOverridden("context_mode") ? String(draft.context_mode) : "__inherit__"}
                  onChange={(e) => {
                    if (e.target.value === "__inherit__") clearField("context_mode");
                    else setDraft((prev) => ({ ...prev, context_mode: e.target.value }));
                  }}
                  className="w-full rounded border px-1.5 py-1 text-[11px] outline-none"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                >
                  <option value="__inherit__">{isEn ? "Inherit" : "继承"} ({String(inherited.context_mode?.value || "tokens")})</option>
                  <option value="tokens">{isEn ? "Tokens" : "按 Token 窗"}</option>
                  <option value="turns">{isEn ? "Turns" : "按对话轮数"}</option>
                </select>
              </div>

              <div
                className="rounded-xl border p-2 space-y-1"
                style={{
                  borderColor: isOverridden("auto_summarize") ? "var(--accent)" : "var(--border-subtle)",
                  background: "var(--bg-input)",
                }}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[10px]" style={{ color: "var(--text-secondary)" }}>
                    {isEn ? "Auto Summarize" : "自动摘要压缩"}
                  </span>
                  <SourcePill source={effSource("auto_summarize")} isEn={isEn} />
                </div>
                <select
                  value={
                    isOverridden("auto_summarize")
                      ? draft.auto_summarize
                        ? "on"
                        : "off"
                      : "__inherit__"
                  }
                  onChange={(e) => {
                    if (e.target.value === "__inherit__") clearField("auto_summarize");
                    else setDraft((prev) => ({ ...prev, auto_summarize: e.target.value === "on" }));
                  }}
                  className="w-full rounded border px-1.5 py-1 text-[11px] outline-none"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                >
                  <option value="__inherit__">{isEn ? "Inherit" : "继承"} ({inherited.auto_summarize?.value ? (isEn ? "On" : "开启") : isEn ? "Off" : "关闭"})</option>
                  <option value="on">{isEn ? "Force On" : "本对话强制开启"}</option>
                  <option value="off">{isEn ? "Force Off" : "本对话临时关闭"}</option>
                </select>
              </div>
            </div>

            <div
              className="rounded-xl border p-2 space-y-1"
              style={{
                borderColor: isOverridden("auto_summarize_ratio") ? "var(--accent)" : "var(--border-subtle)",
                background: "var(--bg-input)",
              }}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[10px]" style={{ color: "var(--text-secondary)" }}>
                  {isEn ? "Summarize At: " : "摘要触发水位： "}
                  <strong className="font-mono" style={{ color: "var(--text-primary)" }}>
                    {ratioPct}%
                  </strong>
                </span>
                <div className="flex items-center gap-1">
                  <SourcePill source={effSource("auto_summarize_ratio")} isEn={isEn} />
                  {isOverridden("auto_summarize_ratio") && (
                    <button
                      type="button"
                      onClick={() => clearField("auto_summarize_ratio")}
                      title={isEn ? "Reset to inherited" : "恢复继承值"}
                      className="rounded p-0.5 hover:opacity-80"
                      style={{ color: "var(--accent)" }}
                    >
                      <RotateCcw className="h-2.5 w-2.5" />
                    </button>
                  )}
                </div>
              </div>
              <input
                type="range"
                min={45}
                max={95}
                step={5}
                value={ratioPct}
                onChange={(e) =>
                  setDraft((prev) => ({ ...prev, auto_summarize_ratio: Number(e.target.value) / 100 }))
                }
                className="w-full accent-[var(--accent)]"
              />
            </div>
          </div>
        )}
      </div>

      {/* Footer Action Buttons */}
      <div className="flex items-center gap-2 border-t pt-2.5" style={{ borderColor: "var(--border-subtle)" }}>
        <button
          type="button"
          disabled={saving || overrideCount === 0}
          onClick={handleResetAll}
          className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] disabled:opacity-40"
          style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
        >
          <RotateCcw className="h-3 w-3" />
          {isEn ? "Reset All" : "全部恢复"}
        </button>
        <button
          type="button"
          disabled={saving}
          onClick={handleApply}
          className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-medium disabled:opacity-50"
          style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? (isEn ? "Saving..." : "保存中...") : isEn ? "Apply to Chat" : "应用到本对话"}
        </button>
      </div>
    </div>
  );
}
