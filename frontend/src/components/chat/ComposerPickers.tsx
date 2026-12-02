import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Film, FolderOpen, Save, Search, Sparkles, Trash2, Users, X } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";
import type { CharacterCard, ChatFull, GalleryItem } from "../../types/api";

export function GalleryPickerModal({
  onPickImage,
  onPickVideo,
  onClose,
}: {
  onPickImage: (url: string) => void;
  onPickVideo: (item: GalleryItem) => void;
  onClose: () => void;
}) {
  const { notify } = useAppStore();
  const [items, setItems] = useState<GalleryItem[]>([]);
  const [folders, setFolders] = useState<string[]>([]);
  const [activeFolder, setActiveFolder] = useState("全部");
  const [loading, setLoading] = useState(true);

  const loadGallery = useCallback(async () => {
    setLoading(true);
    try {
      const [gList, fRes] = await Promise.all([
        apiFetch<GalleryItem[]>("/api/gallery"),
        apiFetch<{ folders?: string[] }>("/api/gallery/folders").catch(() => ({ folders: [] })),
      ]);
      const list = Array.isArray(gList) ? gList : [];
      setItems(list);
      const fromItems = Array.from(new Set(list.map((i) => i.folder).filter(Boolean)));
      const merged = Array.from(new Set([...(fRes.folders || []), ...fromItems]));
      setFolders(merged);
    } catch (err: any) {
      notify(err?.message || "读取图库失败");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void loadGallery();
  }, [loadGallery]);

  const filtered = useMemo(
    () => (activeFolder === "全部" ? items : items.filter((i) => i.folder === activeFolder)),
    [items, activeFolder]
  );

  const removeItem = async (id: string, ev: React.MouseEvent) => {
    ev.stopPropagation();
    await apiFetch(`/api/gallery/${id}`, { method: "DELETE" });
    setItems((prev) => prev.filter((x) => x.id !== id));
    notify("已删除素材");
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 sm:p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[86vh] w-full max-w-3xl flex-col rounded-2xl border shadow-2xl"
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-center justify-between border-b px-4 py-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <FolderOpen className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span>素材图库</span>
            <span className="text-xs font-normal" style={{ color: "var(--text-muted)" }}>
              ({items.length})
            </span>
          </div>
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

        <div className="flex flex-wrap gap-1.5 border-b px-4 py-2 text-xs" style={{ borderColor: "var(--border-subtle)" }}>
          {["全部", ...folders].map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setActiveFolder(f)}
              className="rounded-lg border px-2.5 py-1 text-[11px]"
              style={{
                borderColor: activeFolder === f ? "var(--accent)" : "var(--border-subtle)",
                background: activeFolder === f ? "var(--accent-soft)" : "var(--bg-elevated)",
                color: activeFolder === f ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              {f}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <div className="py-12 text-center text-xs" style={{ color: "var(--text-muted)" }}>
              读取中...
            </div>
          ) : filtered.length === 0 ? (
            <div className="py-12 text-center text-xs" style={{ color: "var(--text-muted)" }}>
              图库暂无素材
            </div>
          ) : (
            <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 gap-2.5">
              {filtered.map((it) => (
                <div
                  key={it.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => {
                    if (it.media_type === "video") onPickVideo(it);
                    else onPickImage(it.url);
                    onClose();
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      if (it.media_type === "video") onPickVideo(it);
                      else onPickImage(it.url);
                      onClose();
                    }
                  }}
                  className="group relative aspect-square cursor-pointer overflow-hidden rounded-xl border transition hover:border-[var(--accent)]"
                  style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
                  title={it.filename}
                >
                  <img
                    src={it.thumb_url || it.url}
                    alt={it.filename}
                    className="h-full w-full object-cover"
                    loading="lazy"
                  />
                  {it.media_type === "video" && (
                    <span
                      className="absolute left-1.5 top-1.5 inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px]"
                      style={{ background: "rgba(0,0,0,0.68)", color: "#fff" }}
                    >
                      <Film className="h-3 w-3" />
                      视频
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={(ev) => void removeItem(it.id, ev)}
                    className="opacity-85 sm:opacity-0 sm:group-hover:opacity-100 absolute right-1.5 top-1.5 flex h-6 w-6 items-center justify-center rounded-full"
                    style={{ background: "rgba(0,0,0,0.68)", color: "#fff" }}
                    title="删除"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function CharCardPickerModal({
  cards,
  selected,
  onChange,
  onClose,
}: {
  cards: CharacterCard[];
  selected: CharacterCard[];
  onChange: (next: CharacterCard[]) => void;
  onClose: () => void;
}) {
  const [query, setQuery] = useState("");
  const selectedIds = new Set(selected.map((c) => c.id));

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return cards;
    return cards.filter(
      (c) =>
        (c.name || "").toLowerCase().includes(q) ||
        (c.description || "").toLowerCase().includes(q) ||
        (c.tags || []).some((t) => t.toLowerCase().includes(q))
    );
  }, [cards, query]);

  const toggle = (card: CharacterCard) => {
    if (selectedIds.has(card.id)) {
      onChange(selected.filter((x) => x.id !== card.id));
    } else {
      onChange([...selected, card]);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 sm:p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[85vh] w-full max-w-2xl flex-col rounded-2xl border shadow-2xl"
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-center justify-between border-b px-4 py-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Users className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span>附带角色卡</span>
          </div>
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

        <div className="border-b px-4 py-2.5" style={{ borderColor: "var(--border-subtle)" }}>
          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜索角色卡..."
              className="w-full rounded-xl border py-1.5 pl-8 pr-3 text-xs outline-none"
              style={{
                background: "var(--bg-input)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
              }}
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-xs" style={{ color: "var(--text-muted)" }}>
              暂无角色卡
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              {filtered.map((c) => {
                const active = selectedIds.has(c.id);
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => toggle(c)}
                    className="flex items-start gap-2.5 rounded-xl border p-2.5 text-left transition hover:brightness-110"
                    style={{
                      borderColor: active ? "var(--accent)" : "var(--border-subtle)",
                      background: active ? "var(--accent-soft)" : "var(--bg-elevated)",
                    }}
                  >
                    {c.avatar ? (
                      <img src={c.avatar} alt="" className="h-10 w-10 shrink-0 rounded-lg object-cover" />
                    ) : (
                      <div
                        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-sm font-semibold"
                        style={{ background: "var(--bg-input)", color: "var(--accent)" }}
                      >
                        {(c.name || "?")[0]}
                      </div>
                    )}
                    <div className="min-w-0 flex-1 space-y-0.5">
                      <div className="flex items-center justify-between gap-1 font-medium">
                        <span className="truncate">{c.name}</span>
                        {active && (
                          <span className="text-[10px] font-semibold" style={{ color: "var(--accent)" }}>
                            已选
                          </span>
                        )}
                      </div>
                      <div className="line-clamp-2 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        {c.description || c.personality || "无简介"}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div
          className="flex items-center justify-between border-t px-4 py-2.5 text-xs"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <span style={{ color: "var(--text-muted)" }}>已选 {selected.length} 张</span>
          <div className="flex items-center gap-2">
            {selected.length > 0 && (
              <button
                type="button"
                onClick={() => onChange([])}
                className="rounded-lg border px-3 py-1"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
              >
                清空
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg px-3.5 py-1 font-medium"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              确认
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function AuthorNoteModal({
  chat,
  onSaved,
  onClose,
}: {
  chat: ChatFull;
  onSaved: () => Promise<void>;
  onClose: () => void;
}) {
  const { notify } = useAppStore();
  const [content, setContent] = useState(chat.author_note?.content || "");
  const [depth, setDepth] = useState(chat.author_note?.depth ?? 1);
  const [enabled, setEnabled] = useState(chat.author_note?.enabled !== false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setContent(chat.author_note?.content || "");
    setDepth(chat.author_note?.depth ?? 1);
    setEnabled(chat.author_note?.enabled !== false);
  }, [chat.id, chat.author_note]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await apiFetch(`/api/chats/${chat.id}/author_note`, {
        method: "PUT",
        body: JSON.stringify({ content, depth, role: "system", enabled }),
      });
      await onSaved();
      notify("导演备注已生效");
      onClose();
    } catch (err: any) {
      notify(err?.message || "保存失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 sm:p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-2xl border shadow-2xl"
        style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-center justify-between border-b px-4 py-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sparkles className="h-4 w-4" style={{ color: "var(--accent)" }} />
            <span>导演备注</span>
          </div>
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

        <div className="p-4 space-y-3 text-xs">
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={4}
            placeholder="例如：接下来转为暴雨悬疑氛围，线索指向码头…"
            className="w-full rounded-xl border p-2.5 outline-none"
            style={{
              background: "var(--bg-input)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          />

          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
              />
              <span>启用</span>
            </label>
            <label className="inline-flex items-center gap-2" style={{ color: "var(--text-secondary)" }}>
              <span>插入深度: {depth}</span>
              <input
                type="range"
                min={0}
                max={6}
                value={depth}
                onChange={(e) => setDepth(Number(e.target.value))}
              />
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border px-3 py-1.5"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
            >
              取消
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSave()}
              className="inline-flex items-center gap-1 rounded-xl px-3.5 py-1.5 font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              <Save className="h-3.5 w-3.5" />
              应用
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
