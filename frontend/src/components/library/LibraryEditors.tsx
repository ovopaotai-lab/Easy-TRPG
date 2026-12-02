import React, { useState } from "react";
import { ChevronDown, ChevronRight, Plus, Save, Sliders, Trash2, X } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";
import type {
  CharacterCard,
  GameState,
  ProjectData,
  PromptVariableItem,
  QuickReplyItem,
  RuleEngineConfig,
  SetupDeckConfig,
  WorldbookEntry,
} from "../../types/api";
import { ExpandableField } from "../common/ExpandableField";
import { ModelAndSummaryEditor } from "../studio/ModelAndSummaryEditor";
import { RuleEngineEditor } from "../studio/RuleEngineEditor";
import { SetupDeckEditor } from "../studio/SetupDeckEditor";
import { WorldStateMemoryEditor } from "../studio/WorldStateMemoryEditor";

interface ProjectEditorModalProps {
  project: Partial<ProjectData>;
  isNew?: boolean;
  onClose: () => void;
  onSaved: (saved: ProjectData) => Promise<void> | void;
}

export function ProjectEditorModal({ project, isNew, onClose, onSaved }: ProjectEditorModalProps) {
  const notify = useAppStore((s) => s.notify);
  const [name, setName] = useState(project.name || "");
  const [category, setCategory] = useState(project.category || "跑团");
  const [ruleset, setRuleset] = useState<ProjectData["ruleset"]>(project.ruleset || "d20");
  const [author, setAuthor] = useState(project.author || "");
  const [tagsText, setTagsText] = useState((project.tags || []).join(", "));
  const [coverUrl, setCoverUrl] = useState(project.icon || project.avatar || "");
  const [description, setDescription] = useState(project.description || "");
  const [detailedDescription, setDetailedDescription] = useState(project.detailed_description || "");
  const [systemPrompt, setSystemPrompt] = useState(project.system_prompt || "");
  const [openingStatement, setOpeningStatement] = useState(project.opening_statement || "");
  const [openingGreetings, setOpeningGreetings] = useState<Array<{ id: string; title: string; content: string; isSandbox?: boolean }>>(
    Array.isArray(project.opening_greetings) ? project.opening_greetings.map((g) => ({ ...g })) : []
  );
  const [prefix, setPrefix] = useState(project.prefix || "");
  const [suffix, setSuffix] = useState(project.suffix || "");
  const [autoOptimizeHistory, setAutoOptimizeHistory] = useState<"inherit" | "on" | "off">(
    project.auto_optimize_history || "inherit"
  );
  const [cotEnabled, setCotEnabled] = useState<boolean>(project.cot_enabled !== false);
  const [customCss, setCustomCss] = useState(project.custom_css || "");
  const [ruleEngine, setRuleEngine] = useState<RuleEngineConfig | undefined>(
    project.rule_engine ? JSON.parse(JSON.stringify(project.rule_engine)) : undefined
  );
  const [setupDeck, setSetupDeck] = useState<SetupDeckConfig | undefined>(
    project.setup_deck ? JSON.parse(JSON.stringify(project.setup_deck)) : undefined
  );
  const [initialState, setInitialState] = useState<GameState | undefined>(
    project.initial_state ? JSON.parse(JSON.stringify(project.initial_state)) : undefined
  );
  const [memoryPalace, setMemoryPalace] = useState<Array<{ title?: string; key?: string; content: string }>>(
    Array.isArray(project.memory_palace) ? project.memory_palace.map((m) => ({ ...m })) : []
  );
  const [quickReplies, setQuickReplies] = useState<Array<QuickReplyItem | string>>(
    Array.isArray(project.quick_replies) ? JSON.parse(JSON.stringify(project.quick_replies)) : []
  );
  const [promptVariables, setPromptVariables] = useState<PromptVariableItem[]>(
    Array.isArray(project.prompt_variables) ? project.prompt_variables.map((v) => ({ ...v })) : []
  );
  const [useGlobalParams, setUseGlobalParams] = useState<boolean>(project.use_global_params !== false);
  const [completionParams, setCompletionParams] = useState<Record<string, any>>(
    project.completion_params ? { ...project.completion_params } : {}
  );
  const [autoSummarize, setAutoSummarize] = useState<boolean>(project.auto_summarize !== false);
  const [autoSummarizeRatio, setAutoSummarizeRatio] = useState<number>(project.auto_summarize_ratio ?? 0);
  const [summarizePrompt, setSummarizePrompt] = useState<string>(project.summarize_prompt || "");
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [advancedTab, setAdvancedTab] = useState<"rules" | "setup" | "state" | "model">("rules");
  const [worldBook, setWorldBook] = useState<WorldbookEntry[]>(
    Array.isArray(project.world_book) ? project.world_book.map((w) => ({ ...w })) : []
  );
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const handleAddGreeting = () => {
    setOpeningGreetings((prev) => [
      ...prev,
      {
        id: `og_${Date.now()}_${prev.length}`,
        title: `开场方案 ${prev.length + 1}`,
        content: "",
      },
    ]);
  };

  const handleAddWb = () => {
    setWorldBook((prev) => [
      ...prev,
      {
        id: `wb_${Date.now()}_${prev.length}`,
        name: "新词条",
        group: "核心世界观",
        enabled: true,
        constant: false,
        keys: [],
        match_type: "OR",
        key_region: 6,
        value_region: "System",
        sort: (prev.length + 1) * 10,
        depth: 5,
        probability: 100,
        content: "",
      },
    ]);
  };

  const handleSave = async () => {
    if (!name.trim()) {
      setSaveError("请输入剧本名称");
      return;
    }
    setSaving(true);
    setSaveError(null);
    try {
      const parsedTags = tagsText
        .split(/[,，]/)
        .map((t) => t.trim())
        .filter(Boolean);
      const cleanCover = coverUrl.trim();
      const payload: Partial<ProjectData> = {
        ...project,
        name: name.trim(),
        category: category.trim() || "跑团",
        ruleset,
        author: author.trim() || project.author || "Easy-TRPG",
        tags: parsedTags,
        icon: cleanCover,
        avatar: cleanCover,
        description: description.trim(),
        detailed_description: detailedDescription.trim(),
        system_prompt: systemPrompt,
        opening_statement: openingStatement,
        opening_greetings: openingGreetings.filter((g) => g.title.trim() || g.content.trim()),
        prefix,
        suffix,
        auto_optimize_history: autoOptimizeHistory,
        cot_enabled: cotEnabled,
        custom_css: customCss,
        ...(initialState ? { initial_state: initialState } : {}),
        memory_palace: memoryPalace,
        quick_replies: quickReplies,
        prompt_variables: promptVariables,
        use_global_params: useGlobalParams,
        completion_params: completionParams,
        max_context_turns: completionParams?.context ?? project.max_context_turns,
        auto_summarize: autoSummarize,
        auto_summarize_ratio: autoSummarizeRatio,
        summarize_prompt: summarizePrompt,
        ...(ruleEngine ? { rule_engine: ruleEngine } : {}),
        ...(setupDeck ? { setup_deck: setupDeck } : {}),
        world_book: worldBook,
      };
      if (isNew) {
        delete payload.id;
      }
      const res = await apiFetch<{ status: string; project: ProjectData }>("/api/projects", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await onSaved(res.project);
      onClose();
    } catch (err: any) {
      setSaveError(err?.message || "保存失败，请检查网络连接或后端状态");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2.5 sm:p-4 backdrop-blur-sm">
      <div
        className={`flex max-h-[92dvh] w-full flex-col rounded-2xl border shadow-2xl transition-all duration-150 ${
          advancedOpen ? "max-w-4xl" : "max-w-2xl"
        }`}
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)" }}
      >
        <div
          className="flex items-center justify-between border-b px-3.5 sm:px-5 py-3 sm:py-3.5"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <h3 className="text-sm font-semibold">{isNew ? "新建剧本" : `编辑剧本 · ${project.name || ""}`}</h3>
          <button type="button" onClick={onClose} className="rounded p-1 hover:opacity-80" style={{ color: "var(--text-muted)" }}>
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-3.5 sm:p-5 text-xs">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="space-y-1 sm:col-span-1">
              <span style={{ color: "var(--text-secondary)" }}>剧本名称</span>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="输入剧本名"
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>分类</span>
              <input
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="跑团 / 奇幻冒险 / 悬疑"
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>规则体系</span>
              <select
                value={ruleset || "d20"}
                onChange={(e) => setRuleset(e.target.value as ProjectData["ruleset"])}
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              >
                <option value="d20">D20</option>
                <option value="d100">CoC D100</option>
                <option value="2d6">PbtA 2d6</option>
                <option value="narrative">纯叙事</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>作者</span>
              <input
                value={author}
                onChange={(e) => setAuthor(e.target.value)}
                placeholder="作者署名"
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>简介页标签（逗号分隔）</span>
              <input
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="战术对抗, 高自由度"
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>封面图路径 / URL</span>
              <input
                value={coverUrl}
                onChange={(e) => setCoverUrl(e.target.value)}
                placeholder="/static/... 或 https://..."
                className="w-full rounded-lg border px-2.5 py-1.5 font-mono outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
          </div>

          <ExpandableField
            label="剧本简介"
            value={description}
            onChange={setDescription}
            rows={1}
            expandedRows={5}
            placeholder="一句话介绍背景与玩法..."
          />

          <ExpandableField
            label="详细玩法特色 (可选)"
            value={detailedDescription}
            onChange={setDetailedDescription}
            rows={3}
            expandedRows={10}
            placeholder="玩法规则说明、特色机制与推荐设置..."
          />

          <ExpandableField
            label="主持人系统提示词"
            value={systemPrompt}
            onChange={setSystemPrompt}
            rows={5}
            expandedRows={14}
            mono
            placeholder="世界观、文风约束与 DM 裁决规则..."
          />

          <ExpandableField
            label="默认开场白"
            value={openingStatement}
            onChange={setOpeningStatement}
            rows={3}
            expandedRows={10}
            placeholder="新建对话时的自动首句开场白（可选）..."
          />

          <div className="space-y-2 rounded-xl border p-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
            <div className="flex items-center justify-between">
              <span className="font-semibold">简介/开局推荐卡片 ({openingGreetings.length})</span>
              <button
                type="button"
                onClick={handleAddGreeting}
                className="inline-flex items-center gap-1 rounded-lg border px-2 py-1"
                style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
              >
                <Plus className="h-3 w-3" />
                新增开局卡片
              </button>
            </div>
            {openingGreetings.length === 0 ? (
              <div style={{ color: "var(--text-muted)" }}>暂无推荐开局卡片（使用默认开场白或自由输入首句）。</div>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {openingGreetings.map((og, idx) => (
                  <div
                    key={og.id || idx}
                    className="space-y-1.5 rounded-lg border p-2.5"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
                  >
                    <div className="flex items-center gap-2">
                      <input
                        value={og.title}
                        onChange={(e) =>
                          setOpeningGreetings((prev) => prev.map((it, i) => (i === idx ? { ...it, title: e.target.value } : it)))
                        }
                        placeholder="卡片标题"
                        className="flex-1 rounded border px-2 py-0.5 font-medium outline-none"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                      />
                      <button
                        type="button"
                        onClick={() => setOpeningGreetings((prev) => prev.filter((_, i) => i !== idx))}
                        style={{ color: "var(--danger)" }}
                        title="删除开局卡片"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <ExpandableField
                      compact
                      rows={2}
                      expandedRows={8}
                      modalTitle={`开局卡片 · ${og.title || `#${idx + 1}`}`}
                      value={og.content}
                      onChange={(val) =>
                        setOpeningGreetings((prev) => prev.map((it, i) => (i === idx ? { ...it, content: val } : it)))
                      }
                      placeholder="点击此卡片时发送的开局内容..."
                    />
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <ExpandableField
              label="玩家行动前置词"
              value={prefix}
              onChange={setPrefix}
              rows={1}
              expandedRows={5}
            />
            <ExpandableField
              label="玩家行动后置词"
              value={suffix}
              onChange={setSuffix}
              rows={1}
              expandedRows={5}
            />
          </div>

          <label className="block space-y-1">
            <span style={{ color: "var(--text-secondary)" }}>历史面板精简优化</span>
            <select
              value={autoOptimizeHistory}
              onChange={(e) => setAutoOptimizeHistory(e.target.value as "inherit" | "on" | "off")}
              className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
              style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
            >
              <option value="inherit">跟随全局（游戏卡默认开启，仅保留历史正文与最新状态栏）</option>
              <option value="on">强制开启（剔除历史旧代码/旧状态栏）</option>
              <option value="off">关闭（保留全部历史代码与旧状态栏）</option>
            </select>
          </label>

          <div className="rounded-xl border" style={{ borderColor: advancedOpen ? "var(--accent)" : "var(--border-subtle)", background: "var(--bg-elevated)" }}>
            <button
              type="button"
              onClick={() => setAdvancedOpen((v) => !v)}
              className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left transition hover:opacity-90"
            >
              <div className="flex items-center gap-2 min-w-0">
                {advancedOpen ? <ChevronDown className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} /> : <ChevronRight className="h-4 w-4 shrink-0" style={{ color: "var(--text-muted)" }} />}
                <Sliders className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
                <div className="min-w-0">
                  <div className="font-semibold" style={{ color: "var(--text-primary)" }}>
                    高级设定（规则公式 · 交互开局页 · 初始状态 · 独立模型与压缩）
                  </div>
                  <div className="text-[11px] truncate" style={{ color: "var(--text-muted)" }}>
                    {[
                      ruleEngine?.enabled ? `公式(${ruleEngine.dice_expression || "1d100"})` : "公式默认",
                      setupDeck?.enabled ? `开局页(${setupDeck.sections?.length || 0}块)` : "",
                      quickReplies.length > 0 ? `快捷×${quickReplies.length}` : "",
                      memoryPalace.length > 0 ? `记忆×${memoryPalace.length}` : "",
                      !useGlobalParams ? "独立采样参数" : "",
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span
                  className="rounded-full px-2 py-0.5 text-[10px] font-medium"
                  style={{
                    background:
                      ruleEngine?.enabled || setupDeck?.enabled || !useGlobalParams || quickReplies.length > 0 || memoryPalace.length > 0
                        ? "var(--success-soft)"
                        : "var(--bg-input)",
                    color:
                      ruleEngine?.enabled || setupDeck?.enabled || !useGlobalParams || quickReplies.length > 0 || memoryPalace.length > 0
                        ? "var(--success)"
                        : "var(--text-muted)",
                  }}
                >
                  {ruleEngine?.enabled || setupDeck?.enabled || !useGlobalParams || quickReplies.length > 0 || memoryPalace.length > 0
                    ? "已配置"
                    : "默认"}
                </span>
                <span className="text-[11px]" style={{ color: "var(--accent)" }}>
                  {advancedOpen ? "收起" : "展开"}
                </span>
              </div>
            </button>

            {advancedOpen && (
              <div className="border-t p-3 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(
                      [
                        ["rules", "跑团规则与数学公式"],
                        ["setup", "交互式开局页"],
                        ["state", "初始状态与快捷按钮"],
                        ["model", "模型参数与压缩"],
                      ] as const
                    ).map(([tk, lbl]) => (
                      <button
                        key={tk}
                        type="button"
                        onClick={() => setAdvancedTab(tk)}
                        className="rounded-lg border px-2.5 py-1 text-xs font-medium"
                        style={{
                          borderColor: advancedTab === tk ? "var(--accent)" : "var(--border-subtle)",
                          background: advancedTab === tk ? "var(--accent-soft)" : "var(--bg-input)",
                          color: advancedTab === tk ? "var(--accent)" : "var(--text-secondary)",
                        }}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                  <label className="inline-flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={cotEnabled}
                      onChange={(e) => setCotEnabled(e.target.checked)}
                    />
                    <span>启用导演思考推演 (&lt;think&gt;)</span>
                  </label>
                </div>

                {advancedTab === "rules" && (
                  <>
                    <ExpandableField
                      label="自定义 CSS 样式 (可选)"
                      value={customCss}
                      onChange={setCustomCss}
                      rows={1}
                      expandedRows={6}
                      mono
                      placeholder="可选自定义外观 CSS..."
                    />
                    <RuleEngineEditor
                      ruleEngine={ruleEngine}
                      onChange={setRuleEngine}
                      notify={notify}
                    />
                  </>
                )}
                {advancedTab === "setup" && (
                  <SetupDeckEditor
                    setupDeck={setupDeck}
                    onChange={setSetupDeck}
                    notify={notify}
                  />
                )}
                {advancedTab === "state" && (
                  <WorldStateMemoryEditor
                    initialState={initialState}
                    memoryPalace={memoryPalace}
                    quickReplies={quickReplies}
                    promptVariables={promptVariables}
                    onChange={(p) => {
                      if (p.initial_state !== undefined) setInitialState(p.initial_state);
                      if (p.memory_palace !== undefined) setMemoryPalace(p.memory_palace);
                      if (p.quick_replies !== undefined) setQuickReplies(p.quick_replies);
                      if (p.prompt_variables !== undefined) setPromptVariables(p.prompt_variables);
                    }}
                  />
                )}
                {advancedTab === "model" && (
                  <ModelAndSummaryEditor
                    useGlobalParams={useGlobalParams}
                    completionParams={completionParams}
                    autoSummarize={autoSummarize}
                    autoSummarizeRatio={autoSummarizeRatio}
                    summarizePrompt={summarizePrompt}
                    onChange={(p) => {
                      if (p.use_global_params !== undefined) setUseGlobalParams(p.use_global_params);
                      if (p.completion_params !== undefined) setCompletionParams(p.completion_params);
                      if (p.auto_summarize !== undefined) setAutoSummarize(p.auto_summarize);
                      if (p.auto_summarize_ratio !== undefined) setAutoSummarizeRatio(p.auto_summarize_ratio);
                      if (p.summarize_prompt !== undefined) setSummarizePrompt(p.summarize_prompt);
                    }}
                  />
                )}
              </div>
            )}
          </div>

          <div className="space-y-2 rounded-xl border p-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
            <div className="flex items-center justify-between">
              <span className="font-semibold">世界书词条 ({worldBook.length})</span>
              <button
                type="button"
                onClick={handleAddWb}
                className="inline-flex items-center gap-1 rounded-lg border px-2 py-1"
                style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
              >
                <Plus className="h-3 w-3" />
                新增词条
              </button>
            </div>
            {worldBook.length === 0 ? (
              <div style={{ color: "var(--text-muted)" }}>暂无世界书词条，可点击右上角新增。</div>
            ) : (
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {worldBook.map((wb, idx) => (
                  <div
                    key={wb.id || idx}
                    className="space-y-1.5 rounded-lg border p-2.5"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
                  >
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={wb.enabled !== false}
                        onChange={(e) =>
                          setWorldBook((prev) => prev.map((it, i) => (i === idx ? { ...it, enabled: e.target.checked } : it)))
                        }
                      />
                      <input
                        value={wb.name}
                        onChange={(e) =>
                          setWorldBook((prev) => prev.map((it, i) => (i === idx ? { ...it, name: e.target.value } : it)))
                        }
                        placeholder="词条名"
                        className="w-28 rounded border px-2 py-0.5 outline-none"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                      />
                      <input
                        value={(wb.keys || []).join(", ")}
                        onChange={(e) =>
                          setWorldBook((prev) =>
                            prev.map((it, i) =>
                              i === idx
                                ? {
                                    ...it,
                                    keys: e.target.value
                                      .split(/[,，]/)
                                      .map((s) => s.trim())
                                      .filter(Boolean),
                                  }
                                : it
                            )
                          )
                        }
                        placeholder="触发关键词（逗号分隔，空则仅常驻）"
                        className="flex-1 rounded border px-2 py-0.5 outline-none"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                      />
                      <label className="inline-flex items-center gap-1 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        <input
                          type="checkbox"
                          checked={Boolean(wb.constant)}
                          onChange={(e) =>
                            setWorldBook((prev) => prev.map((it, i) => (i === idx ? { ...it, constant: e.target.checked } : it)))
                          }
                        />
                        常驻
                      </label>
                      <button
                        type="button"
                        onClick={() => setWorldBook((prev) => prev.filter((_, i) => i !== idx))}
                        style={{ color: "var(--danger)" }}
                        title="删除词条"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <ExpandableField
                      compact
                      rows={2}
                      expandedRows={8}
                      modalTitle={`世界书词条 · ${wb.name || `#${idx + 1}`}`}
                      value={wb.content || ""}
                      onChange={(val) =>
                        setWorldBook((prev) => prev.map((it, i) => (i === idx ? { ...it, content: val } : it)))
                      }
                      placeholder="触发后注入的内容..."
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t px-3.5 sm:px-5 py-3 text-xs" style={{ borderColor: "var(--border-subtle)" }}>
          <div className="min-w-0 flex-1 text-[11px]" style={{ color: "var(--danger)" }}>
            {saveError || ""}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border px-3.5 py-1.5"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
            >
              取消
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? "保存中..." : "保存剧本"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

interface CharacterCardEditorModalProps {
  card: Partial<CharacterCard>;
  isNew?: boolean;
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

export function CharacterCardEditorModal({ card, isNew, onClose, onSaved }: CharacterCardEditorModalProps) {
  const [name, setName] = useState(card.name || "");
  const [tagsText, setTagsText] = useState((card.tags || []).join(", "));
  const [description, setDescription] = useState(card.description || "");
  const [personality, setPersonality] = useState(card.personality || "");
  const [scenario, setScenario] = useState(card.scenario || "");
  const [firstMes, setFirstMes] = useState(card.first_mes || "");
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    try {
      const tags = tagsText
        .split(/[,，]/)
        .map((s) => s.trim())
        .filter(Boolean);
      const body = {
        ...card,
        name: name.trim(),
        tags,
        description,
        personality,
        scenario,
        first_mes: firstMes,
      };
      if (isNew || !card.id) {
        delete body.id;
        await apiFetch("/api/character_cards", { method: "POST", body: JSON.stringify(body) });
      } else {
        await apiFetch(`/api/character_cards/${card.id}`, { method: "PUT", body: JSON.stringify(body) });
      }
      await onSaved();
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2.5 sm:p-4 backdrop-blur-sm">
      <form
        onSubmit={handleSubmit}
        className="flex max-h-[92dvh] w-full max-w-lg flex-col rounded-2xl border shadow-2xl"
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)" }}
      >
        <div
          className="flex items-center justify-between border-b px-3.5 sm:px-5 py-3 sm:py-3.5"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <h3 className="text-sm font-semibold">{isNew ? "新建角色卡" : `编辑角色卡 · ${card.name || ""}`}</h3>
          <button type="button" onClick={onClose} className="rounded p-1 hover:opacity-80" style={{ color: "var(--text-muted)" }}>
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-3.5 sm:p-5 text-xs">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>角色名称</span>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="输入角色名"
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>标签（逗号分隔）</span>
              <input
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                placeholder="骑士, 队友, 银发"
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              />
            </label>
          </div>

          <ExpandableField
            label="角色设定"
            value={description}
            onChange={setDescription}
            rows={4}
            expandedRows={12}
            placeholder="外貌、身份、能力、秘密与行动动机..."
          />

          <ExpandableField
            label="性格特征"
            value={personality}
            onChange={setPersonality}
            rows={2}
            expandedRows={8}
          />

          <ExpandableField
            label="所在背景 / 情景"
            value={scenario}
            onChange={setScenario}
            rows={2}
            expandedRows={8}
          />

          <ExpandableField
            label="开场白 / 典型台词"
            value={firstMes}
            onChange={setFirstMes}
            rows={2}
            expandedRows={8}
          />
        </div>

        <div className="flex justify-end gap-2 border-t px-3.5 sm:px-5 py-3 text-xs" style={{ borderColor: "var(--border-subtle)" }}>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border px-3.5 py-1.5"
            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
          >
            取消
          </button>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-1.5 font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? "保存中..." : "保存角色卡"}
          </button>
        </div>
      </form>
    </div>
  );
}
