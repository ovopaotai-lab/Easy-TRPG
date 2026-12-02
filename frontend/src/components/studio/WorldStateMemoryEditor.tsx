import React, { useState } from "react";
import { Bookmark, ChevronDown, ChevronRight, Package, Plus, Trash2, Zap } from "lucide-react";
import type { GameState, PromptVariableItem, QuickReplyItem } from "../../types/api";
import { ExpandableField } from "../common/ExpandableField";

function normQuickReplies(raw?: Array<QuickReplyItem | string>): QuickReplyItem[] {
  return (raw || []).map((q, idx) =>
    typeof q === "string"
      ? { id: `qr_${idx}`, label: q.slice(0, 16), content: q, auto_send: true }
      : { id: q.id || `qr_${idx}`, label: q.label || "", content: q.content || "", auto_send: q.auto_send !== false }
  );
}

function emptyStateObj(st?: GameState): GameState {
  return {
    resources: Array.isArray(st?.resources) ? st!.resources.map((r) => ({ ...r })) : [],
    attributes: st?.attributes ? { ...st.attributes } : {},
    equipment: st?.equipment ? { ...st.equipment } : {},
    inventory: Array.isArray(st?.inventory) ? st!.inventory.map((i) => ({ ...i })) : [],
    npcs: Array.isArray(st?.npcs) ? st!.npcs.map((n) => ({ ...n })) : [],
    quests: Array.isArray(st?.quests) ? st!.quests.map((q) => ({ ...q })) : [],
    clocks: Array.isArray(st?.clocks) ? st!.clocks.map((c) => ({ ...c })) : [],
    scene: st?.scene ? { ...st.scene } : { time: "", location: "", condition: "" },
  };
}

interface WorldStateMemoryEditorProps {
  initialState?: GameState;
  memoryPalace?: Array<{ title?: string; key?: string; content: string }>;
  quickReplies?: Array<QuickReplyItem | string>;
  promptVariables?: PromptVariableItem[];
  onChange: (patch: {
    initial_state?: GameState;
    memory_palace?: Array<{ title?: string; key?: string; content: string }>;
    quick_replies?: QuickReplyItem[];
    prompt_variables?: PromptVariableItem[];
  }) => void;
}

