import React, { useMemo, useState } from "react";
import { Dices, Package, Shield, Sparkles, Swords, Users } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";
import type { DiceRollResult, GameState } from "../../types/api";

export function StateHudPanel({ state }: { state?: GameState }) {
  const {
    activeChat,
    activeProjectId,
    projects,
    isStreaming,
    streamingChatId,
    liveAutoDiceRoll,
    liveAutoDiceChatId,
    lang,
    selectChat,
    notify,
  } = useAppStore();
  const isEn = lang === "en-US";
  const [editing, setEditing] = useState(false);
  const [jsonText, setJsonText] = useState("");

  const activeProj = projects.find((p) => p.id === activeProjectId);
  const hasFormulaEngine = Boolean(
    activeProj &&
      ((activeProj.rule_engine?.enabled && activeProj.rule_engine?.judgment_enabled !== false) ||
        (!activeProj.rule_engine &&
          (activeProj.id === "camp_swat_defeat_2" ||
            activeProj.guided_meta?.setup_deck === "swat2" ||
            activeProj.guided_meta?.auto_decision_dice ||
            /特警[败战]北模拟器\s*2/.test(activeProj.name || ""))))
  );

  const allRolls = useMemo<DiceRollResult[]>(() => {
    const out: DiceRollResult[] = [];
    for (const m of activeChat?.messages || []) {
      for (const dr of m.dice_rolls || []) {
        out.push(dr);
      }
    }
    if (liveAutoDiceRoll && liveAutoDiceChatId === activeChat?.id) {
      const last = out[out.length - 1];
      const isDup =
        last &&
        last.total === liveAutoDiceRoll.total &&
        last.skill === liveAutoDiceRoll.skill &&
        last.tier_label === liveAutoDiceRoll.tier_label &&
        last.success_prob === liveAutoDiceRoll.success_prob;
      if (!isDup) {
        out.push(liveAutoDiceRoll);
      }
    }
    return out;
  }, [activeChat?.id, activeChat?.messages, liveAutoDiceRoll, liveAutoDiceChatId]);

  const currentTurnRoll = useMemo<DiceRollResult | null>(() => {
    if (isStreaming && (!streamingChatId || streamingChatId === activeChat?.id)) {
      return liveAutoDiceRoll && liveAutoDiceChatId === activeChat?.id ? liveAutoDiceRoll : null;
    }
    if (liveAutoDiceRoll && liveAutoDiceChatId === activeChat?.id) {
      return liveAutoDiceRoll;
    }
    const msgs = activeChat?.messages || [];
    if (msgs.length === 0) return null;
    const last = msgs[msgs.length - 1];
    if (last.role === "assistant") {
      if (last.dice_rolls && last.dice_rolls.length > 0) {
        return last.dice_rolls[last.dice_rolls.length - 1];
      }
      const prev = msgs.length >= 2 ? msgs[msgs.length - 2] : null;
      if (prev && prev.role === "user" && prev.dice_rolls && prev.dice_rolls.length > 0) {
        return prev.dice_rolls[prev.dice_rolls.length - 1];
      }
      return null;
    }
    return last.dice_rolls && last.dice_rolls.length > 0 ? last.dice_rolls[last.dice_rolls.length - 1] : null;
  }, [activeChat?.id, activeChat?.messages, isStreaming, streamingChatId, liveAutoDiceRoll, liveAutoDiceChatId]);

  const historyRolls = useMemo<DiceRollResult[]>(() => {
    if (!currentTurnRoll) return allRolls.slice().reverse().slice(0, 6);
    const idx = allRolls.lastIndexOf(currentTurnRoll);
    const rest = idx >= 0 ? [...allRolls.slice(0, idx), ...allRolls.slice(idx + 1)] : allRolls;
    return rest.reverse().slice(0, 6);
  }, [allRolls, currentTurnRoll]);

  if (!state && !currentTurnRoll && allRolls.length === 0 && !hasFormulaEngine) return null;

  const outcomeColors = (success?: boolean | null) => {
    if (success === true) return { bg: "var(--success-soft)", fg: "var(--success)" };
    if (success === false) return { bg: "var(--danger-soft)", fg: "var(--danger)" };
    return { bg: "var(--accent-soft)", fg: "var(--accent)" };
  };

  const handleSaveJson = async () => {
    if (!activeChat) return;
    try {
      const parsed = JSON.parse(jsonText);
      await apiFetch(`/api/chats/${activeChat.id}/state`, {
        method: "PUT",
        body: JSON.stringify({ state: parsed }),
      });
      await selectChat(activeChat.id);
      setEditing(false);
      notify(isEn ? "State updated" : "状态已更新");
    } catch {
      notify(isEn ? "Invalid JSON" : "JSON 格式无效");
    }
  };

  return (
    <div className="space-y-3 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
          {isEn ? "Live Character & World State" : "实时角色与世界状态"}
        </span>
        <button
          type="button"
          onClick={() => {
            if (!editing) setJsonText(JSON.stringify(state || {}, null, 2));
            setEditing((v) => !v);
          }}
          className="rounded px-2 py-0.5 text-[11px] border"
          style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
        >
          {editing ? (isEn ? "Cancel" : "取消") : isEn ? "Edit" : "微调"}
        </button>
      </div>

      {editing ? (
        <div className="space-y-2">
          <textarea
            value={jsonText}
            onChange={(e) => setJsonText(e.target.value)}
            rows={14}
            className="w-full rounded-lg border p-2 font-mono text-[11px] outline-none"
            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
          />
          <button
            type="button"
            onClick={handleSaveJson}
            className="w-full rounded-lg py-1.5 font-medium"
            style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
          >
            {isEn ? "Save State" : "保存状态"}
          </button>
        </div>
      ) : (
        <>
          {!currentTurnRoll && hasFormulaEngine && (
            <div
              className="flex items-center gap-1.5 rounded-xl border px-2.5 py-2 text-[11px]"
              style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)", color: "var(--text-secondary)" }}
            >
              <Dices className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
              <span>
                {isEn
                  ? `Hidden check ready · Auto ${activeProj?.rule_engine?.dice_expression || "1d100"} on key actions`
                  : `暗骰判定已就绪 · 关键决策自动掷 ${activeProj?.rule_engine?.dice_expression || "1d100"}`}
              </span>
            </div>
          )}
          {!currentTurnRoll && historyRolls.length > 0 && (
            <details
              className="rounded-xl border p-2.5 text-[10px]"
              style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
            >
              <summary className="cursor-pointer select-none font-medium" style={{ color: "var(--text-muted)" }}>
                {isEn ? `No roll this turn · History (${historyRolls.length})` : `本回合无需判定 · 历史判定 (${historyRolls.length})`}
              </summary>
              <div className="mt-1.5 space-y-1">
                {historyRolls.map((r, i) => {
                  const roc = outcomeColors(r.success);
                  return (
                    <div key={i} className="flex items-center justify-between gap-2">
                      <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                        {r.total} · {r.skill || r.expression}
                      </span>
                      <span className="shrink-0 font-medium" style={{ color: roc.fg }}>
                        {r.tier_label}
                      </span>
                    </div>
                  );
                })}
              </div>
            </details>
          )}
          {currentTurnRoll && (() => {
            const latestRoll = currentTurnRoll;
            const prevRolls = historyRolls;
            const oc = outcomeColors(latestRoll.success);
            const hasProb = typeof latestRoll.success_prob === "number";
            return (
              <div
                className="rounded-xl border p-2.5 space-y-2"
                style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <Dices className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
                    <span className="font-semibold">{isEn ? "Latest Roll" : "最新判定"}</span>
                    {latestRoll.game_difficulty && (
                      <span
                        className="rounded px-1.5 py-0.5 text-[10px] border"
                        style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                      >
                        {latestRoll.game_difficulty}
                      </span>
                    )}
                  </div>
                  <span
                    className="shrink-0 rounded-md px-2 py-0.5 text-[11px] font-semibold"
                    style={{ background: oc.bg, color: oc.fg }}
                  >
                    {latestRoll.tier_label}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                    {latestRoll.skill || (isEn ? "Action Check" : "行动判定")}
                    {latestRoll.primary_attr ? ` · ${latestRoll.primary_attr} ${latestRoll.primary_rank || ""}` : ""}
                  </span>
                  <span className="font-mono font-bold shrink-0" style={{ color: "var(--text-primary)" }}>
                    {latestRoll.expression === "1d100"
                      ? `${latestRoll.total} / 100`
                      : `${latestRoll.expression} = ${latestRoll.total}`}
                  </span>
                </div>

                {hasProb && (
                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                      <span>{isEn ? "Success Odds" : "综合成功率"}</span>
                      <span className="font-mono font-medium" style={{ color: oc.fg }}>
                        {latestRoll.success_prob}%
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ background: "var(--bg-hover)" }}>
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${Math.max(0, Math.min(100, Number(latestRoll.success_prob)))}%`,
                          background: oc.fg,
                        }}
                      />
                    </div>
                  </div>
                )}

                {latestRoll.factors && latestRoll.factors.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {latestRoll.factors.map((f, idx) => (
                      <span
                        key={idx}
                        className="rounded border px-1.5 py-0.5 text-[10px]"
                        style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                      >
                        {f}
                      </span>
                    ))}
                  </div>
                )}

                {latestRoll.formula_trace && (
                  <details className="pt-1 border-t text-[10px]" style={{ borderColor: "var(--border-subtle)" }}>
                    <summary className="cursor-pointer select-none" style={{ color: "var(--text-muted)" }}>
                      {isEn ? "Formula Breakdown" : "公式计算明细"}
                    </summary>
                    <div className="mt-1 grid grid-cols-2 gap-1 font-mono" style={{ color: "var(--text-secondary)" }}>
                      <span>{isEn ? "Stat" : "能力分"}: {latestRoll.formula_trace.ability_score}</span>
                      <span>{isEn ? "Adv" : "优势度"}: {latestRoll.formula_trace.advantage}</span>
                      <span>{isEn ? "Scene" : "情境修正"}: {latestRoll.formula_trace.scene_mod}</span>
                      <span>{isEn ? "Diff" : "难度修正"}: {latestRoll.formula_trace.diff_mod}</span>
                      <span>{isEn ? "Crit%" : "大成功率"}: {latestRoll.formula_trace.crit_success_prob}%</span>
                      <span>{isEn ? "Fumble%" : "大失败率"}: {latestRoll.formula_trace.crit_fail_prob}%</span>
                    </div>
                  </details>
                )}

                {prevRolls.length > 0 && (
                  <details className="pt-1 border-t text-[10px]" style={{ borderColor: "var(--border-subtle)" }}>
                    <summary className="cursor-pointer select-none" style={{ color: "var(--text-muted)" }}>
                      {isEn ? `History (${prevRolls.length})` : `历史判定 (${prevRolls.length})`}
                    </summary>
                    <div className="mt-1.5 space-y-1">
                      {prevRolls.map((r, i) => {
                        const roc = outcomeColors(r.success);
                        return (
                          <div key={i} className="flex items-center justify-between gap-2">
                            <span className="truncate" style={{ color: "var(--text-secondary)" }}>
                              {r.total} · {r.skill || r.expression}
                            </span>
                            <span className="shrink-0 font-medium" style={{ color: roc.fg }}>
                              {r.tier_label}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </details>
                )}
              </div>
            );
          })()}

          {(state?.scene?.location || state?.scene?.time) && (
            <div className="rounded-lg border p-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
              <div className="font-medium" style={{ color: "var(--accent)" }}>
                {state.scene.location || (isEn ? "Unknown Location" : "未知地点")}
              </div>
              <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                {[state.scene.time, state.scene.condition].filter(Boolean).join(" · ")}
              </div>
            </div>
          )}

          {(state?.resources?.length ?? 0) > 0 && (
            <div className="space-y-2">
              {(state?.resources || []).map((r) => {
                const pct = r.max > 0 ? Math.max(0, Math.min(100, (r.current / r.max) * 100)) : 100;
                return (
                  <div key={r.key || r.label} className="space-y-1">
                    <div className="flex justify-between">
                      <span style={{ color: "var(--text-secondary)" }}>{r.label || r.key}</span>
                      <span className="font-mono font-medium">
                        {r.current} / {r.max}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ background: "var(--bg-hover)" }}>
                      <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: "var(--accent)" }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {(state?.clocks?.length ?? 0) > 0 && (
            <div className="space-y-1.5 pt-1">
              <div className="flex items-center gap-1 font-medium" style={{ color: "var(--warn)" }}>
                <Sparkles className="h-3.5 w-3.5" />
                {isEn ? "Clocks" : "进度时钟"}
              </div>
              {(state?.clocks || []).map((c) => (
                <div key={c.name} className="flex items-center justify-between rounded-lg border px-2.5 py-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <span>{c.name}</span>
                  <div className="flex items-center gap-1">
                    {Array.from({ length: c.max || 6 }).map((_, i) => (
                      <span
                        key={i}
                        className="h-2 w-2 rounded-full"
                        style={{ background: i < c.current ? "var(--danger)" : "var(--bg-hover)" }}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {Object.keys(state?.attributes || {}).length > 0 && (
            <div className="grid grid-cols-2 gap-1.5">
              {Object.entries(state?.attributes || {}).map(([k, v]) => (
                <div key={k} className="flex items-center justify-between rounded-lg border px-2 py-1" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <span style={{ color: "var(--text-secondary)" }}>{k}</span>
                  <span className="font-mono font-semibold">{String(v)}</span>
                </div>
              ))}
            </div>
          )}

          {Object.keys(state?.equipment || {}).length > 0 && (
            <div className="space-y-1">
              <div className="flex items-center gap-1 font-medium" style={{ color: "var(--text-secondary)" }}>
                <Shield className="h-3.5 w-3.5" />
                {isEn ? "Equipment" : "装备"}
              </div>
              {Object.entries(state?.equipment || {}).map(([slot, info]) => (
                <div key={slot} className="rounded-lg border px-2.5 py-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <span style={{ color: "var(--text-muted)" }}>{slot}: </span>
                  <span className="font-medium">{typeof info === "string" ? info : info?.name}</span>
                </div>
              ))}
            </div>
          )}

          {(state?.inventory?.length ?? 0) > 0 && (
            <div className="space-y-1">
              <div className="flex items-center gap-1 font-medium" style={{ color: "var(--text-secondary)" }}>
                <Package className="h-3.5 w-3.5" />
                {isEn ? "Inventory" : "物品"} ({state?.inventory?.length || 0})
              </div>
              {(state?.inventory || []).map((it, idx) => (
                <div key={`${it.name}-${idx}`} className="flex items-center justify-between rounded-lg border px-2.5 py-1" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <span>{it.name}</span>
                  <span className="font-mono" style={{ color: "var(--accent)" }}>
                    x{it.qty}
                  </span>
                </div>
              ))}
            </div>
          )}

          {(state?.npcs?.length ?? 0) > 0 && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1 font-medium" style={{ color: "var(--text-secondary)" }}>
                <Users className="h-3.5 w-3.5" />
                {isEn ? "Relationships" : "人物关系"}
              </div>
              {(state?.npcs || []).map((n) => (
                <div key={n.name} className="rounded-lg border p-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">{n.name}</span>
                    <span style={{ color: "var(--accent)" }}>{isEn ? "Affinity" : "好感"} {n.affinity}</span>
                  </div>
                  <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                    {[n.relation, n.mood, n.status].filter(Boolean).join(" · ")}
                  </div>
                </div>
              ))}
            </div>
          )}

          {(state?.quests?.length ?? 0) > 0 && (
            <div className="space-y-1">
              <div className="flex items-center gap-1 font-medium" style={{ color: "var(--text-secondary)" }}>
                <Swords className="h-3.5 w-3.5" />
                {isEn ? "Quests" : "任务线索"}
              </div>
              {(state?.quests || []).map((q, i) => (
                <div key={i} className="rounded-lg border px-2.5 py-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <div className="font-medium">{q.title}</div>
                  {q.progress && <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>{q.progress}</div>}
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
