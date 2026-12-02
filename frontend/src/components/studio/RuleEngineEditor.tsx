import React, { useEffect, useState } from "react";
import { Calculator, ChevronDown, ChevronRight, Code2, Play, Plus, RotateCcw, Sliders, Trash2 } from "lucide-react";
import { apiFetch } from "../../api/client";
import { ExpandableField } from "../common/ExpandableField";
import type {
  RuleActionDomain,
  RuleDifficultyDef,
  RuleEngineConfig,
  RuleModifierDef,
  RuleStatDef,
  RuleTemplateItem,
} from "../../types/api";

function makeDefaultEngine(): RuleEngineConfig {
  return {
    version: 1,
    enabled: false,
    stats_enabled: true,
    judgment_enabled: true,
    template_id: "custom",
    dice_expression: "1d100",
    rank_scores: {
      "S+": 96, S: 90, "S-": 86, "A+": 84, A: 78, "A-": 73,
      "B+": 68, B: 62, "B-": 56, "C+": 50, C: 44, "C-": 38,
      "D+": 33, D: 28, "D-": 23, "E+": 20, E: 16, "E-": 12,
    },
    stats: [],
    difficulties: [
      { name: "普通", mod: 0, crit_s_delta: 0, crit_f_scale: 1, min_prob: 0.04, max_prob: 0.96 },
    ],
    default_difficulty: "普通",
    character_defaults: [],
    action_domains: [],
    triggers: {
      require_history: true,
      setup_markers: [],
      meta_hints: ["不要写", "别写", "换人称", "修改设定", "ooc"],
      skip_stages: [],
      passive_setup_hints: [],
      active_override_hints: [],
      settlement_stages: [],
      settlement_admin_hints: [],
      restricted_stages: [],
      restricted_active_hints: [],
      high_risk_keywords: [],
      high_risk_delta: 8,
      high_risk_cap: 70,
      low_risk_keywords: [],
      low_risk_delta: -5,
      low_risk_floor: 35,
      stage_choice_fallbacks: [],
    },
    modifiers: [],
    scene_mod_min: -35,
    scene_mod_max: 30,
    formulas: {
      ability_score: "round(0.7 * primary_score + 0.3 * secondary_score, 1) if has_secondary else round(primary_score, 1)",
      advantage: "0.50 * (roll - dice_mid) + 0.70 * (ability_score - 50.0) + scene_mod + diff_mod - (action_risk - 50.0)",
      success_prob: "clamp(sigmoid(advantage / 15.0), diff_min_prob, diff_max_prob)",
      crit_success_prob: "min(success_prob * 0.60, success_prob * clamp(0.06 + 0.34 * max(0.0, (success_prob - 0.50) / 0.46) + diff_crit_s_delta + (0.10 if roll >= dice_max * 0.95 else 0.0), 0.03, 0.55))",
      crit_fail_prob: "min((1.0 - success_prob) * 0.60, (1.0 - success_prob) * clamp((0.06 + 0.34 * max(0.0, ((1.0 - success_prob) - 0.50) / 0.46)) * diff_crit_f_scale + (0.10 if roll <= max(1, dice_min + floor((dice_max - dice_min) * 0.05)) else 0.0), 0.02, 0.60))",
    },
    directive: {
      hidden: true,
      silent_prose: true,
      header: "【后台剧情裁定（严格锁定，仅作导演指令）】",
      anti_meta_rule: "【沉浸铁律】本条仅为后台导演暗线指令，严禁在正文剧情、对白、心理描写、系统面板或行动推荐中出现“骰子、点数、检定、判定、成功率、系统裁定、大成功、大失败”等任何桌游或元叙事字眼，必须完全转化为合乎逻辑的动作细节、感官描写与战局变化来自然呈现上述结果。",
      tier_labels: { crit_success: "大成功", success: "成功", fail: "失败", crit_fail: "大失败" },
      tier_descriptions: {
        crit_success: "压倒性成功（超常发挥，达成预期并创造额外战术优势或关键破绽）",
        success: "顺利成功（行动达成目标，但敌人仍保持警觉或留下合理后续代价）",
        fail: "受挫失败（行动落空、受阻或暴露，必须承担受伤、被逼退或陷入劣势的后果）",
        crit_fail: "严重溃败（致命失手，行动彻底崩盘并导致重大伤势、缴械或陷入绝境危机）",
      },
    },
  };
}

interface RuleEngineEditorProps {
  ruleEngine?: RuleEngineConfig;
  onChange: (next: RuleEngineConfig) => void;
  notify: (msg: string) => void;
}