export function WorldStateMemoryEditor({
  initialState,
  memoryPalace,
  quickReplies,
  promptVariables,
  onChange,
}: WorldStateMemoryEditorProps) {
  const st = emptyStateObj(initialState);
  const palace = Array.isArray(memoryPalace) ? memoryPalace : [];
  const replies = normQuickReplies(quickReplies);
  const pvars = Array.isArray(promptVariables) ? promptVariables : [];

  const [stateTab, setStateTab] = useState<"scene" | "attrs" | "inv" | "npcs">("scene");
  const [varsOpen, setVarsOpen] = useState(false);

  const emitState = (next: GameState) => onChange({ initial_state: next });

  const addQuickReply = (preset?: { label: string; content: string; auto_send: boolean }) => {
    const next: QuickReplyItem = preset
      ? { id: `qr_${Date.now()}`, ...preset }
      : { id: `qr_${Date.now()}`, label: "新快捷按钮", content: "", auto_send: true };
    onChange({ quick_replies: [...replies, next] });
  };

  const addMemoryRow = () => {
    onChange({
      memory_palace: [...palace, { title: `核心铁律 #${palace.length + 1}`, content: "" }],
    });
  };

  return (
    <div className="space-y-3 text-xs">
      {/* A. Quick Replies */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-semibold">
            <Zap className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>A. 快捷行动按钮（聊天输入框上方一键触发）</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => addQuickReply({ label: "推进剧情", content: "顺着当前局势继续自然推进剧情，展开下一幕变化。", auto_send: true })}
              className="rounded border px-2 py-0.5 text-[11px]"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              + 推进剧情
            </button>
            <button
              type="button"
              onClick={() => addQuickReply({ label: "搜刮周围", content: "仔细观察并搜索周围环境，排查可拾取物资、掩体与异常线索。", auto_send: true })}
              className="rounded border px-2 py-0.5 text-[11px]"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              + 搜刮周围
            </button>
            <button
              type="button"
              onClick={() => addQuickReply()}
              className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
              style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
            >
              <Plus className="h-3 w-3" /> 自定义
            </button>
          </div>
        </div>

        {replies.length === 0 ? (
          <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            暂无快捷按钮。添加后将在聊天框上方展示为一键按钮，支持点击直接发送或填入输入框修改后发送。
          </div>
        ) : (
          <div className="space-y-2">
            {replies.map((qr, idx) => (
              <div key={qr.id || idx} className="rounded-xl border p-2.5 space-y-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={qr.label}
                    onChange={(e) => {
                      const arr = [...replies];
                      arr[idx] = { ...qr, label: e.target.value };
                      onChange({ quick_replies: arr });
                    }}
                    placeholder="按钮显示文字"
                    className="w-36 rounded border px-2 py-1 font-medium outline-none"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <label className="inline-flex items-center gap-1 text-[11px] cursor-pointer" style={{ color: "var(--text-secondary)" }}>
                    <input
                      type="checkbox"
                      checked={qr.auto_send !== false}
                      onChange={(e) => {
                        const arr = [...replies];
                        arr[idx] = { ...qr, auto_send: e.target.checked };
                        onChange({ quick_replies: arr });
                      }}
                    />
                    <span>点击直接发送（取消则先填入输入框）</span>
                  </label>
                  <button
                    type="button"
                    onClick={() => onChange({ quick_replies: replies.filter((_, i) => i !== idx) })}
                    className="ml-auto"
                    title="删除按钮"
                  >
                    <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                  </button>
                </div>
                <ExpandableField
                  compact
                  rows={1}
                  expandedRows={5}
                  modalTitle={`快捷按钮 · ${qr.label || `#${idx + 1}`}`}
                  value={qr.content}
                  onChange={(val) => {
                    const arr = [...replies];
                    arr[idx] = { ...qr, content: val };
                    onChange({ quick_replies: arr });
                  }}
                  placeholder="点击该按钮时触发的文本内容..."
                />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* B. Permanent Memory Palace */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-semibold">
            <Bookmark className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>B. 常驻记忆宫殿（固定在前缀、永不被压缩遗忘）</span>
          </div>
          <button
            type="button"
            onClick={addMemoryRow}
            className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
            style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
          >
            <Plus className="h-3 w-3" /> 添加常驻记忆
          </button>
        </div>

        {palace.length === 0 ? (
          <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            适合存放核心角色关系铁律、重要伏笔与不可遗忘的绝对设定（享受 KV 缓存零重算开销）。
          </div>
        ) : (
          <div className="space-y-2">
            {palace.map((mp, idx) => (
              <div key={idx} className="rounded-xl border p-2.5 space-y-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                <div className="flex items-center gap-2">
                  <input
                    value={mp.title || mp.key || ""}
                    onChange={(e) => {
                      const arr = [...palace];
                      arr[idx] = { ...mp, title: e.target.value };
                      onChange({ memory_palace: arr });
                    }}
                    placeholder="记忆标题"
                    className="flex-1 rounded border px-2 py-1 font-medium outline-none"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <button
                    type="button"
                    onClick={() => onChange({ memory_palace: palace.filter((_, i) => i !== idx) })}
                    title="删除记忆条目"
                  >
                    <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                  </button>
                </div>
                <ExpandableField
                  compact
                  rows={2}
                  expandedRows={8}
                  modalTitle={`常驻记忆 · ${mp.title || mp.key || `#${idx + 1}`}`}
                  value={mp.content || ""}
                  onChange={(val) => {
                    const arr = [...palace];
                    arr[idx] = { ...mp, content: val };
                    onChange({ memory_palace: arr });
                  }}
                  placeholder="长期生效的关键事实或设定..."
                />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* C. Initial World State */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 font-semibold">
            <Package className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span>C. 开局初始状态（新建对话自动载入，并同步右侧状态面板）</span>
          </div>
          <div className="flex flex-wrap gap-1">
            {(
              [
                ["scene", `场景与资源 (${st.resources.length})`],
                ["attrs", `属性与装备 (${Object.keys(st.attributes).length + Object.keys(st.equipment).length})`],
                ["inv", `背包 (${st.inventory.length})`],
                ["npcs", `NPC/时钟/任务 (${st.npcs.length + st.clocks.length + st.quests.length})`],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setStateTab(k)}
                className="rounded-lg border px-2 py-0.5 text-[11px]"
                style={{
                  borderColor: stateTab === k ? "var(--accent)" : "var(--border-subtle)",
                  background: stateTab === k ? "var(--accent-soft)" : "var(--bg-input)",
                  color: stateTab === k ? "var(--accent)" : "var(--text-secondary)",
                }}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        {stateTab === "scene" && (
          <div className="space-y-2.5">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                value={st.scene?.time || ""}
                onChange={(e) => emitState({ ...st, scene: { ...st.scene, time: e.target.value } })}
                placeholder="初始时间（如：入夜 23:00）"
                className="rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <input
                value={st.scene?.location || ""}
                onChange={(e) => emitState({ ...st, scene: { ...st.scene, location: e.target.value } })}
                placeholder="初始地点"
                className="rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <input
                value={st.scene?.condition || ""}
                onChange={(e) => emitState({ ...st, scene: { ...st.scene, condition: e.target.value } })}
                placeholder="初始环境/处境"
                className="rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </div>

            <div className="flex items-center justify-between pt-1">
              <span style={{ color: "var(--text-secondary)" }}>初始资源条（如果同时启用数值公式，将自动按公式重算上限）</span>
              <button
                type="button"
                onClick={() =>
                  emitState({
                    ...st,
                    resources: [...st.resources, { key: `res_${st.resources.length + 1}`, label: "体力", current: 100, max: 100 }],
                  })
                }
                className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
              >
                <Plus className="h-3 w-3" /> 添加资源条
              </button>
            </div>
            {st.resources.map((r, i) => (
              <div key={i} className="grid grid-cols-5 gap-1.5 items-center rounded-lg border p-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                <input
                  value={r.key}
                  onChange={(e) => {
                    const arr = [...st.resources];
                    arr[i] = { ...r, key: e.target.value };
                    emitState({ ...st, resources: arr });
                  }}
                  placeholder="key (hp)"
                  className="rounded border px-2 py-1 font-mono"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  value={r.label}
                  onChange={(e) => {
                    const arr = [...st.resources];
                    arr[i] = { ...r, label: e.target.value };
                    emitState({ ...st, resources: arr });
                  }}
                  placeholder="名称"
                  className="rounded border px-2 py-1"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  type="number"
                  value={r.current}
                  onChange={(e) => {
                    const arr = [...st.resources];
                    arr[i] = { ...r, current: Number(e.target.value) };
                    emitState({ ...st, resources: arr });
                  }}
                  placeholder="当前"
                  className="rounded border px-2 py-1 font-mono"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  type="number"
                  value={r.max}
                  onChange={(e) => {
                    const arr = [...st.resources];
                    arr[i] = { ...r, max: Number(e.target.value) };
                    emitState({ ...st, resources: arr });
                  }}
                  placeholder="上限"
                  className="rounded border px-2 py-1 font-mono"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <button
                  type="button"
                  onClick={() => emitState({ ...st, resources: st.resources.filter((_, idx) => idx !== i) })}
                  className="justify-self-end"
                >
                  <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                </button>
              </div>
            ))}
          </div>
        )}

        {stateTab === "attrs" && (
          <div className="space-y-3">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--text-secondary)" }}>基础属性</span>
                <button
                  type="button"
                  onClick={() => emitState({ ...st, attributes: { ...st.attributes, [`属性${Object.keys(st.attributes).length + 1}`]: 10 } })}
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                  style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                >
                  <Plus className="h-3 w-3" /> 添加属性
                </button>
              </div>
              {Object.entries(st.attributes).map(([ak, av], idx) => (
                <div key={idx} className="grid grid-cols-5 gap-1.5 items-center rounded-lg border p-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <input
                    value={ak}
                    onChange={(e) => {
                      const entries = Object.entries(st.attributes);
                      entries[idx] = [e.target.value, av];
                      emitState({ ...st, attributes: Object.fromEntries(entries) });
                    }}
                    placeholder="属性名"
                    className="col-span-2 rounded border px-2 py-1"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    value={String(av ?? "")}
                    onChange={(e) => {
                      const raw = e.target.value;
                      const parsed = raw !== "" && !Number.isNaN(Number(raw)) ? Number(raw) : raw;
                      const entries = Object.entries(st.attributes);
                      entries[idx] = [ak, parsed];
                      emitState({ ...st, attributes: Object.fromEntries(entries) });
                    }}
                    placeholder="值 (如 12 或 A)"
                    className="col-span-2 rounded border px-2 py-1 font-mono"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const entries = Object.entries(st.attributes).filter((_, i) => i !== idx);
                      emitState({ ...st, attributes: Object.fromEntries(entries) });
                    }}
                    className="justify-self-end"
                  >
                    <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                  </button>
                </div>
              ))}
            </div>

            <div className="space-y-1.5 pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--text-secondary)" }}>初始装备槽位</span>
                <button
                  type="button"
                  onClick={() =>
                    emitState({
                      ...st,
                      equipment: { ...st.equipment, [`槽位${Object.keys(st.equipment).length + 1}`]: { name: "新装备", desc: "" } },
                    })
                  }
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                  style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                >
                  <Plus className="h-3 w-3" /> 添加装备
                </button>
              </div>
              {Object.entries(st.equipment).map(([slot, info], idx) => {
                const eqName = typeof info === "string" ? info : info?.name || "";
                const eqDesc = typeof info === "string" ? "" : info?.desc || "";
                return (
                  <div key={idx} className="grid grid-cols-6 gap-1.5 items-center rounded-lg border p-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                    <input
                      value={slot}
                      onChange={(e) => {
                        const entries = Object.entries(st.equipment);
                        entries[idx] = [e.target.value, { name: eqName, desc: eqDesc }];
                        emitState({ ...st, equipment: Object.fromEntries(entries) });
                      }}
                      placeholder="槽位(如 主武器)"
                      className="col-span-2 rounded border px-2 py-1"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                    <input
                      value={eqName}
                      onChange={(e) => {
                        const entries = Object.entries(st.equipment);
                        entries[idx] = [slot, { name: e.target.value, desc: eqDesc }];
                        emitState({ ...st, equipment: Object.fromEntries(entries) });
                      }}
                      placeholder="装备名称"
                      className="col-span-2 rounded border px-2 py-1"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                    <input
                      value={eqDesc}
                      onChange={(e) => {
                        const entries = Object.entries(st.equipment);
                        entries[idx] = [slot, { name: eqName, desc: e.target.value }];
                        emitState({ ...st, equipment: Object.fromEntries(entries) });
                      }}
                      placeholder="简述"
                      className="col-span-1 rounded border px-2 py-1"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                    <button
                      type="button"
                      onClick={() => {
                        const entries = Object.entries(st.equipment).filter((_, i) => i !== idx);
                        emitState({ ...st, equipment: Object.fromEntries(entries) });
                      }}
                      className="justify-self-end"
                    >
                      <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {stateTab === "inv" && (
          <div className="space-y-2">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => emitState({ ...st, inventory: [...st.inventory, { name: "应急物资", qty: 1, desc: "" }] })}
                className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
              >
                <Plus className="h-3 w-3" /> 添加背包物品
              </button>
            </div>
            {st.inventory.map((it, idx) => (
              <div key={idx} className="grid grid-cols-7 gap-1.5 items-center rounded-lg border p-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                <input
                  value={it.name}
                  onChange={(e) => {
                    const arr = [...st.inventory];
                    arr[idx] = { ...it, name: e.target.value };
                    emitState({ ...st, inventory: arr });
                  }}
                  placeholder="物品名"
                  className="col-span-2 rounded border px-2 py-1"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  type="number"
                  value={it.qty}
                  onChange={(e) => {
                    const arr = [...st.inventory];
                    arr[idx] = { ...it, qty: Number(e.target.value) };
                    emitState({ ...st, inventory: arr });
                  }}
                  placeholder="数量"
                  className="col-span-1 rounded border px-2 py-1 font-mono"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  value={it.desc || ""}
                  onChange={(e) => {
                    const arr = [...st.inventory];
                    arr[idx] = { ...it, desc: e.target.value };
                    emitState({ ...st, inventory: arr });
                  }}
                  placeholder="作用说明"
                  className="col-span-3 rounded border px-2 py-1"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <button
                  type="button"
                  onClick={() => emitState({ ...st, inventory: st.inventory.filter((_, i) => i !== idx) })}
                  className="justify-self-end"
                >
                  <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                </button>
              </div>
            ))}
          </div>
        )}

        {stateTab === "npcs" && (
          <div className="space-y-3">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--text-secondary)" }}>初始在场 NPC</span>
                <button
                  type="button"
                  onClick={() =>
                    emitState({ ...st, npcs: [...st.npcs, { name: "新角色", affinity: 50, relation: "中立", status: "", mood: "" }] })
                  }
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                  style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                >
                  <Plus className="h-3 w-3" /> 添加 NPC
                </button>
              </div>
              {st.npcs.map((n, idx) => (
                <div key={idx} className="grid grid-cols-6 gap-1.5 items-center rounded-lg border p-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <input
                    value={n.name}
                    onChange={(e) => {
                      const arr = [...st.npcs];
                      arr[idx] = { ...n, name: e.target.value };
                      emitState({ ...st, npcs: arr });
                    }}
                    placeholder="姓名"
                    className="rounded border px-2 py-1"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    value={n.relation}
                    onChange={(e) => {
                      const arr = [...st.npcs];
                      arr[idx] = { ...n, relation: e.target.value };
                      emitState({ ...st, npcs: arr });
                    }}
                    placeholder="关系"
                    className="rounded border px-2 py-1"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    type="number"
                    value={n.affinity}
                    onChange={(e) => {
                      const arr = [...st.npcs];
                      arr[idx] = { ...n, affinity: Number(e.target.value) };
                      emitState({ ...st, npcs: arr });
                    }}
                    placeholder="好感"
                    className="rounded border px-2 py-1 font-mono"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    value={n.status}
                    onChange={(e) => {
                      const arr = [...st.npcs];
                      arr[idx] = { ...n, status: e.target.value };
                      emitState({ ...st, npcs: arr });
                    }}
                    placeholder="当前状态"
                    className="col-span-2 rounded border px-2 py-1"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <button
                    type="button"
                    onClick={() => emitState({ ...st, npcs: st.npcs.filter((_, i) => i !== idx) })}
                    className="justify-self-end"
                  >
                    <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                  </button>
                </div>
              ))}
            </div>

            <div className="space-y-1.5 pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--text-secondary)" }}>初始进度时钟（倒计时/威胁进度）</span>
                <button
                  type="button"
                  onClick={() => emitState({ ...st, clocks: [...st.clocks, { name: "警戒等级", current: 0, max: 6 }] })}
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                  style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                >
                  <Plus className="h-3 w-3" /> 添加时钟
                </button>
              </div>
              {st.clocks.map((c, idx) => (
                <div key={idx} className="grid grid-cols-5 gap-1.5 items-center rounded-lg border p-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <input
                    value={c.name}
                    onChange={(e) => {
                      const arr = [...st.clocks];
                      arr[idx] = { ...c, name: e.target.value };
                      emitState({ ...st, clocks: arr });
                    }}
                    placeholder="时钟名称"
                    className="col-span-2 rounded border px-2 py-1"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    type="number"
                    value={c.current}
                    onChange={(e) => {
                      const arr = [...st.clocks];
                      arr[idx] = { ...c, current: Number(e.target.value) };
                      emitState({ ...st, clocks: arr });
                    }}
                    placeholder="当前格数"
                    className="rounded border px-2 py-1 font-mono"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    type="number"
                    value={c.max}
                    onChange={(e) => {
                      const arr = [...st.clocks];
                      arr[idx] = { ...c, max: Number(e.target.value) };
                      emitState({ ...st, clocks: arr });
                    }}
                    placeholder="总格数"
                    className="rounded border px-2 py-1 font-mono"
                    style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                  />
                  <button
                    type="button"
                    onClick={() => emitState({ ...st, clocks: st.clocks.filter((_, i) => i !== idx) })}
                    className="justify-self-end"
                  >
                    <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* D. Prompt Variables (collapsible) */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex items-center justify-between">
          <button type="button" onClick={() => setVarsOpen((v) => !v)} className="flex items-center gap-1.5 font-semibold">
            {varsOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            D. 提示词宏变量 ({`{{变量名}}`} · {pvars.length} 个)
          </button>
          <button
            type="button"
            onClick={() => {
              setVarsOpen(true);
              onChange({ prompt_variables: [...pvars, { key: `var_${pvars.length + 1}`, label: "变量", default: "" }] });
            }}
            className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
            style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
          >
            <Plus className="h-3 w-3" /> 添加变量
          </button>
        </div>
        {varsOpen && (
          <div className="space-y-1.5">
            {pvars.map((pv, idx) => (
              <div key={idx} className="grid grid-cols-5 gap-1.5 items-center rounded-lg border p-1.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                <input
                  value={pv.key}
                  onChange={(e) => {
                    const arr = [...pvars];
                    arr[idx] = { ...pv, key: e.target.value };
                    onChange({ prompt_variables: arr });
                  }}
                  placeholder="变量 key"
                  className="rounded border px-2 py-1 font-mono"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  value={pv.label || ""}
                  onChange={(e) => {
                    const arr = [...pvars];
                    arr[idx] = { ...pv, label: e.target.value };
                    onChange({ prompt_variables: arr });
                  }}
                  placeholder="说明"
                  className="rounded border px-2 py-1"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <input
                  value={pv.default || ""}
                  onChange={(e) => {
                    const arr = [...pvars];
                    arr[idx] = { ...pv, default: e.target.value };
                    onChange({ prompt_variables: arr });
                  }}
                  placeholder="默认值"
                  className="col-span-2 rounded border px-2 py-1"
                  style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                />
                <button
                  type="button"
                  onClick={() => onChange({ prompt_variables: pvars.filter((_, i) => i !== idx) })}
                  className="justify-self-end"
                >
                  <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
