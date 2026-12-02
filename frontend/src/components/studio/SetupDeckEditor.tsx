import React, { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Code2, Eye, LayoutTemplate, Plus, RotateCcw, Trash2 } from "lucide-react";
import { apiFetch } from "../../api/client";
import type {
  SetupDeckConfig,
  SetupDeckFieldDef,
  SetupDeckOptionCard,
  SetupDeckSection,
  SetupDeckTemplateItem,
} from "../../types/api";
import { InteractiveSetupDeck } from "../chat/InteractiveSetupDeck";
import { ExpandableField } from "../common/ExpandableField";

function makeEmptyDeck(): SetupDeckConfig {
  return {
    version: 1,
    enabled: false,
    template_id: "custom",
    header: {
      title: "自定义交互式开局页",
      subtitle: "选定角色与开场配置后自动生成首轮指令",
      cover_url: "",
      badge: "",
      tags: [],
      accent_danger_when: {},
    },
    sections: [],
    notes_enabled: true,
    notes_label: "设定补充 (可选)",
    notes_placeholder: "补充开局背景、特定场景或特殊机制...",
    notes_prompt_prefix: "**【⚠️ 补充核心设定】**\n",
    prompt_template: "",
    start_button_label: "开始游戏",
  };
}

function whenToText(when?: Record<string, string | string[]>): string {
  if (!when) return "";
  return Object.entries(when)
    .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join("|") : v}`)
    .join("; ");
}

function textToWhen(txt: string): Record<string, string | string[]> {
  const out: Record<string, string | string[]> = {};
  for (const part of txt.split(/[;；\n]+/)) {
    const p = part.trim();
    if (!p || !p.includes("=")) continue;
    const [rawK, rawV] = p.split("=", 2);
    const k = rawK.trim();
    const v = rawV.trim();
    if (!k || !v) continue;
    if (v.includes("|")) {
      const arr = v.split("|").map((x) => x.trim()).filter(Boolean);
      if (arr.length) out[k] = arr;
    } else {
      out[k] = v;
    }
  }
  return out;
}

function attrsToText(attrs?: Array<{ label: string; value: string }>): string {
  if (!attrs || attrs.length === 0) return "";
  return attrs.map((a) => `${a.label}:${a.value}`).join(", ");
}

function textToAttrs(txt: string): Array<{ label: string; value: string }> {
  const out: Array<{ label: string; value: string }> = [];
  for (const item of txt.split(/[,，]+/)) {
    const s = item.trim();
    if (!s) continue;
    const sep = s.includes(":") ? ":" : s.includes("：") ? "：" : "";
    if (!sep) continue;
    const [l, v] = s.split(sep, 2);
    if (l.trim()) out.push({ label: l.trim(), value: (v || "").trim() });
  }
  return out;
}

interface SetupDeckEditorProps {
  setupDeck?: SetupDeckConfig;
  onChange: (next: SetupDeckConfig) => void;
  notify: (msg: string) => void;
}

export function SetupDeckEditor({ setupDeck, onChange, notify }: SetupDeckEditorProps) {
  const cfg: SetupDeckConfig = setupDeck && typeof setupDeck === "object"
    ? { ...makeEmptyDeck(), ...setupDeck, header: { ...makeEmptyDeck().header, ...(setupDeck.header || {}) } }
    : makeEmptyDeck();

  const [templates, setTemplates] = useState<SetupDeckTemplateItem[]>([]);
  const [selectedTpl, setSelectedTpl] = useState(cfg.template_id || "swat2_setup");
  const [viewMode, setViewMode] = useState<"visual" | "preview" | "json">("visual");
  const [jsonText, setJsonText] = useState("");
  const [openSecIds, setOpenSecIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    apiFetch<{ status: string; templates: SetupDeckTemplateItem[] }>("/api/trpg/setup_deck_templates")
      .then((res) => {
        if (Array.isArray(res.templates)) setTemplates(res.templates);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (viewMode === "json") {
      setJsonText(JSON.stringify(cfg, null, 2));
    }
  }, [viewMode]);

  const patch = (partial: Partial<SetupDeckConfig>) => onChange({ ...cfg, ...partial });
  const patchHeader = (partial: Partial<SetupDeckConfig["header"]>) =>
    patch({ header: { ...cfg.header, ...partial } });

  const applyTemplate = (tplId: string) => {
    const found = templates.find((t) => t.id === tplId);
    if (!found) return;
    const cloned = JSON.parse(JSON.stringify(found.setup_deck)) as SetupDeckConfig;
    onChange(cloned);
    if (viewMode === "json") setJsonText(JSON.stringify(cloned, null, 2));
    notify(`已载入开局页模板「${found.name}」（记得点击保存生效）`);
  };

  const applyJson = () => {
    try {
      const parsed = JSON.parse(jsonText);
      onChange({ ...makeEmptyDeck(), ...parsed });
      notify("已应用开局页 JSON 配置");
    } catch {
      notify("JSON 格式无效，请检查语法");
    }
  };

  const addSection = () => {
    const idx = (cfg.sections?.length || 0) + 1;
    const secId = `section_${idx}`;
    const next: SetupDeckSection = {
      id: secId,
      title: `新配置模块 ${idx}`,
      subtitle: "",
      layout: "cards_2",
      default_option_id: "opt_1",
      when: {},
      options: [
        { id: "opt_1", title: "默认选项", subtitle: "", badge: "", description: "", prompt_text: "默认选项", attrs: [], custom_fields: [] },
      ],
    };
    patch({ sections: [...(cfg.sections || []), next] });
    setOpenSecIds((p) => ({ ...p, [secId]: true }));
  };

  const moveSection = (idx: number, dir: -1 | 1) => {
    const arr = [...(cfg.sections || [])];
    const target = idx + dir;
    if (target < 0 || target >= arr.length) return;
    [arr[idx], arr[target]] = [arr[target], arr[idx]];
    patch({ sections: arr });
  };

  const updateSection = (idx: number, partial: Partial<SetupDeckSection>) => {
    const arr = [...(cfg.sections || [])];
    arr[idx] = { ...arr[idx], ...partial };
    patch({ sections: arr });
  };

  const addOption = (secIdx: number) => {
    const sec = cfg.sections[secIdx];
    const oid = `opt_${(sec.options?.length || 0) + 1}`;
    const nextOpt: SetupDeckOptionCard = {
      id: oid,
      title: `新选项 ${(sec.options?.length || 0) + 1}`,
      subtitle: "",
      badge: "",
      description: "",
      avatar: "",
      attrs: [],
      when: {},
      prompt_text: "",
      custom_fields: [],
    };
    updateSection(secIdx, { options: [...(sec.options || []), nextOpt] });
  };

  const updateOption = (secIdx: number, optIdx: number, partial: Partial<SetupDeckOptionCard>) => {
    const sec = cfg.sections[secIdx];
    const opts = [...(sec.options || [])];
    opts[optIdx] = { ...opts[optIdx], ...partial };
    updateSection(secIdx, { options: opts });
  };

  const addCustomField = (secIdx: number, optIdx: number) => {
    const opt = cfg.sections[secIdx].options[optIdx];
    const nextField: SetupDeckFieldDef = {
      key: `field_${(opt.custom_fields?.length || 0) + 1}`,
      label: "自定义字段",
      kind: "text",
      default_value: "",
      placeholder: "",
      options: [],
    };
    updateOption(secIdx, optIdx, { custom_fields: [...(opt.custom_fields || []), nextField] });
  };

  return (
    <div className="space-y-3 text-xs">
      {/* Header & Template Switcher */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <LayoutTemplate className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span className="font-semibold text-sm">交互式开局页配置器（完全可自定义）</span>
          </div>
          <div className="inline-flex rounded-lg border p-0.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
            {(
              [
                ["visual", "可视化编辑", null],
                ["preview", "实时预览", Eye],
                ["json", "JSON 源码", Code2],
              ] as const
            ).map(([k, lbl, Icon]) => (
              <button
                key={k}
                type="button"
                onClick={() => setViewMode(k)}
                className="inline-flex items-center gap-1 rounded px-2.5 py-1 text-[11px]"
                style={{
                  background: viewMode === k ? "var(--accent-soft)" : "transparent",
                  color: viewMode === k ? "var(--accent)" : "var(--text-secondary)",
                }}
              >
                {Icon && <Icon className="h-3 w-3" />}
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <label className="inline-flex items-center gap-2 font-medium cursor-pointer">
          <input
            type="checkbox"
            checked={Boolean(cfg.enabled)}
            onChange={(e) => patch({ enabled: e.target.checked })}
          />
          <span>新对话启用交互式开局页（开启后替代默认空白/开场卡片页）</span>
        </label>

        {templates.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
            <span style={{ color: "var(--text-muted)" }}>标准开局模板：</span>
            <select
              value={selectedTpl}
              onChange={(e) => setSelectedTpl(e.target.value)}
              className="rounded-lg border px-2.5 py-1 outline-none"
              style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => applyTemplate(selectedTpl)}
              className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium"
              style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
            >
              <RotateCcw className="h-3 w-3" />
              载入模板覆盖
            </button>
            <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              {templates.find((t) => t.id === selectedTpl)?.description || ""}
            </span>
          </div>
        )}
      </div>

      {viewMode === "preview" ? (
        <div className="rounded-2xl border p-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
          <InteractiveSetupDeck
            config={{ ...cfg, enabled: true }}
            onStart={() => {}}
            previewOnly
          />
        </div>
      ) : viewMode === "json" ? (
        <div className="rounded-2xl border p-3.5 space-y-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
          <div className="flex items-center justify-between">
            <span className="font-semibold">完整 setup_deck JSON 源码</span>
            <button
              type="button"
              onClick={applyJson}
              className="rounded-lg px-3 py-1 font-medium"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              应用 JSON 到草稿
            </button>
          </div>
          <ExpandableField
            compact
            mono
            rows={18}
            expandedRows={26}
            modalTitle="完整 setup_deck JSON 源码"
            value={jsonText}
            onChange={setJsonText}
          />
        </div>
      ) : (
        <>
          {/* Section A: Header & Notes */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="font-semibold">A. 开局页头部横幅与补充设定区</div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>页面标题</span>
                <input
                  value={cfg.header.title}
                  onChange={(e) => patchHeader({ title: e.target.value })}
                  className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>右上/标题角标 (如 R-18G)</span>
                <input
                  value={cfg.header.badge}
                  onChange={(e) => patchHeader({ badge: e.target.value })}
                  className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>开始按钮文案</span>
                <input
                  value={cfg.start_button_label}
                  onChange={(e) => patch({ start_button_label: e.target.value })}
                  className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
            </div>
            <ExpandableField
              label="副标题 / 推荐说明"
              value={cfg.header.subtitle}
              onChange={(val) => patchHeader({ subtitle: val })}
              rows={1}
              expandedRows={4}
            />
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>封面图 URL / 路径</span>
                <input
                  value={cfg.header.cover_url}
                  onChange={(e) => patchHeader({ cover_url: e.target.value })}
                  className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>标签（逗号分隔）</span>
                <input
                  value={(cfg.header.tags || []).join(", ")}
                  onChange={(e) =>
                    patchHeader({
                      tags: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
                    })
                  }
                  className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>红温/警戒配色条件 (可选)</span>
                <input
                  value={whenToText(cfg.header.accent_danger_when)}
                  onChange={(e) => patchHeader({ accent_danger_when: textToWhen(e.target.value) })}
                  placeholder="例：faction=villain"
                  className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-2 border-t" style={{ borderColor: "var(--border-subtle)" }}>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={cfg.notes_enabled !== false}
                  onChange={(e) => patch({ notes_enabled: e.target.checked })}
                />
                <span>显示底部补充输入框</span>
              </label>
              <input
                value={cfg.notes_label}
                onChange={(e) => patch({ notes_label: e.target.value })}
                placeholder="输入框标题"
                className="w-44 rounded border px-2 py-1 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <input
                value={cfg.notes_prompt_prefix}
                onChange={(e) => patch({ notes_prompt_prefix: e.target.value })}
                placeholder="拼入提示词前缀"
                className="flex-1 min-w-[180px] rounded border px-2 py-1 font-mono outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </div>
          </div>

          {/* Section B: Modules & Option Cards */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex items-center justify-between">
              <span className="font-semibold">B. 交互选择模块与选项卡片 ({cfg.sections?.length || 0} 个模块)</span>
              <button
                type="button"
                onClick={addSection}
                className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1"
                style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
              >
                <Plus className="h-3 w-3" />
                新增模块
              </button>
            </div>

            <div className="space-y-2">
              {(cfg.sections || []).map((sec, sIdx) => {
                const isOpen = Boolean(openSecIds[sec.id]);
                return (
                  <div key={`${sec.id}-${sIdx}`} className="rounded-xl border" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                    <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                      <button
                        type="button"
                        onClick={() => setOpenSecIds((p) => ({ ...p, [sec.id]: !p[sec.id] }))}
                        className="flex items-center gap-1.5 font-semibold text-left"
                      >
                        {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                        <span>{sec.title || sec.id}</span>
                        <span className="font-mono text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {`{{${sec.id}}}`} · {sec.layout} · {sec.options?.length || 0} 项
                        </span>
                      </button>
                      <div className="flex items-center gap-1">
                        <button type="button" onClick={() => moveSection(sIdx, -1)} className="rounded p-1 hover:opacity-80" title="上移">
                          <ArrowUp className="h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
                        </button>
                        <button type="button" onClick={() => moveSection(sIdx, 1)} className="rounded p-1 hover:opacity-80" title="下移">
                          <ArrowDown className="h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
                        </button>
                        <button
                          type="button"
                          onClick={() => patch({ sections: cfg.sections.filter((_, i) => i !== sIdx) })}
                          className="rounded p-1 hover:opacity-80"
                          title="删除模块"
                        >
                          <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                        </button>
                      </div>
                    </div>

                    {isOpen && (
                      <div className="border-t p-3 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
                        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                          <input
                            value={sec.id}
                            onChange={(e) => updateSection(sIdx, { id: e.target.value })}
                            placeholder="模块 ID"
                            className="rounded border px-2 py-1 font-mono outline-none"
                            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                          />
                          <input
                            value={sec.title}
                            onChange={(e) => updateSection(sIdx, { title: e.target.value })}
                            placeholder="模块标题"
                            className="rounded border px-2 py-1 outline-none"
                            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                          />
                          <select
                            value={sec.layout}
                            onChange={(e) => updateSection(sIdx, { layout: e.target.value as any })}
                            className="rounded border px-2 py-1 outline-none"
                            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                          >
                            <option value="faction_toggle">阵营顶部切换 (faction_toggle)</option>
                            <option value="cards_2">2列卡片 (cards_2)</option>
                            <option value="cards_3">3列卡片 (cards_3)</option>
                            <option value="cards_4">4列卡片 (cards_4)</option>
                            <option value="pills">标签药丸 (pills)</option>
                            <option value="compact_grid">紧凑参数格 (compact_grid)</option>
                          </select>
                          <input
                            value={sec.default_option_id}
                            onChange={(e) => updateSection(sIdx, { default_option_id: e.target.value })}
                            placeholder="默认选项 ID"
                            className="rounded border px-2 py-1 font-mono outline-none"
                            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                          />
                          <input
                            value={whenToText(sec.when)}
                            onChange={(e) => updateSection(sIdx, { when: textToWhen(e.target.value) })}
                            placeholder="显示条件 (如 play_mode=guard_infiltrate)"
                            className="rounded border px-2 py-1 font-mono outline-none"
                            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                          />
                        </div>

                        <div className="flex items-center justify-between pt-1">
                          <span style={{ color: "var(--text-muted)" }}>选项卡片 ({sec.options?.length || 0})</span>
                          <button
                            type="button"
                            onClick={() => addOption(sIdx)}
                            className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                            style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                          >
                            <Plus className="h-3 w-3" />
                            新增选项卡片
                          </button>
                        </div>

                        <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
                          {(sec.options || []).map((opt, oIdx) => (
                            <div key={`${opt.id}-${oIdx}`} className="rounded-lg border p-2.5 space-y-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
                              <div className="grid grid-cols-2 sm:grid-cols-6 gap-1.5 items-center">
                                <input
                                  value={opt.id}
                                  onChange={(e) => updateOption(sIdx, oIdx, { id: e.target.value })}
                                  placeholder="选项 ID"
                                  className="rounded border px-2 py-1 font-mono outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                                <input
                                  value={opt.title}
                                  onChange={(e) => updateOption(sIdx, oIdx, { title: e.target.value })}
                                  placeholder="标题"
                                  className="rounded border px-2 py-1 font-semibold outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                                <input
                                  value={opt.subtitle || ""}
                                  onChange={(e) => updateOption(sIdx, oIdx, { subtitle: e.target.value })}
                                  placeholder="副标题"
                                  className="rounded border px-2 py-1 outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                                <input
                                  value={opt.avatar || ""}
                                  onChange={(e) => updateOption(sIdx, oIdx, { avatar: e.target.value })}
                                  placeholder="头像URL"
                                  className="rounded border px-2 py-1 font-mono outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                                <input
                                  value={whenToText(opt.when)}
                                  onChange={(e) => updateOption(sIdx, oIdx, { when: textToWhen(e.target.value) })}
                                  placeholder="条件(k=v)"
                                  className="rounded border px-2 py-1 font-mono outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                                <div className="flex items-center justify-end gap-2">
                                  <label className="inline-flex items-center gap-1 text-[10px]">
                                    <input
                                      type="checkbox"
                                      checked={Boolean(opt.danger_accent)}
                                      onChange={(e) => updateOption(sIdx, oIdx, { danger_accent: e.target.checked })}
                                    />
                                    红徽
                                  </label>
                                  <button
                                    type="button"
                                    onClick={() => updateSection(sIdx, { options: sec.options.filter((_, i) => i !== oIdx) })}
                                    title="删除选项"
                                  >
                                    <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                                  </button>
                                </div>
                              </div>

                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                                <input
                                  value={opt.description || ""}
                                  onChange={(e) => updateOption(sIdx, oIdx, { description: e.target.value })}
                                  placeholder="卡片简介说明"
                                  className="rounded border px-2 py-1 outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                                <input
                                  value={attrsToText(opt.attrs)}
                                  onChange={(e) => updateOption(sIdx, oIdx, { attrs: textToAttrs(e.target.value) })}
                                  placeholder="属性条 (如 力量:C, 敏捷:A, 智力:A, 意志:C)"
                                  className="rounded border px-2 py-1 font-mono outline-none"
                                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                />
                              </div>

                              <ExpandableField
                                label="选中拼入开局指令文本 (prompt_text)"
                                value={opt.prompt_text}
                                onChange={(val) => updateOption(sIdx, oIdx, { prompt_text: val })}
                                rows={2}
                                expandedRows={8}
                                mono
                                modalTitle={`${sec.title} · ${opt.title}`}
                              />

                              <div className="space-y-1">
                                <div className="flex items-center justify-between text-[10px]" style={{ color: "var(--text-muted)" }}>
                                  <span>自定义展开表单项 ({opt.custom_fields?.length || 0})</span>
                                  <button
                                    type="button"
                                    onClick={() => addCustomField(sIdx, oIdx)}
                                    className="underline"
                                    style={{ color: "var(--accent)" }}
                                  >
                                    + 添加表单字段
                                  </button>
                                </div>
                                {(opt.custom_fields || []).map((cf, fIdx) => (
                                  <div key={fIdx} className="grid grid-cols-5 gap-1 items-center text-[11px]">
                                    <input
                                      value={cf.key}
                                      onChange={(e) => {
                                        const arr = [...(opt.custom_fields || [])];
                                        arr[fIdx] = { ...cf, key: e.target.value };
                                        updateOption(sIdx, oIdx, { custom_fields: arr });
                                      }}
                                      placeholder="字段key"
                                      className="rounded border px-1.5 py-0.5 font-mono"
                                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                    />
                                    <input
                                      value={cf.label}
                                      onChange={(e) => {
                                        const arr = [...(opt.custom_fields || [])];
                                        arr[fIdx] = { ...cf, label: e.target.value };
                                        updateOption(sIdx, oIdx, { custom_fields: arr });
                                      }}
                                      placeholder="显示名"
                                      className="rounded border px-1.5 py-0.5"
                                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                    />
                                    <select
                                      value={cf.kind}
                                      onChange={(e) => {
                                        const arr = [...(opt.custom_fields || [])];
                                        arr[fIdx] = { ...cf, kind: e.target.value as any };
                                        updateOption(sIdx, oIdx, { custom_fields: arr });
                                      }}
                                      className="rounded border px-1 py-0.5"
                                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                    >
                                      <option value="text">单行</option>
                                      <option value="textarea">多行</option>
                                      <option value="select">下拉</option>
                                    </select>
                                    <input
                                      value={cf.default_value}
                                      onChange={(e) => {
                                        const arr = [...(opt.custom_fields || [])];
                                        arr[fIdx] = { ...cf, default_value: e.target.value };
                                        updateOption(sIdx, oIdx, { custom_fields: arr });
                                      }}
                                      placeholder="默认值"
                                      className="rounded border px-1.5 py-0.5"
                                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                                    />
                                    <button
                                      type="button"
                                      onClick={() => updateOption(sIdx, oIdx, { custom_fields: (opt.custom_fields || []).filter((_, i) => i !== fIdx) })}
                                      className="justify-self-end"
                                    >
                                      <Trash2 className="h-3 w-3" style={{ color: "var(--danger)" }} />
                                    </button>
                                  </div>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Section C: Final Prompt Assembly Template */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              可用占位符：{(cfg.sections || []).map((s) => `{{${s.id}}} / {{${s.id}_title}}`).join(" · ")} · {"{{notes_block}}"}
            </div>
            <ExpandableField
              label="C. 最终开局指令组装模板 (prompt_template，留空则按模块顺序自动拼接)"
              value={cfg.prompt_template}
              onChange={(val) => patch({ prompt_template: val })}
              rows={5}
              expandedRows={12}
              mono
            />
          </div>
        </>
      )}
    </div>
  );
}
