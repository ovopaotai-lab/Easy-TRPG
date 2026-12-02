import React, { useEffect, useState } from "react";
import { Check, ChevronDown, ChevronUp, Download, Image as ImageIcon, Pencil, Play, Plus, Trash2, Upload, User } from "lucide-react";
import { apiFetch } from "../api/client";
import { CharacterCardEditorModal, ProjectEditorModal } from "../components/library/LibraryEditors";
import { t } from "../i18n";
import { useAppStore } from "../stores/useAppStore";
import type { CharacterCard, ProjectData } from "../types/api";

const CORE_DEFAULT_PROJECT_IDS = new Set(["proj_fast_trpg", "proj_default", "proj_free_chat"]);

export function LibraryView() {
  const {
    exploreApps,
    projects,
    cards,
    experienceMode,
    lang,
    installExploreCampaign,
    selectProject,
    refreshProjectsAndExplore,
    setTab,
    notify,
  } = useAppStore();

  const [subTab, setSubTab] = useState<"featured" | "mine" | "cards" | "gallery">("featured");
  const [editMode, setEditMode] = useState(false);
  const [editingProject, setEditingProject] = useState<{ data: Partial<ProjectData>; isNew?: boolean } | null>(null);
  const [editingCard, setEditingCard] = useState<{ data: Partial<CharacterCard>; isNew?: boolean } | null>(null);
  const [gallery, setGallery] = useState<any[]>([]);
  const [expandedDetailIds, setExpandedDetailIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (experienceMode === "simple") {
      if (subTab !== "featured" && subTab !== "mine") {
        setSubTab("featured");
      }
      setEditMode(false);
    }
  }, [experienceMode, subTab]);

  const reloadCards = async () => {
    const list = await apiFetch<CharacterCard[]>("/api/character_cards");
    useAppStore.setState({ cards: list });
  };

  const handleDeleteProject = async (projectId: string, projectName: string) => {
    if (!window.confirm(`确定删除剧本「${projectName}」？该操作不可恢复。`)) return;
    await apiFetch(`/api/projects/${projectId}`, { method: "DELETE" });
    await refreshProjectsAndExplore();
    notify(`已删除剧本「${projectName}」`);
  };

  const handleDeleteCard = async (cardId: string, cardName: string) => {
    if (!window.confirm(`确定删除角色卡「${cardName}」？`)) return;
    await apiFetch(`/api/character_cards/${cardId}`, { method: "DELETE" });
    await reloadCards();
    notify(`已删除角色卡「${cardName}」`);
  };

  const loadGallery = async () => {
    const items = await apiFetch<any[]>("/api/gallery");
    setGallery(items || []);
  };

  const handleImportGameCard = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await apiFetch<any>("/api/projects/import_card", { method: "POST", body: fd });
    await refreshProjectsAndExplore();
    notify(`已导入剧本「${res.project.name}」`);
  };

  const handleImportCharCard = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const res = await apiFetch<any>("/api/character_cards/import", { method: "POST", body: fd });
    const list = await apiFetch<any[]>("/api/character_cards");
    useAppStore.setState({ cards: list });
    notify(`已导入角色卡「${res.card.name}」`);
  };

  return (
    <div className="h-full overflow-y-auto p-3 sm:p-6">
      <div className="mx-auto max-w-5xl space-y-4 sm:space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2.5 sm:gap-3">
          <div className="flex flex-wrap gap-1.5">
            {(
              experienceMode === "pro"
                ? [
                    ["featured", t(lang, "lib.featured")],
                    ["mine", t(lang, "lib.mine")],
                    ["cards", t(lang, "lib.cards")],
                    ["gallery", t(lang, "lib.gallery")],
                  ]
                : [
                    ["featured", t(lang, "lib.featured")],
                    ["mine", t(lang, "lib.mine")],
                  ]
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                onClick={() => {
                  const nextTab = k as typeof subTab;
                  setSubTab(nextTab);
                  if (nextTab === "gallery") loadGallery();
                }}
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

          {experienceMode === "pro" ? (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {editMode && (subTab === "mine" || subTab === "featured") && (
                <button
                  type="button"
                  onClick={() => setEditingProject({ data: { name: "", category: lang === "en-US" ? "TRPG" : "跑团", ruleset: "d20" }, isNew: true })}
                  className="inline-flex items-center gap-1 rounded-lg px-2.5 sm:px-3 py-1.5 font-medium"
                  style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  {t(lang, "lib.newCard")}
                </button>
              )}
              {editMode && subTab === "cards" && (
                <button
                  type="button"
                  onClick={() => setEditingCard({ data: { name: "", description: "", tags: [] }, isNew: true })}
                  className="inline-flex items-center gap-1 rounded-lg px-2.5 sm:px-3 py-1.5 font-medium"
                  style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                >
                  <Plus className="h-3.5 w-3.5" />
                  {t(lang, "lib.newChar")}
                </button>
              )}
              <button
                type="button"
                onClick={() => setEditMode((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 sm:px-3 py-1.5 font-medium transition"
                style={{
                  borderColor: editMode ? "var(--accent)" : "var(--border-strong)",
                  background: editMode ? "var(--accent-soft)" : "var(--bg-panel)",
                  color: editMode ? "var(--accent)" : "var(--text-primary)",
                }}
              >
                {editMode ? <Check className="h-3.5 w-3.5" /> : <Pencil className="h-3.5 w-3.5" />}
                {editMode ? t(lang, "lib.exitEdit") : t(lang, "lib.editMode")}
              </button>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 sm:px-3 py-1.5" style={{ borderColor: "var(--border-strong)" }}>
                <Upload className="h-3.5 w-3.5" />
                <span>{t(lang, "lib.importCard")}<span className="hidden sm:inline"> (PNG/JSON)</span></span>
                <input type="file" accept=".png,.json" className="hidden" onChange={subTab === "cards" ? handleImportCharCard : handleImportGameCard} />
              </label>
            </div>
          ) : (
            <span className="hidden sm:inline text-[11px]" style={{ color: "var(--text-muted)" }}>
              {t(lang, "lib.simpleHint")}
            </span>
          )}
        </div>

        {subTab === "featured" && (
          <div className="grid grid-cols-1 gap-3 sm:gap-4 md:grid-cols-2">
            {exploreApps.map((app) => {
              const savedCopy = projects.find((p) => p.id === app.id);
              const displayApp = savedCopy || app;
              return (
                <div
                  key={app.id}
                  className="flex flex-col justify-between rounded-2xl border p-3 sm:p-4 transition"
                  style={{
                    borderColor: editMode ? "var(--accent)" : "var(--border-subtle)",
                    background: "var(--bg-panel)",
                  }}
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2.5">
                      <div className="flex items-center gap-2.5 min-w-0">
                        {displayApp.icon && (displayApp.icon.startsWith("/") || displayApp.icon.startsWith("http")) && (
                          <img
                            src={displayApp.icon}
                            alt={displayApp.name}
                            className="h-12 w-16 shrink-0 rounded-lg border object-cover"
                            style={{ borderColor: "var(--border-subtle)" }}
                          />
                        )}
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <h3 className="text-base font-semibold truncate">{displayApp.name}</h3>
                            {experienceMode === "pro" && (
                              <span
                                className="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium"
                                style={{
                                  background: savedCopy ? "var(--success-soft)" : "var(--bg-elevated)",
                                  color: savedCopy ? "var(--success)" : "var(--text-muted)",
                                }}
                              >
                                {savedCopy ? "已安装" : "预设"}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                      <span className="shrink-0 rounded-full px-2.5 py-0.5 text-[11px]" style={{ background: "var(--accent-soft)", color: "var(--accent)" }}>
                        {displayApp.category} · {displayApp.ruleset === "narrative" ? "自由推演" : displayApp.ruleset?.toUpperCase() || "D20"}
                      </span>
                    </div>
                    <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {displayApp.description}
                    </p>
                    {displayApp.detailed_description?.trim() && (
                      <div className="space-y-1.5">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedDetailIds((prev) => ({
                              ...prev,
                              [app.id]: !prev[app.id],
                            }))
                          }
                          className="inline-flex items-center gap-1 text-[11px] font-medium hover:opacity-80"
                          style={{ color: "var(--accent)" }}
                        >
                          <span>{expandedDetailIds[app.id] ? t(lang, "lib.hideDetails") : t(lang, "lib.details")}</span>
                          {expandedDetailIds[app.id] ? (
                            <ChevronUp className="h-3 w-3" />
                          ) : (
                            <ChevronDown className="h-3 w-3" />
                          )}
                        </button>
                        {expandedDetailIds[app.id] && (
                          <div
                            className="rounded-xl border px-3 py-2 text-[11px] leading-relaxed space-y-1"
                            style={{
                              borderColor: "var(--border-subtle)",
                              background: "var(--bg-elevated)",
                              color: "var(--text-secondary)",
                            }}
                          >
                            {displayApp.detailed_description
                              .split(/\r?\n/)
                              .map((raw) => raw.trim())
                              .filter((line) => line && !line.startsWith("###"))
                              .map((line, idx) => {
                                const cleaned = line.replace(/^[-•]\s*/, "");
                                const m = cleaned.match(/^\*\*(.+?)\*\*[：:]\s*(.*)$/);
                                if (m) {
                                  return (
                                    <div key={idx}>
                                      <strong style={{ color: "var(--text-primary)" }}>{m[1]}：</strong>
                                      <span>{m[2]}</span>
                                    </div>
                                  );
                                }
                                return <div key={idx}>{cleaned.replace(/\*\*/g, "")}</div>;
                              })}
                          </div>
                        )}
                      </div>
                    )}
                    <div className="flex flex-wrap gap-1 pt-1">
                      {displayApp.tags?.map((tg) => (
                        <span key={tg} className="rounded px-2 py-0.5 text-[10px]" style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}>
                          {tg}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div
                    className={`mt-4 flex flex-wrap items-center gap-2 border-t pt-3 text-xs ${
                      experienceMode === "pro" ? "justify-between" : "justify-end"
                    }`}
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    {experienceMode === "pro" && (
                      <span style={{ color: "var(--text-muted)" }}>
                        {lang === "en-US"
                          ? `Lorebook ${displayApp.world_book?.length || 0} · Chars ${app.bundled_cards?.length || 0}`
                          : `世界书 ${displayApp.world_book?.length || 0} 条 · 角色卡 ${app.bundled_cards?.length || 0} 张`}
                      </span>
                    )}
                    <div className="flex items-center gap-1.5">
                      {editMode && (
                        <>
                          <button
                            type="button"
                            onClick={() => setEditingProject({ data: displayApp })}
                            className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 font-medium"
                            style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
                          >
                            <Pencil className="h-3 w-3" />
                            {t(lang, "common.edit")}
                          </button>
                          {savedCopy && (
                            <button
                              type="button"
                              onClick={() => handleDeleteProject(savedCopy.id, savedCopy.name)}
                              className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 font-medium"
                              style={{ borderColor: "var(--danger)", color: "var(--danger)" }}
                            >
                              <Trash2 className="h-3 w-3" />
                              {t(lang, "common.delete")}
                            </button>
                          )}
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => installExploreCampaign(app.id)}
                        className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 font-medium"
                        style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                      >
                        <Play className="h-3.5 w-3.5" />
                        {t(lang, "lib.startPlay")}
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {subTab === "mine" && (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {projects.map((p) => {
              const isCore = CORE_DEFAULT_PROJECT_IDS.has(p.id);
              return (
                <div
                  key={p.id}
                  className="flex flex-col justify-between rounded-xl border p-3 sm:p-4 transition"
                  style={{
                    borderColor: editMode ? "var(--accent)" : "var(--border-subtle)",
                    background: "var(--bg-panel)",
                  }}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold truncate">{p.name}</span>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {editMode && isCore && (
                          <span className="rounded px-1.5 py-0.5 text-[10px]" style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}>
                            {t(lang, "lib.builtin")}
                          </span>
                        )}
                        <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          {p.category}
                        </span>
                      </div>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs" style={{ color: "var(--text-secondary)" }}>
                      {p.description || t(lang, "lib.customCardDesc")}
                    </p>
                  </div>
                  <div className="mt-4 flex flex-wrap items-center gap-1.5 text-[11px]">
                    <button
                      type="button"
                      onClick={async () => {
                        await selectProject(p.id);
                        setTab("play");
                      }}
                      className="rounded-lg px-2.5 py-1 font-medium"
                      style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                    >
                      {experienceMode === "simple" ? t(lang, "lib.startPlay") : t(lang, "lib.play")}
                    </button>
                    {experienceMode === "pro" && editMode ? (
                      <>
                        <button
                          type="button"
                          onClick={() => setEditingProject({ data: p })}
                          className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium"
                          style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
                        >
                          <Pencil className="h-3 w-3" />
                          {t(lang, "common.edit")}
                        </button>
                        {!isCore && (
                          <button
                            type="button"
                            onClick={() => handleDeleteProject(p.id, p.name)}
                            className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium"
                            style={{ borderColor: "var(--danger)", color: "var(--danger)" }}
                          >
                            <Trash2 className="h-3 w-3" />
                            {t(lang, "common.delete")}
                          </button>
                        )}
                      </>
                    ) : experienceMode === "pro" ? (
                      <>
                        <a
                          href={`/api/projects/${p.id}/export_card?format=png`}
                          className="inline-flex items-center gap-1 rounded-lg border px-2 py-1"
                          style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                        >
                          <Download className="h-3 w-3" />
                          PNG
                        </a>
                        <a
                          href={`/api/projects/${p.id}/export_card?format=json`}
                          className="inline-flex items-center gap-1 rounded-lg border px-2 py-1"
                          style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                        >
                          JSON
                        </a>
                      </>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {subTab === "cards" && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-3">
            {cards.map((c) => (
              <div
                key={c.id}
                className="flex flex-col justify-between rounded-xl border p-3 sm:p-4 space-y-2 transition"
                style={{
                  borderColor: editMode ? "var(--accent)" : "var(--border-subtle)",
                  background: "var(--bg-panel)",
                }}
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold truncate">
                      <User className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                      <span className="truncate">{c.name}</span>
                    </span>
                  </div>
                  <p className="line-clamp-3 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {c.description || c.personality || t(lang, "lib.emptyDesc")}
                  </p>
                </div>
                {editMode && (
                  <div className="flex items-center gap-1.5 border-t pt-2.5 text-[11px]" style={{ borderColor: "var(--border-subtle)" }}>
                    <button
                      type="button"
                      onClick={() => setEditingCard({ data: c })}
                      className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium"
                      style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
                    >
                      <Pencil className="h-3 w-3" />
                      {t(lang, "common.edit")}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteCard(c.id, c.name)}
                      className="inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-medium"
                      style={{ borderColor: "var(--danger)", color: "var(--danger)" }}
                    >
                      <Trash2 className="h-3 w-3" />
                      {t(lang, "common.delete")}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {subTab === "gallery" && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-5">
            {gallery.length === 0 ? (
              <div className="col-span-full py-12 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                <ImageIcon className="mx-auto mb-2 h-6 w-6 opacity-50" />
                {t(lang, "lib.emptyGallery")}
              </div>
            ) : (
              gallery.map((g) => (
                <div key={g.id} className="overflow-hidden rounded-xl border" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
                  {g.media_type === "video" || String(g.id).startsWith("vid_") ? (
                    <video
                      src={g.url}
                      poster={g.thumb_url}
                      controls
                      muted
                      preload="metadata"
                      className="h-32 w-full bg-black object-cover"
                    />
                  ) : (
                    <img src={g.thumb_url || g.url} alt={g.filename} className="h-32 w-full object-cover" />
                  )}
                  <div className="flex items-center justify-between px-2 py-1 text-[10px]" style={{ color: "var(--text-secondary)" }}>
                    <span className="truncate">{g.filename}</span>
                    <button
                      type="button"
                      onClick={async () => {
                        await apiFetch(`/api/gallery/${g.id}`, { method: "DELETE" });
                        loadGallery();
                      }}
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {editingProject && (
        <ProjectEditorModal
          project={editingProject.data}
          isNew={editingProject.isNew}
          onClose={() => setEditingProject(null)}
          onSaved={async (saved) => {
            await refreshProjectsAndExplore();
            notify(`已保存剧本「${saved.name}」`);
          }}
        />
      )}

      {editingCard && (
        <CharacterCardEditorModal
          card={editingCard.data}
          isNew={editingCard.isNew}
          onClose={() => setEditingCard(null)}
          onSaved={async () => {
            await reloadCards();
            notify("角色卡已保存");
          }}
        />
      )}
    </div>
  );
}
