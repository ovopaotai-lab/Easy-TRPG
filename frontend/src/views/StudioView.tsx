import React, { useEffect, useState } from "react";
import { Plus, Save, Sparkles, Trash2, Upload } from "lucide-react";
import { apiFetch } from "../api/client";
import { ExpandableField } from "../components/common/ExpandableField";
import { ModelAndSummaryEditor } from "../components/studio/ModelAndSummaryEditor";
import { RuleEngineEditor } from "../components/studio/RuleEngineEditor";
import { SetupDeckEditor } from "../components/studio/SetupDeckEditor";
import { WorldStateMemoryEditor } from "../components/studio/WorldStateMemoryEditor";
import { useAppStore } from "../stores/useAppStore";
import type { ProjectData, WorldbookEntry } from "../types/api";

export function StudioView() {
  const { projects, activeProjectId, lang, refreshProjectsAndExplore, selectProject, notify } = useAppStore();
  const isEn = lang === "en-US";
  const [subTab, setSubTab] = useState<"guided" | "editor" | "setup" | "state" | "worldbook" | "rules" | "model" | "presets">("guided");
  const [idea, setIdea] = useState("");
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);

  const currentProj = projects.find((p) => p.id === activeProjectId) || projects[0];
  const [draft, setDraft] = useState<ProjectData | null>(currentProj || null);

  useEffect(() => {
    if (currentProj) setDraft(JSON.parse(JSON.stringify(currentProj)));
  }, [activeProjectId, currentProj?.updated_at, projects.length]);

  const handleAiGenerate = async () => {
    if (!idea.trim()) return;
    setGenerating(true);
    try {
      const res = await apiFetch<any>("/api/ai/generate_game_card", {
        method: "POST",
        body: JSON.stringify({ idea }),
      });
      await apiFetch("/api/projects", { method: "POST", body: JSON.stringify(res.project) });
      await refreshProjectsAndExplore();
      await selectProject(res.project.id);
      setDraft(res.project);
      setSubTab("editor");
      notify(`已生成剧本「${res.project.name}」`);
    } catch (err: any) {
      notify(err?.message || "生成失败");
    } finally {
      setGenerating(false);
    }
  };

  const handleSaveDraft = async () => {
    if (!draft || saving) return;
    setSaving(true);
    try {
      const res = await apiFetch<any>("/api/projects", { method: "POST", body: JSON.stringify(draft) });
      await refreshProjectsAndExplore();
      setDraft(res.project);
      notify("剧本设置已保存");
    } catch (err: any) {
      notify(err?.message || "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handleImportSTPreset = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    const parsed = JSON.parse(text);
    const res = await apiFetch<any>("/api/presets/import_st", {
      method: "POST",
      body: JSON.stringify({ preset: parsed, name: file.name.replace(/\.json$/i, "") }),
    });
    const list = await apiFetch<any>("/api/presets");
    useAppStore.setState({ presets: list.presets || [] });
    notify(`已导入预设「${res.preset.name}」`);
  };

  const addWorldbookRow = () => {
    if (!draft) return;
    const next: WorldbookEntry = {
      id: `wb_${Date.now()}`,
      name: "新词条",
      group: "核心世界观",
      enabled: true,
      constant: false,
      keys: ["关键词"],
      match_type: "OR",
      key_region: 6,
      value_region: "System",
      sort: (draft.world_book?.length || 0) * 10 + 10,
      depth: 5,
      probability: 100,
      content: "",
    };
    setDraft({ ...draft, world_book: [...(draft.world_book || []), next] });
  };

  return (
    <div className="h-full overflow-y-auto p-3 sm:p-6">
      <div className="mx-auto max-w-4xl space-y-4 sm:space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ["guided", isEn ? "Quick Create" : "简易创作"],
                ["editor", isEn ? "Settings" : "高级设定"],
                ["setup", isEn ? "Setup Deck" : "开局页"],
                ["state", isEn ? "State & Memory" : "状态与记忆"],
                ["worldbook", isEn ? "Worldbook" : "世界书"],
                ["rules", isEn ? "Rules" : "跑团规则"],
                ["model", isEn ? "Model & Context" : "模型与压缩"],
                ["presets", isEn ? "Presets" : "预设导入"],
              ] as Array<[typeof subTab, string]>
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => setSubTab(k)}
                className="rounded-lg border px-2.5 sm:px-3 py-1.5 text-xs font-medium"
                style={{
                  borderColor: subTab === k ? "var(--accent)" : "var(--border-subtle)",
                  background: subTab === k ? "var(--accent-soft)" : "var(--bg-panel)",
                  color: subTab === k ? "var(--accent)" : "var(--text-secondary)",
                }}
              >
                {lbl}
              </button>
            ))}
          </div>

          {draft && subTab !== "guided" && (
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={draft.id}
                onChange={(e) => selectProject(e.target.value)}
                title={isEn ? "Switch editing game card" : "切换正在编辑的游戏卡"}
                className="max-w-[200px] rounded-lg border px-2.5 py-1.5 text-xs outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
              >
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={saving}
                onClick={handleSaveDraft}
                className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium disabled:opacity-50"
                style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
              >
                <Save className="h-3.5 w-3.5" />
                {saving ? (isEn ? "Saving..." : "保存中...") : isEn ? "Save Card" : "保存剧本"}
              </button>
            </div>
          )}
        </div>

        {subTab === "guided" && (
          <div className="rounded-2xl border p-3.5 sm:p-5 space-y-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Sparkles className="h-4 w-4" style={{ color: "var(--accent)" }} />
              {isEn ? "Generate a Full TRPG Card from One Sentence" : "一句话生成完整跑团剧本（含世界书与开场白）"}
            </div>
            <ExpandableField
              value={idea}
              onChange={setIdea}
              rows={4}
              expandedRows={10}
              modalTitle={isEn ? "Game Card Idea" : "剧本灵感描述"}
              placeholder={
                isEn
                  ? "e.g., 1935 misty harbor detective agency; protagonist is a retired coroner partnered with an opera apprentice..."
                  : "例如：1935年上海滩雨夜侦探社，主角是退伍法医，搭档是能看见死者残影的戏班花旦..."
              }
            />
            <button
              type="button"
              disabled={generating}
              onClick={handleAiGenerate}
              className="rounded-lg px-4 py-2 text-xs font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              {generating ? (isEn ? "Generating..." : "生成中...") : isEn ? "Generate with AI" : "AI 一键创作剧本"}
            </button>
          </div>
        )}

        {subTab === "editor" && draft && (
          <div className="rounded-2xl border p-3.5 sm:p-5 space-y-3 text-xs" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>剧本名称</span>
                <input
                  value={draft.name}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>分类</span>
                <input
                  value={draft.category}
                  onChange={(e) => setDraft({ ...draft, category: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>作者</span>
                <input
                  value={draft.author || ""}
                  onChange={(e) => setDraft({ ...draft, author: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
              <label className="space-y-1">
                <span style={{ color: "var(--text-secondary)" }}>简介页标签（逗号分隔）</span>
                <input
                  value={(draft.tags || []).join(", ")}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      tags: e.target.value.split(/[,，]/).map((t) => t.trim()).filter(Boolean),
                    })
                  }
                  className="w-full rounded-lg border px-3 py-2 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
              </label>
            </div>
            <ExpandableField
              label="剧本简介"
              value={draft.description || ""}
              onChange={(val) => setDraft({ ...draft, description: val })}
              rows={1}
              expandedRows={5}
            />
            <ExpandableField
              label="详细玩法特色 (简介页展开内容)"
              value={draft.detailed_description || ""}
              onChange={(val) => setDraft({ ...draft, detailed_description: val })}
              rows={3}
              expandedRows={10}
            />
            <label className="block space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>历史面板精简优化</span>
              <select
                value={draft.auto_optimize_history || "inherit"}
                onChange={(e) =>
                  setDraft({ ...draft, auto_optimize_history: e.target.value as "inherit" | "on" | "off" })
                }
                className="w-full rounded-lg border px-3 py-2 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <option value="inherit">跟随全局（游戏卡默认开启，仅保留历史正文与最新状态栏）</option>
                <option value="on">强制开启（剔除历史旧代码/旧状态栏）</option>
                <option value="off">关闭（保留全部历史代码与旧状态栏）</option>
              </select>
            </label>
            <ExpandableField
              label="系统提示词（静态前缀，自动享 KV 缓存）"
              value={draft.system_prompt}
              onChange={(val) => setDraft({ ...draft, system_prompt: val })}
              rows={10}
              expandedRows={16}
              mono
            />
            <ExpandableField
              label="后置指令 (Suffix)"
              value={draft.suffix}
              onChange={(val) => setDraft({ ...draft, suffix: val })}
              rows={3}
              expandedRows={8}
            />
            <div className="space-y-2 rounded-xl border p-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
              <div className="flex items-center justify-between">
                <span className="font-semibold">简介/开局推荐卡片 ({(draft.opening_greetings || []).length})</span>
                <button
                  type="button"
                  onClick={() =>
                    setDraft({
                      ...draft,
                      opening_greetings: [
                        ...(draft.opening_greetings || []),
                        { id: `og_${Date.now()}`, title: `开场方案 ${(draft.opening_greetings || []).length + 1}`, content: "" },
                      ],
                    })
                  }
                  className="inline-flex items-center gap-1 rounded-lg border px-2 py-1"
                  style={{ borderColor: "var(--border-strong)", color: "var(--accent)" }}
                >
                  <Plus className="h-3 w-3" />
                  新增开局卡片
                </button>
              </div>
              {(draft.opening_greetings || []).length === 0 ? (
                <div style={{ color: "var(--text-muted)" }}>暂无推荐开局卡片，可点击右上角新增。</div>
              ) : (
                <div className="space-y-2">
                  {(draft.opening_greetings || []).map((og, idx) => (
                    <div key={og.id || idx} className="space-y-1.5 rounded-lg border p-2.5" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
                      <div className="flex items-center gap-2">
                        <input
                          value={og.title}
                          onChange={(e) => {
                            const arr = [...(draft.opening_greetings || [])];
                            arr[idx] = { ...og, title: e.target.value };
                            setDraft({ ...draft, opening_greetings: arr });
                          }}
                          placeholder="卡片标题"
                          className="flex-1 rounded border px-2 py-0.5 font-medium outline-none"
                          style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                        />
                        <button
                          type="button"
                          onClick={() => {
                            const arr = (draft.opening_greetings || []).filter((_, i) => i !== idx);
                            setDraft({ ...draft, opening_greetings: arr });
                          }}
                        >
                          <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--danger)" }} />
                        </button>
                      </div>
                      <ExpandableField
                        compact
                        rows={2}
                        expandedRows={8}
                        modalTitle={`开局卡片 · ${og.title || `#${idx + 1}`}`}
                        value={og.content}
                        onChange={(val) => {
                          const arr = [...(draft.opening_greetings || [])];
                          arr[idx] = { ...og, content: val };
                          setDraft({ ...draft, opening_greetings: arr });
                        }}
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {subTab === "setup" && draft && (
          <SetupDeckEditor
            setupDeck={draft.setup_deck}
            onChange={(next) => setDraft({ ...draft, setup_deck: next })}
            notify={notify}
          />
        )}

        {subTab === "state" && draft && (
          <WorldStateMemoryEditor
            initialState={draft.initial_state}
            memoryPalace={draft.memory_palace}
            quickReplies={draft.quick_replies}
            promptVariables={draft.prompt_variables}
            onChange={(p) =>
              setDraft({
                ...draft,
                ...(p.initial_state !== undefined ? { initial_state: p.initial_state } : {}),
                ...(p.memory_palace !== undefined ? { memory_palace: p.memory_palace } : {}),
                ...(p.quick_replies !== undefined ? { quick_replies: p.quick_replies } : {}),
                ...(p.prompt_variables !== undefined ? { prompt_variables: p.prompt_variables } : {}),
              })
            }
          />
        )}

        {subTab === "worldbook" && draft && (
          <div className="space-y-3">
            <button
              type="button"
              onClick={addWorldbookRow}
              className="inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-xs"
              style={{ borderColor: "var(--border-strong)" }}
            >
              <Plus className="h-3.5 w-3.5" />
              新增世界书词条
            </button>
            {(draft.world_book || []).map((wb, idx) => (
              <div key={wb.id || idx} className="rounded-xl border p-3 sm:p-4 space-y-2 text-xs" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <input
                    value={wb.name}
                    onChange={(e) => {
                      const arr = [...draft.world_book];
                      arr[idx] = { ...wb, name: e.target.value };
                      setDraft({ ...draft, world_book: arr });
                    }}
                    className="min-w-[140px] flex-1 sm:flex-initial rounded border px-2.5 py-1 font-semibold outline-none"
                    style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                  <div className="flex items-center gap-3">
                    <label className="inline-flex items-center gap-1">
                      <input
                        type="checkbox"
                        checked={Boolean(wb.constant)}
                        onChange={(e) => {
                          const arr = [...draft.world_book];
                          arr[idx] = { ...wb, constant: e.target.checked };
                          setDraft({ ...draft, world_book: arr });
                        }}
                      />
                      常驻(KV前缀)
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        const arr = draft.world_book.filter((_, i) => i !== idx);
                        setDraft({ ...draft, world_book: arr });
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
                    </button>
                  </div>
                </div>
                {!wb.constant && (
                  <input
                    value={(wb.keys || []).join(", ")}
                    onChange={(e) => {
                      const arr = [...draft.world_book];
                      arr[idx] = { ...wb, keys: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) };
                      setDraft({ ...draft, world_book: arr });
                    }}
                    placeholder="触发关键词（逗号分隔）"
                    className="w-full rounded border px-2.5 py-1 outline-none"
                    style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                )}
                <ExpandableField
                  compact
                  rows={3}
                  expandedRows={10}
                  modalTitle={`世界书词条 · ${wb.name || `#${idx + 1}`}`}
                  value={wb.content}
                  onChange={(val) => {
                    const arr = [...draft.world_book];
                    arr[idx] = { ...wb, content: val };
                    setDraft({ ...draft, world_book: arr });
                  }}
                />
              </div>
            ))}
          </div>
        )}

        {subTab === "rules" && draft && (
          <div className="space-y-3 text-xs">
            <div className="rounded-2xl border p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
              <label className="flex items-center gap-2">
                <span style={{ color: "var(--text-secondary)" }}>检定骰子规则体系</span>
                <select
                  value={draft.ruleset || "d20"}
                  onChange={(e) => setDraft({ ...draft, ruleset: e.target.value as any })}
                  className="rounded-lg border px-2.5 py-1.5"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <option value="d20">D20 (标准奇幻 / 仙侠)</option>
                  <option value="d100">CoC D100 (克苏鲁 / 悬疑)</option>
                  <option value="2d6">PbtA 2D6 (赛博 / 强叙事代价)</option>
                  <option value="narrative">纯叙事（或使用下方自定义公式引擎）</option>
                </select>
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={Boolean(draft.cot_enabled)}
                  onChange={(e) => setDraft({ ...draft, cot_enabled: e.target.checked })}
                />
                启用导演思考推演 (&lt;think&gt;)
              </label>
            </div>
            <RuleEngineEditor
              ruleEngine={draft.rule_engine}
              onChange={(next) => setDraft({ ...draft, rule_engine: next })}
              notify={notify}
            />
          </div>
        )}

        {subTab === "model" && draft && (
          <ModelAndSummaryEditor
            useGlobalParams={draft.use_global_params !== false}
            completionParams={draft.completion_params || {}}
            autoSummarize={draft.auto_summarize !== false}
            autoSummarizeRatio={draft.auto_summarize_ratio ?? 0}
            summarizePrompt={draft.summarize_prompt || ""}
            onChange={(p) =>
              setDraft({
                ...draft,
                ...(p.use_global_params !== undefined ? { use_global_params: p.use_global_params } : {}),
                ...(p.completion_params !== undefined
                  ? { completion_params: p.completion_params, max_context_turns: p.completion_params.context ?? draft.max_context_turns }
                  : {}),
                ...(p.auto_summarize !== undefined ? { auto_summarize: p.auto_summarize } : {}),
                ...(p.auto_summarize_ratio !== undefined ? { auto_summarize_ratio: p.auto_summarize_ratio } : {}),
                ...(p.summarize_prompt !== undefined ? { summarize_prompt: p.summarize_prompt } : {}),
              })
            }
          />
        )}

        {subTab === "presets" && (
          <div className="rounded-2xl border p-3.5 sm:p-5 space-y-3 text-xs" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">导入 SillyTavern Chat Completion 预设 (JSON)</span>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-3 py-1.5" style={{ borderColor: "var(--border-strong)" }}>
                <Upload className="h-3.5 w-3.5" />
                选择 JSON 文件
                <input type="file" accept=".json" className="hidden" onChange={handleImportSTPreset} />
              </label>
            </div>
            <div className="space-y-2">
              {useAppStore.getState().presets.map((pr) => (
                <div key={pr.id} className="flex items-center justify-between rounded-lg border px-3 py-2" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}>
                  <span>{pr.name}</span>
                  <span style={{ color: "var(--text-muted)" }}>{pr.source || "builtin"}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