export function RuleEngineEditor({ ruleEngine, onChange, notify }: RuleEngineEditorProps) {
  const cfg: RuleEngineConfig = ruleEngine && typeof ruleEngine === "object"
    ? { ...makeDefaultEngine(), ...ruleEngine }
    : makeDefaultEngine();

  const [templates, setTemplates] = useState<RuleTemplateItem[]>([]);
  const [selectedTpl, setSelectedTpl] = useState<string>(cfg.template_id || "swat2_standard");
  const [jsonMode, setJsonMode] = useState(false);
  const [jsonText, setJsonText] = useState("");
  const [detailTab, setDetailTab] = useState<"domains" | "difficulties" | "ranks" | "triggers" | "directive">("domains");
  const [showCheatsheet, setShowCheatsheet] = useState(false);
  const [openSections, setOpenSections] = useState({
    stats: true,
    formulas: true,
    modifiers: true,
    details: false,
    tester: true,
  });

  // Dry-run tester state
  const [testAction, setTestAction] = useState("狙击远程精准点射敌方哨兵");
  const [testRoll, setTestRoll] = useState("55");
  const [testStage, setTestStage] = useState("潜行阶段");
  const [testDiff, setTestDiff] = useState(cfg.default_difficulty || "普通");
  const [testOverrides, setTestOverrides] = useState<Record<string, string>>({});
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<any>(null);

  useEffect(() => {
    apiFetch<{ status: string; templates: RuleTemplateItem[] }>("/api/trpg/rule_templates")
      .then((res) => {
        if (Array.isArray(res.templates)) {
          setTemplates(res.templates);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (jsonMode) {
      setJsonText(JSON.stringify(cfg, null, 2));
    }
  }, [jsonMode]);

  useEffect(() => {
    if (cfg.difficulties?.length && !cfg.difficulties.some((d) => d.name === testDiff)) {
      setTestDiff(cfg.default_difficulty || cfg.difficulties[0].name);
    }
  }, [cfg.template_id, cfg.difficulties?.length]);

  const patch = (partial: Partial<RuleEngineConfig>) => {
    onChange({ ...cfg, ...partial });
  };

  const applyTemplate = (tplId: string) => {
    const found = templates.find((t) => t.id === tplId);
    if (!found) return;
    const cloned = JSON.parse(JSON.stringify(found.rule_engine)) as RuleEngineConfig;
    onChange(cloned);
    if (jsonMode) setJsonText(JSON.stringify(cloned, null, 2));
    setTestDiff(cloned.default_difficulty || cloned.difficulties?.[0]?.name || "普通");
    notify(`已载入规则模板「${found.name}」（记得点击右上角「保存剧本」生效）`);
  };

  const applyJsonText = () => {
    try {
      const parsed = JSON.parse(jsonText);
      onChange({ ...makeDefaultEngine(), ...parsed });
      notify("已应用 JSON 规则配置");
    } catch {
      notify("JSON 格式无效，请检查语法");
    }
  };

  const toggleSec = (k: keyof typeof openSections) => {
    setOpenSections((prev) => ({ ...prev, [k]: !prev[k] }));
  };

  const addQuickStat = (preset: "hp" | "mp" | "derived" | "custom") => {
    const map: Record<typeof preset, RuleStatDef> = {
      hp: { key: "hp", label: "生命值 HP", kind: "resource", initial: "100", min: "0", max: "100", formula: "", visible: true },
      mp: { key: "mp", label: "魔力值 MP", kind: "resource", initial: "30 + 智力 * 4", min: "0", max: "30 + 智力 * 4", formula: "", visible: true },
      derived: { key: `atk_${(cfg.stats?.length || 0) + 1}`, label: "攻击力", kind: "derived", initial: "", min: "0", max: "9999", formula: "round(力量 * 1.5 + 敏捷 * 0.5)", visible: true },
      custom: { key: `stat_${(cfg.stats?.length || 0) + 1}`, label: "自定义数值", kind: "resource", initial: "50", min: "0", max: "100", formula: "", visible: true },
    };
    patch({ stats: [...(cfg.stats || []), map[preset]] });
  };

  const updateStat = (idx: number, partial: Partial<RuleStatDef>) => {
    const arr = [...(cfg.stats || [])];
    arr[idx] = { ...arr[idx], ...partial };
    patch({ stats: arr });
  };

  const addModifier = () => {
    const next: RuleModifierDef = {
      id: `mod_${Date.now()}`,
      name: "新情境修正",
      enabled: true,
      exclusive_group: "",
      condition: "hp <= 30",
      delta: "-12",
    };
    patch({ modifiers: [...(cfg.modifiers || []), next] });
  };

  const updateModifier = (idx: number, partial: Partial<RuleModifierDef>) => {
    const arr = [...(cfg.modifiers || [])];
    arr[idx] = { ...arr[idx], ...partial };
    patch({ modifiers: arr });
  };

  const addDomain = () => {
    const next: RuleActionDomain = {
      attr: `属性${(cfg.action_domains?.length || 0) + 1}`,
      aliases: [],
      keywords: ["关键词"],
      base_risk: 50,
    };
    patch({ action_domains: [...(cfg.action_domains || []), next] });
  };

  const addDifficulty = () => {
    const next: RuleDifficultyDef = {
      name: `难度${(cfg.difficulties?.length || 0) + 1}`,
      mod: 0,
      crit_s_delta: 0,
      crit_f_scale: 1,
      min_prob: 0.04,
      max_prob: 0.96,
    };
    patch({ difficulties: [...(cfg.difficulties || []), next] });
  };

  const handleRunTest = async () => {
    setTesting(true);
    try {
      const attrOverrides: Record<string, any> = {};
      const resOverrides: Record<string, number> = {};
      for (const sd of cfg.stats || []) {
        const raw = (testOverrides[sd.key] ?? "").trim();
        if (!raw) continue;
        if (sd.kind === "resource") {
          const num = Number(raw);
          if (!Number.isNaN(num)) resOverrides[sd.key] = num;
        } else if (sd.kind === "attribute") {
          const num = Number(raw);
          attrOverrides[sd.key] = !Number.isNaN(num) && raw !== "" ? num : raw;
        }
      }
      const res = await apiFetch<any>("/api/trpg/test_rule_engine", {
        method: "POST",
        body: JSON.stringify({
          rule_engine: cfg,
          test_input: {
            action_text: testAction,
            forced_roll: testRoll.trim() ? Number(testRoll) : undefined,
            difficulty: testDiff,
            stage: testStage,
            attributes: attrOverrides,
            resources: resOverrides,
            force_enable: true,
          },
        }),
      });
      setTestResult(res);
    } catch (err: any) {
      notify(err?.message || "公式试算失败");
    } finally {
      setTesting(false);
    }
  };

  const splitCsv = (s: string) => s.split(/[,，]/).map((x) => x.trim()).filter(Boolean);

  return (
    <div className="space-y-3 text-xs">
      {/* Header Control Strip */}
      <div className="rounded-2xl border p-3.5 sm:p-4 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span className="font-semibold text-sm">可编程数值与判定公式引擎（无黑箱）</span>
          </div>
          <button
            type="button"
            onClick={() => setJsonMode((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px]"
            style={{
              borderColor: jsonMode ? "var(--accent)" : "var(--border-subtle)",
              background: jsonMode ? "var(--accent-soft)" : "var(--bg-input)",
              color: jsonMode ? "var(--accent)" : "var(--text-secondary)",
            }}
          >
            <Code2 className="h-3.5 w-3.5" />
            {jsonMode ? "切回可视化编辑" : "查看 / 编辑 JSON 源码"}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <label className="inline-flex items-center gap-2 font-medium cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(cfg.enabled)}
              onChange={(e) => patch({ enabled: e.target.checked })}
            />
            <span>启用自定义规则与公式引擎</span>
          </label>
          <label className="inline-flex items-center gap-1.5 cursor-pointer" style={{ color: "var(--text-secondary)" }}>
            <input
              type="checkbox"
              checked={cfg.stats_enabled !== false}
              onChange={(e) => patch({ stats_enabled: e.target.checked })}
            />
            <span>数值/派生公式 ({cfg.stats?.length || 0}项)</span>
          </label>
          <label className="inline-flex items-center gap-1.5 cursor-pointer" style={{ color: "var(--text-secondary)" }}>
            <input
              type="checkbox"
              checked={cfg.judgment_enabled !== false}
              onChange={(e) => patch({ judgment_enabled: e.target.checked })}
            />
            <span>行动成功率暗骰判定 ({cfg.modifiers?.length || 0}条修正)</span>
          </label>
        </div>

        {templates.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pt-1 border-t" style={{ borderColor: "var(--border-subtle)" }}>
            <span style={{ color: "var(--text-muted)" }}>标准预设模板：</span>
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

      {jsonMode ? (
        <div className="rounded-2xl border p-3.5 space-y-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
          <div className="flex items-center justify-between">
            <span className="font-semibold">完整 rule_engine JSON 配置（可直接修改并应用）</span>
            <button
              type="button"
              onClick={applyJsonText}
              className="rounded-lg px-3 py-1 font-medium"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              应用 JSON 到草稿
            </button>
          </div>
          <ExpandableField
            compact
            mono
            rows={20}
            expandedRows={26}
            modalTitle="完整 rule_engine JSON 源码"
            value={jsonText}
            onChange={setJsonText}
          />
        </div>
      ) : (
        <>
          {/* Section A: Custom Stats & Derived Math Formulas */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <button type="button" onClick={() => toggleSec("stats")} className="flex items-center gap-1.5 font-semibold">
                {openSections.stats ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                A. 自定义数值与派生公式（HP / MP / 属性 / 任意数值）
              </button>
              <div className="flex flex-wrap items-center gap-1.5">
                <button type="button" onClick={() => addQuickStat("hp")} className="rounded border px-2 py-0.5 text-[11px]" style={{ borderColor: "var(--border-subtle)" }}>+ HP</button>
                <button type="button" onClick={() => addQuickStat("mp")} className="rounded border px-2 py-0.5 text-[11px]" style={{ borderColor: "var(--border-subtle)" }}>+ MP</button>
                <button type="button" onClick={() => addQuickStat("derived")} className="rounded border px-2 py-0.5 text-[11px]" style={{ borderColor: "var(--border-subtle)" }}>+ 派生属性</button>
                <button
                  type="button"
                  onClick={() => addQuickStat("custom")}
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                  style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                >
                  <Plus className="h-3 w-3" /> 自定义
                </button>
              </div>
            </div>

            {openSections.stats && (
              <div className="space-y-2">
                <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                  资源条（如 <code className="px-1">hp</code> / <code className="px-1">mp</code>）支持将上限设为数学公式（如 <code className="px-1">30 + 智力 * 4</code>）；派生数值的「公式」会在开局与每回合 AI 回复后自动确定性重算并同步到右侧状态面板。
                </div>
                {(cfg.stats || []).length === 0 ? (
                  <div className="rounded-lg border p-2.5 text-[11px]" style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}>
                    暂无自定义数值，可点击右上角快速添加 HP / MP / 派生属性。
                  </div>
                ) : (
                  <div className="space-y-2">
                    {(cfg.stats || []).map((st, idx) => (
                      <div key={idx} className="grid grid-cols-2 sm:grid-cols-12 gap-1.5 items-center rounded-xl border p-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                        <input
                          value={st.key}
                          onChange={(e) => updateStat(idx, { key: e.target.value })}
                          placeholder="变量键名(如 hp)"
                          className="col-span-1 sm:col-span-2 rounded border px-2 py-1 font-mono outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          value={st.label}
                          onChange={(e) => updateStat(idx, { label: e.target.value })}
                          placeholder="显示名称"
                          className="col-span-1 sm:col-span-2 rounded border px-2 py-1 outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <select
                          value={st.kind}
                          onChange={(e) => updateStat(idx, { kind: e.target.value as any })}
                          className="col-span-1 sm:col-span-2 rounded border px-1.5 py-1 outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        >
                          <option value="resource">资源条(HP/MP)</option>
                          <option value="attribute">基础属性</option>
                          <option value="derived">派生公式值</option>
                        </select>
                        <input
                          value={st.initial}
                          onChange={(e) => updateStat(idx, { initial: e.target.value })}
                          placeholder="初始值/公式"
                          title="开局初始值或公式（如 80 + 体质 * 5）"
                          className="col-span-1 sm:col-span-2 rounded border px-2 py-1 font-mono outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          value={st.max}
                          onChange={(e) => updateStat(idx, { max: e.target.value })}
                          placeholder="上限/公式"
                          title="上限数值或公式（如 30 + 智力 * 4）"
                          className="col-span-1 sm:col-span-1 rounded border px-2 py-1 font-mono outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          value={st.formula}
                          onChange={(e) => updateStat(idx, { formula: e.target.value })}
                          placeholder="派生/重算公式"
                          title="每回合自动重算公式（如 round(力量 * 1.5 + 敏捷 * 0.5)）"
                          className="col-span-2 sm:col-span-2 rounded border px-2 py-1 font-mono outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <div className="col-span-2 sm:col-span-1 flex items-center justify-end gap-1.5">
                          <input
                            type="checkbox"
                            checked={st.visible !== false}
                            title="在状态面板显示"
                            onChange={(e) => updateStat(idx, { visible: e.target.checked })}
                          />
                          <button
                            type="button"
                            onClick={() => patch({ stats: cfg.stats.filter((_, i) => i !== idx) })}
                            title="删除"
                          >
                            <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Section B: Core Judgment Math Formulas */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <button type="button" onClick={() => toggleSec("formulas")} className="flex items-center gap-1.5 font-semibold">
                {openSections.formulas ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                B. 核心成功率与判定数学公式
              </button>
              <button
                type="button"
                onClick={() => setShowCheatsheet((v) => !v)}
                className="text-[11px] underline"
                style={{ color: "var(--accent)" }}
              >
                {showCheatsheet ? "收起可用变量与函数" : "查看可用变量与安全函数"}
              </button>
            </div>

            {showCheatsheet && (
              <div className="rounded-xl border p-2.5 text-[11px] space-y-1 font-mono" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--text-secondary)" }}>
                <div><strong>骰子与基础：</strong>roll, raw_total, dice_min, dice_max, dice_mid, action_risk</div>
                <div><strong>能力与难度：</strong>primary_score, secondary_score, has_secondary, ability_score, scene_mod, diff_mod, diff_min_prob, diff_max_prob, diff_crit_s_delta, diff_crit_f_scale</div>
                <div><strong>状态与上下文：</strong>hp, mp, sanity, corruption, stage, restraint_text, faction, play_mode, action_text, equip_and_specialty, is_restrained{(cfg.stats || []).length > 0 ? `, ${(cfg.stats || []).map((s) => s.key).join(", ")}` : ""}</div>
                <div><strong>安全函数：</strong>min, max, abs, round, floor, ceil, sqrt, exp, log, clamp(x,lo,hi), sigmoid(x), lerp(a,b,t), rank_score(x), has_any(txt, kws), stat(k), stat_max(k), stat_ratio(k)</div>
              </div>
            )}

            {openSections.formulas && (
              <div className="space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <label className="space-y-1">
                    <span style={{ color: "var(--text-secondary)" }}>基础骰子表达式</span>
                    <input
                      value={cfg.dice_expression}
                      onChange={(e) => patch({ dice_expression: e.target.value })}
                      placeholder="1d100 / 1d20 / 2d6"
                      className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    />
                  </label>
                  <label className="space-y-1">
                    <span style={{ color: "var(--text-secondary)" }}>情境修正下限 (scene_mod_min)</span>
                    <input
                      type="number"
                      value={cfg.scene_mod_min}
                      onChange={(e) => patch({ scene_mod_min: Number(e.target.value) })}
                      className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    />
                  </label>
                  <label className="space-y-1">
                    <span style={{ color: "var(--text-secondary)" }}>情境修正上限 (scene_mod_max)</span>
                    <input
                      type="number"
                      value={cfg.scene_mod_max}
                      onChange={(e) => patch({ scene_mod_max: Number(e.target.value) })}
                      className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    />
                  </label>
                </div>

                {(
                  [
                    ["ability_score", "1. 综合能力分公式 (ability_score)"],
                    ["advantage", "2. 局势优势度公式 (advantage)"],
                    ["success_prob", "3. 成功概率公式 (success_prob ∈ [0, 1])"],
                    ["crit_success_prob", "4. 大成功概率公式 (crit_success_prob)"],
                    ["crit_fail_prob", "5. 大失败概率公式 (crit_fail_prob)"],
                  ] as Array<[keyof RuleEngineConfig["formulas"], string]>
                ).map(([fk, flbl]) => (
                  <ExpandableField
                    key={fk}
                    label={flbl}
                    value={cfg.formulas[fk]}
                    onChange={(val) => patch({ formulas: { ...cfg.formulas, [fk]: val } })}
                    rows={1}
                    expandedRows={5}
                    mono
                  />
                ))}
              </div>
            )}
          </div>

          {/* Section C: Conditional Modifiers */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex items-center justify-between gap-2">
              <button type="button" onClick={() => toggleSec("modifiers")} className="flex items-center gap-1.5 font-semibold">
                {openSections.modifiers ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                C. 情境与条件修正公式 ({cfg.modifiers?.length || 0} 条)
              </button>
              <button
                type="button"
                onClick={addModifier}
                className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]"
                style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
              >
                <Plus className="h-3 w-3" /> 添加修正规则
              </button>
            </div>

            {openSections.modifiers && (
              <div className="space-y-1.5 max-h-80 overflow-y-auto pr-1">
                {(cfg.modifiers || []).map((m, idx) => (
                  <div key={m.id || idx} className="grid grid-cols-1 sm:grid-cols-12 gap-1.5 items-center rounded-xl border p-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                    <div className="sm:col-span-3 flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={m.enabled !== false}
                        onChange={(e) => updateModifier(idx, { enabled: e.target.checked })}
                      />
                      <input
                        value={m.name}
                        onChange={(e) => updateModifier(idx, { name: e.target.value })}
                        placeholder="修正名"
                        className="w-full rounded border px-2 py-1 outline-none"
                        style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                      />
                    </div>
                    <input
                      value={m.exclusive_group}
                      onChange={(e) => updateModifier(idx, { exclusive_group: e.target.value })}
                      placeholder="互斥组(可选)"
                      title="同组名仅首个命中条件生效"
                      className="sm:col-span-2 rounded border px-2 py-1 font-mono outline-none"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                    <input
                      value={m.condition}
                      onChange={(e) => updateModifier(idx, { condition: e.target.value })}
                      placeholder="触发条件表达式"
                      className="sm:col-span-5 rounded border px-2 py-1 font-mono text-[11px] outline-none"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                    <input
                      value={m.delta}
                      onChange={(e) => updateModifier(idx, { delta: e.target.value })}
                      placeholder="加减公式"
                      className="sm:col-span-1 rounded border px-2 py-1 font-mono text-[11px] outline-none"
                      style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                    />
                    <div className="sm:col-span-1 flex justify-end">
                      <button
                        type="button"
                        onClick={() => patch({ modifiers: cfg.modifiers.filter((_, i) => i !== idx) })}
                        title="删除"
                      >
                        <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Section D: Domains, Difficulties, Ranks, Triggers, Directive */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <button type="button" onClick={() => toggleSec("details")} className="flex items-center gap-1.5 font-semibold">
              {openSections.details ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
              D. 行动判定域 · 难度参数 · 等级映射 · 触发过滤与导演文案
            </button>

            {openSections.details && (
              <div className="space-y-3 pt-1">
                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      ["domains", `判定域 (${cfg.action_domains?.length || 0})`],
                      ["difficulties", `难度表 (${cfg.difficulties?.length || 0})`],
                      ["ranks", "等级映射 (S+~E-)"],
                      ["triggers", "触发与风险词"],
                      ["directive", "导演指令文案"],
                    ] as Array<[typeof detailTab, string]>
                  ).map(([tk, lbl]) => (
                    <button
                      key={tk}
                      type="button"
                      onClick={() => setDetailTab(tk)}
                      className="rounded-lg border px-2.5 py-1 text-[11px]"
                      style={{
                        borderColor: detailTab === tk ? "var(--accent)" : "var(--border-subtle)",
                        background: detailTab === tk ? "var(--accent-soft)" : "var(--bg-input)",
                        color: detailTab === tk ? "var(--accent)" : "var(--text-secondary)",
                      }}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>

                {detailTab === "domains" && (
                  <div className="space-y-2">
                    <div className="flex justify-end">
                      <button type="button" onClick={addDomain} className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]" style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}>
                        <Plus className="h-3 w-3" /> 添加判定域
                      </button>
                    </div>
                    {(cfg.action_domains || []).map((dm, idx) => (
                      <div key={idx} className="space-y-1.5 rounded-xl border p-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                        <div className="flex flex-wrap items-center gap-2">
                          <input
                            value={dm.attr}
                            onChange={(e) => {
                              const arr = [...cfg.action_domains];
                              arr[idx] = { ...dm, attr: e.target.value };
                              patch({ action_domains: arr });
                            }}
                            placeholder="主属性名"
                            className="w-28 rounded border px-2 py-1 outline-none"
                            style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                          />
                          <input
                            value={(dm.aliases || []).join(", ")}
                            onChange={(e) => {
                              const arr = [...cfg.action_domains];
                              arr[idx] = { ...dm, aliases: splitCsv(e.target.value) };
                              patch({ action_domains: arr });
                            }}
                            placeholder="别名(如 STR)"
                            className="w-32 rounded border px-2 py-1 outline-none"
                            style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                          />
                          <label className="inline-flex items-center gap-1">
                            <span style={{ color: "var(--text-muted)" }}>基础风险:</span>
                            <input
                              type="number"
                              value={dm.base_risk}
                              onChange={(e) => {
                                const arr = [...cfg.action_domains];
                                arr[idx] = { ...dm, base_risk: Number(e.target.value) };
                                patch({ action_domains: arr });
                              }}
                              className="w-16 rounded border px-2 py-1 font-mono outline-none"
                              style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                            />
                          </label>
                          <button
                            type="button"
                            onClick={() => patch({ action_domains: cfg.action_domains.filter((_, i) => i !== idx) })}
                            className="ml-auto"
                          >
                            <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                          </button>
                        </div>
                        <textarea
                          rows={2}
                          value={(dm.keywords || []).join(", ")}
                          onChange={(e) => {
                            const arr = [...cfg.action_domains];
                            arr[idx] = { ...dm, keywords: splitCsv(e.target.value) };
                            patch({ action_domains: arr });
                          }}
                          placeholder="触发关键词（逗号分隔）"
                          className="w-full rounded border p-2 text-[11px] outline-none"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                      </div>
                    ))}
                  </div>
                )}

                {detailTab === "difficulties" && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="inline-flex items-center gap-1.5">
                        <span style={{ color: "var(--text-secondary)" }}>默认难度:</span>
                        <select
                          value={cfg.default_difficulty}
                          onChange={(e) => patch({ default_difficulty: e.target.value })}
                          className="rounded border px-2 py-1"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        >
                          {(cfg.difficulties || []).map((d) => (
                            <option key={d.name} value={d.name}>{d.name}</option>
                          ))}
                        </select>
                      </label>
                      <button type="button" onClick={addDifficulty} className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px]" style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}>
                        <Plus className="h-3 w-3" /> 添加难度档
                      </button>
                    </div>
                    {(cfg.difficulties || []).map((df, idx) => (
                      <div key={idx} className="grid grid-cols-2 sm:grid-cols-7 gap-1.5 items-center rounded-xl border p-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                        <input
                          value={df.name}
                          onChange={(e) => {
                            const arr = [...cfg.difficulties];
                            arr[idx] = { ...df, name: e.target.value };
                            patch({ difficulties: arr });
                          }}
                          placeholder="名称"
                          className="rounded border px-2 py-1"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          type="number"
                          step="1"
                          value={df.mod}
                          title="diff_mod"
                          onChange={(e) => {
                            const arr = [...cfg.difficulties];
                            arr[idx] = { ...df, mod: Number(e.target.value) };
                            patch({ difficulties: arr });
                          }}
                          className="rounded border px-2 py-1 font-mono"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          type="number"
                          step="0.01"
                          value={df.crit_s_delta}
                          title="crit_s_delta"
                          onChange={(e) => {
                            const arr = [...cfg.difficulties];
                            arr[idx] = { ...df, crit_s_delta: Number(e.target.value) };
                            patch({ difficulties: arr });
                          }}
                          className="rounded border px-2 py-1 font-mono"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          type="number"
                          step="0.05"
                          value={df.crit_f_scale}
                          title="crit_f_scale"
                          onChange={(e) => {
                            const arr = [...cfg.difficulties];
                            arr[idx] = { ...df, crit_f_scale: Number(e.target.value) };
                            patch({ difficulties: arr });
                          }}
                          className="rounded border px-2 py-1 font-mono"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          type="number"
                          step="0.01"
                          value={df.min_prob}
                          title="min_prob"
                          onChange={(e) => {
                            const arr = [...cfg.difficulties];
                            arr[idx] = { ...df, min_prob: Number(e.target.value) };
                            patch({ difficulties: arr });
                          }}
                          className="rounded border px-2 py-1 font-mono"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <input
                          type="number"
                          step="0.01"
                          value={df.max_prob}
                          title="max_prob"
                          onChange={(e) => {
                            const arr = [...cfg.difficulties];
                            arr[idx] = { ...df, max_prob: Number(e.target.value) };
                            patch({ difficulties: arr });
                          }}
                          className="rounded border px-2 py-1 font-mono"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                        <button
                          type="button"
                          onClick={() => patch({ difficulties: cfg.difficulties.filter((_, i) => i !== idx) })}
                          className="justify-self-end"
                        >
                          <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {detailTab === "ranks" && (
                  <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
                    {Object.entries(cfg.rank_scores || {}).map(([rk, sc]) => (
                      <label key={rk} className="flex items-center justify-between gap-1 rounded-lg border px-2 py-1" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                        <span className="font-mono font-semibold">{rk}</span>
                        <input
                          type="number"
                          value={sc}
                          onChange={(e) => patch({ rank_scores: { ...cfg.rank_scores, [rk]: Number(e.target.value) } })}
                          className="w-12 rounded border px-1 py-0.5 text-right font-mono"
                          style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
                        />
                      </label>
                    ))}
                  </div>
                )}

                {detailTab === "triggers" && (
                  <div className="space-y-2">
                    <label className="inline-flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={cfg.triggers.require_history}
                        onChange={(e) => patch({ triggers: { ...cfg.triggers, require_history: e.target.checked } })}
                      />
                      <span>要求已有历史对话后才触发（跳过首句开场模板）</span>
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <label className="space-y-1">
                        <span style={{ color: "var(--text-secondary)" }}>高风险关键词 (+{cfg.triggers.high_risk_delta} 风险)</span>
                        <input
                          value={(cfg.triggers.high_risk_keywords || []).join(", ")}
                          onChange={(e) => patch({ triggers: { ...cfg.triggers, high_risk_keywords: splitCsv(e.target.value) } })}
                          className="w-full rounded border px-2 py-1"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        />
                      </label>
                      <label className="space-y-1">
                        <span style={{ color: "var(--text-secondary)" }}>低风险关键词 ({cfg.triggers.low_risk_delta} 风险)</span>
                        <input
                          value={(cfg.triggers.low_risk_keywords || []).join(", ")}
                          onChange={(e) => patch({ triggers: { ...cfg.triggers, low_risk_keywords: splitCsv(e.target.value) } })}
                          className="w-full rounded border px-2 py-1"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        />
                      </label>
                      <label className="space-y-1">
                        <span style={{ color: "var(--text-secondary)" }}>跳过阶段（默认不掷骰）</span>
                        <input
                          value={(cfg.triggers.skip_stages || []).join(", ")}
                          onChange={(e) => patch({ triggers: { ...cfg.triggers, skip_stages: splitCsv(e.target.value) } })}
                          className="w-full rounded border px-2 py-1"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        />
                      </label>
                      <label className="space-y-1">
                        <span style={{ color: "var(--text-secondary)" }}>OOC / 元指令过滤词</span>
                        <input
                          value={(cfg.triggers.meta_hints || []).join(", ")}
                          onChange={(e) => patch({ triggers: { ...cfg.triggers, meta_hints: splitCsv(e.target.value) } })}
                          className="w-full rounded border px-2 py-1"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        />
                      </label>
                    </div>
                  </div>
                )}

                {detailTab === "directive" && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap gap-4">
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={cfg.directive.hidden}
                          onChange={(e) => patch({ directive: { ...cfg.directive, hidden: e.target.checked } })}
                        />
                        <span>暗骰模式（不对玩家正文暴露骰子）</span>
                      </label>
                      <label className="inline-flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={cfg.directive.silent_prose}
                          onChange={(e) => patch({ directive: { ...cfg.directive, silent_prose: e.target.checked } })}
                        />
                        <span>导演指令脱敏（禁止把点数/%传给模型正文）</span>
                      </label>
                    </div>
                    <label className="block space-y-1">
                      <span style={{ color: "var(--text-secondary)" }}>指令头</span>
                      <input
                        value={cfg.directive.header}
                        onChange={(e) => patch({ directive: { ...cfg.directive, header: e.target.value } })}
                        className="w-full rounded border px-2 py-1"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                      />
                    </label>
                    {(["crit_success", "success", "fail", "crit_fail"] as const).map((tier) => (
                      <label key={tier} className="block space-y-1">
                        <span style={{ color: "var(--text-secondary)" }}>{cfg.directive.tier_labels?.[tier] || tier} 导演描述</span>
                        <input
                          value={cfg.directive.tier_descriptions?.[tier] || ""}
                          onChange={(e) =>
                            patch({
                              directive: {
                                ...cfg.directive,
                                tier_descriptions: { ...cfg.directive.tier_descriptions, [tier]: e.target.value },
                              },
                            })
                          }
                          className="w-full rounded border px-2 py-1"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        />
                      </label>
                    ))}
                    <ExpandableField
                      label="沉浸铁律附加指令"
                      rows={2}
                      expandedRows={7}
                      value={cfg.directive.anti_meta_rule}
                      onChange={(val) => patch({ directive: { ...cfg.directive, anti_meta_rule: val } })}
                    />
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Section E: Live Dry-Run Formula Tester */}
          <div className="rounded-2xl border p-3.5 sm:p-4 space-y-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex items-center justify-between gap-2">
              <button type="button" onClick={() => toggleSec("tester")} className="flex items-center gap-1.5 font-semibold">
                <Calculator className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                E. 公式实时试算器（立即验证语法、派生数值与成功率）
              </button>
              <button
                type="button"
                disabled={testing}
                onClick={handleRunTest}
                className="inline-flex items-center gap-1 rounded-lg px-3 py-1 font-medium disabled:opacity-50"
                style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
              >
                <Play className="h-3 w-3" />
                {testing ? "试算中..." : "试算公式"}
              </button>
            </div>

            {openSections.tester && (
              <div className="space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                  <label className="sm:col-span-2 space-y-1">
                    <span style={{ color: "var(--text-secondary)" }}>模拟玩家行动</span>
                    <input
                      value={testAction}
                      onChange={(e) => setTestAction(e.target.value)}
                      className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    />
                  </label>
                  <label className="space-y-1">
                    <span style={{ color: "var(--text-secondary)" }}>模拟骰点 (roll)</span>
                    <input
                      value={testRoll}
                      onChange={(e) => setTestRoll(e.target.value)}
                      placeholder="留空则随机"
                      className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    />
                  </label>
                  <div className="grid grid-cols-2 gap-1.5">
                    <label className="space-y-1">
                      <span style={{ color: "var(--text-secondary)" }}>难度</span>
                      <select
                        value={testDiff}
                        onChange={(e) => setTestDiff(e.target.value)}
                        className="w-full rounded-lg border px-2 py-1.5"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                      >
                        {(cfg.difficulties || []).map((d) => (
                          <option key={d.name} value={d.name}>{d.name}</option>
                        ))}
                      </select>
                    </label>
                    <label className="space-y-1">
                      <span style={{ color: "var(--text-secondary)" }}>当前阶段</span>
                      <input
                        value={testStage}
                        onChange={(e) => setTestStage(e.target.value)}
                        className="w-full rounded-lg border px-2 py-1.5 outline-none"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                      />
                    </label>
                  </div>
                </div>

                {(cfg.stats || []).some((s) => s.kind !== "derived") && (
                  <div className="flex flex-wrap gap-2">
                    {(cfg.stats || [])
                      .filter((s) => s.kind !== "derived")
                      .map((s) => (
                        <label key={s.key} className="inline-flex items-center gap-1 rounded-lg border px-2 py-1" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                          <span style={{ color: "var(--text-muted)" }}>{s.label || s.key}:</span>
                          <input
                            value={testOverrides[s.key] ?? ""}
                            onChange={(e) => setTestOverrides((p) => ({ ...p, [s.key]: e.target.value }))}
                            placeholder={s.initial || (s.kind === "attribute" ? "A/B/12" : "100")}
                            className="w-14 bg-transparent font-mono outline-none"
                          />
                        </label>
                      ))}
                  </div>
                )}

                {testResult && (
                  <div className="rounded-xl border p-3 space-y-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
                    {testResult.errors?.length > 0 && (
                      <div className="rounded-lg border p-2 space-y-1" style={{ borderColor: "var(--danger)", background: "var(--danger-soft)", color: "var(--danger)" }}>
                        {testResult.errors.map((er: any, i: number) => (
                          <div key={i} className="font-mono text-[11px]">[{er.scope}] {er.message}</div>
                        ))}
                      </div>
                    )}

                    {testResult.stat_trace?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {testResult.stat_trace.map((tr: any, i: number) => (
                          <span key={i} className="rounded border px-2 py-0.5 font-mono text-[11px]" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
                            {tr.label || tr.key}: {tr.kind === "resource" ? `${tr.current}/${tr.max}` : tr.value}
                          </span>
                        ))}
                      </div>
                    )}

                    {testResult.roll_result ? (
                      <div className="space-y-1.5 text-[11px]">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold" style={{ color: "var(--accent)" }}>
                            判定结果：{testResult.roll_result.tier_label}
                          </span>
                          <span>成功率 {testResult.roll_result.success_prob}%</span>
                          <span>大成功 {testResult.roll_result.crit_success_prob}%</span>
                          <span>大失败 {testResult.roll_result.crit_fail_prob}%</span>
                          <span style={{ color: "var(--text-muted)" }}>
                            主属性 {testResult.roll_result.primary_attr} ({testResult.roll_result.primary_rank}) · 能力分 {testResult.roll_result.ability_score} · 情境 {testResult.roll_result.scene_mod >= 0 ? `+${testResult.roll_result.scene_mod}` : testResult.roll_result.scene_mod}
                          </span>
                        </div>
                        {testResult.roll_result.factors?.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {testResult.roll_result.factors.map((f: string, idx: number) => (
                              <span key={idx} className="rounded border px-1.5 py-0.5 text-[10px]" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>{f}</span>
                            ))}
                          </div>
                        )}
                        {testResult.directive_preview && (
                          <pre className="whitespace-pre-wrap rounded-lg border p-2 text-[10px]" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)", color: "var(--text-secondary)" }}>
                            {testResult.directive_preview}
                          </pre>
                        )}
                      </div>
                    ) : (
                      <div style={{ color: "var(--text-muted)" }}>当前测试输入未命中任何行动判定域或触发词（未掷骰）。</div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
