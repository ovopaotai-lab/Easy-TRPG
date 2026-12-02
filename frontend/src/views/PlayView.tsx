import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Copy,
  CornerDownLeft,
  Dices,
  Download,
  Film,
  GitBranch,
  Maximize2,
  Menu,
  Minimize2,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRight,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Sliders,
  Square,
  Terminal,
  Trash2,
  Upload,
  Users,
  X,
  Zap,
} from "lucide-react";
import { apiFetch } from "../api/client";
import { t } from "../i18n";
import { useAppStore } from "../stores/useAppStore";
import type { ActionChoice, CharacterCard, ChatMessage, GalleryItem } from "../types/api";
import { extractVideoFramesAndPoster } from "../utils/videoFrames";
import { IncrementalMarkdown } from "../components/common/IncrementalMarkdown";
import { ComposerPlusMenu } from "../components/chat/ComposerPlusMenu";
import { AuthorNoteModal, CharCardPickerModal, GalleryPickerModal } from "../components/chat/ComposerPickers";
import { DiagnosisCard } from "../components/chat/DiagnosisCard";
import { InspectorDrawer, type InspectorTab } from "../components/chat/InspectorDrawer";
import { InteractiveSetupDeck } from "../components/chat/InteractiveSetupDeck";
import { PromptLogModal } from "../components/chat/PromptLogModal";
import { SummaryModal } from "../components/chat/SummaryModal";

function cleanDisplayTitle(raw?: string): string {
  if (!raw) return "";
  return raw
    .replace(/^[*_#`\s]+/, "")
    .replace(/[*_`\s]+$/, "")
    .trim();
}

function isMetaChoice(text: string): boolean {
  const tStr = text.replace(/^[【\[\s*]+/, "").trim();
  return (
    /^(?:自定义行动|自由行动|自由输入|Custom Action|Free Action)/i.test(tStr) ||
    /你可以无视以上建议|自行输入任何指令|ignore the suggestions above|enter your own action/i.test(tStr)
  );
}

function parseChoiceCard(ch: ActionChoice): { title: string; detail: string } {
  let clean = (ch.text || "")
    .replace(/\*\*/g, "")
    .replace(/[【\[]\s*🎲\s*[^】\]]+[】\]]/g, "")
    .trim();
  const bracketMatch = clean.match(/^【([^】]{2,16})】\s*(.+)$/);
  if (bracketMatch) {
    return { title: bracketMatch[1].trim(), detail: bracketMatch[2].trim() };
  }
  const colonMatch = clean.match(/^([^：:，。；\s]{2,14})[：:]\s*(.+)$/);
  if (colonMatch) {
    return { title: colonMatch[1].trim(), detail: colonMatch[2].trim() };
  }
  return { title: "", detail: clean };
}

function extractChoicesFromText(txt: string): ActionChoice[] {
  const clean = (txt || "").replace(/<think(?:ing)?>[\s\S]*?<\/think(?:ing)?>/gi, "");
  const lines = clean.split("\n");
  const out: ActionChoice[] = [];
  for (let i = lines.length - 1; i >= 0; i--) {
    const ln = lines[i].trim();
    const m = lines[i].match(/^\s*([1-9])[\.、．\)]\s+(.+)$/);
    if (m) {
      const raw = m[2].trim();
      if (!isMetaChoice(raw)) {
        const dm = raw.match(/[【\[]\s*🎲\s*([^】\]]+)[】\]]/);
        out.push({ index: Number(m[1]), text: raw, dice_skill: dm ? dm[1].trim() : "" });
      }
    } else if (out.length === 0) {
      if (!ln || /^<\/details>$/i.test(ln) || isMetaChoice(ln) || /^自动行动/.test(ln)) continue;
      break;
    } else if (ln && !/你打算怎么做|接下来|可选行动|行动建议|what do you do|recommended actions|your next move/i.test(ln)) {
      break;
    }
  }
  return out.reverse();
}

function getMessageChoices(msg: ChatMessage): ActionChoice[] {
  const raw = msg.suggested_questions?.length
    ? msg.suggested_questions
    : extractChoicesFromText(msg.content);
  return raw.filter((c) => !isMetaChoice(c.text));
}

export function PlayView() {
  const {
    projects,
    advancedScenarios,
    activeProjectId,
    chats,
    activeChat,
    cards,
    settings,
    localModels,
    remoteModels,
    streamingByChat,
    lastCacheHitTokens,
    engineDiagnosis,
    engineDiagnosisChatId,
    experienceMode,
    lang,
    selectProject,
    selectChat,
    refreshChats,
    refreshProjectsAndExplore,
    createNewChat,
    launchAdvancedScenario,
    sendMessage,
    stopGeneration,
    triggerSwipeGenerate,
    switchSwipe,
    setExperienceMode,
    openOnboarding,
    notify,
  } = useAppStore();

  const [input, setInput] = useState("");
  const [searchQ, setSearchQ] = useState("");
  const [searchHits, setSearchHits] = useState<any[]>([]);
  const [showInspector, setShowInspector] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 && experienceMode === "pro" : false
  );
  const [inspectorRequestedTab, setInspectorRequestedTab] = useState<InspectorTab | null>(null);
  const [headerMenuOpen, setHeaderMenuOpen] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [showLeftSidebar, setShowLeftSidebar] = useState<boolean>(() => {
    try {
      return typeof window !== "undefined" ? window.localStorage.getItem("easy_trpg_left_sidebar") !== "0" : true;
    } catch {
      return true;
    }
  });
  const toggleLeftSidebar = () => {
    setShowLeftSidebar((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("easy_trpg_left_sidebar", next ? "1" : "0");
      } catch {
        // ignore storage failures
      }
      return next;
    });
  };
  const [selectedImgs, setSelectedImgs] = useState<string[]>([]);
  const [selectedVideos, setSelectedVideos] = useState<
    Array<{
      id: string;
      url: string;
      poster: string;
      filename: string;
      durationSec: number;
      frameCount: number;
      frames: string[];
      hasAudio?: boolean;
      audioTranscript?: string;
      compressed?: boolean;
    }>
  >([]);
  const [uploadingVideo, setUploadingVideo] = useState(false);
  const [editingMsgId, setEditingMsgId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const [choicesCollapsed, setChoicesCollapsed] = useState(false);
  const [rerollingChoices, setRerollingChoices] = useState(false);
  const [expandedScenarioIds, setExpandedScenarioIds] = useState<Record<string, boolean>>({});
  const [composerExpanded, setComposerExpanded] = useState(false);
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [selectedCards, setSelectedCards] = useState<CharacterCard[]>([]);
  const [cotEnabled, setCotEnabled] = useState<boolean>(true);
  const [activeModal, setActiveModal] = useState<null | "promptLog" | "summary" | "gallery" | "cards" | "authorNote">(null);
  const [summarizing, setSummarizing] = useState(false);

  const scrollRef = useRef<HTMLDivElement>(null);
  const lastScrolledChatIdRef = useRef<string | null>(null);
  const pendingUserScrollRef = useRef<boolean>(false);
  const wasStreamingRef = useRef<boolean>(false);
  const suppressScrollAdjustRef = useRef<boolean>(false);
  const userInteractedScrollRef = useRef<boolean>(false);
  const lastKnownScrollTopRef = useRef<number>(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const imgInputRef = useRef<HTMLInputElement>(null);
  const vidInputRef = useRef<HTMLInputElement>(null);
  const importChatInputRef = useRef<HTMLInputElement>(null);
  const headerMenuRef = useRef<HTMLDivElement>(null);
  const activeProj = projects.find((p) => p.id === activeProjectId);
  const activeChatId = activeChat?.id || null;
  const activeStream = activeChatId ? streamingByChat[activeChatId] : undefined;
  const isStreaming = Boolean(activeStream);
  const streamingReplaceMsgId = activeStream?.replaceMsgId ?? null;
  const streamingText = activeStream?.text ?? "";
  const streamingStatus = activeStream?.status ?? "";
  const liveAutoDiceRoll = activeStream?.liveAutoDiceRoll ?? null;
  const isStreamingRef = useRef<boolean>(false);
  isStreamingRef.current = isStreaming;
  const wasStreamingChatIdRef = useRef<string | null>(null);
  const hasAnyModel = Boolean(settings?.model || localModels.length > 0 || remoteModels.length > 0 || settings?.has_api_key);
  const chatParamEntries = useMemo(
    () =>
      Object.entries(activeChat?.chat_params || {}).filter(
        ([, v]) => v !== null && v !== undefined && v !== ""
      ),
    [activeChat?.chat_params]
  );

  useEffect(() => {
    setCotEnabled(activeProj?.cot_enabled ?? true);
  }, [activeProjectId, activeProj?.cot_enabled]);

  useEffect(() => {
    if (experienceMode === "simple") {
      setShowInspector(false);
      setPlusMenuOpen(false);
      setHeaderMenuOpen(false);
      setComposerExpanded(false);
      setSearchQ("");
      setSearchHits([]);
      setActiveModal((cur) => (cur && cur !== "gallery" ? null : cur));
    } else if (typeof window !== "undefined" && window.innerWidth >= 1024) {
      setShowInspector(true);
    }
  }, [experienceMode]);

  useEffect(() => {
    if (!headerMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (headerMenuRef.current && target && !headerMenuRef.current.contains(target)) {
        setHeaderMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setHeaderMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [headerMenuOpen]);

  const displayMessages: ChatMessage[] = useMemo(() => {
    const base = activeChat?.messages ? [...activeChat.messages] : [];
    if (isStreaming) {
      if (streamingReplaceMsgId) {
        const idx = base.findIndex((m) => m.id === streamingReplaceMsgId);
        if (idx >= 0) {
          base[idx] = {
            ...base[idx],
            id: "streaming_live",
            role: "assistant",
            content: streamingText || "",
          };
          return base;
        }
      }
      base.push({
        id: "streaming_live",
        role: "assistant",
        content: streamingText || "",
      });
    }
    return base;
  }, [activeChat?.messages, isStreaming, streamingReplaceMsgId, streamingText]);

  const virtualizer = useVirtualizer({
    count: displayMessages.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => 220,
    overscan: 6,
  });

  virtualizer.shouldAdjustScrollPositionOnItemSizeChange = (item, _delta, instance) => {
    if (suppressScrollAdjustRef.current || isStreamingRef.current) return false;
    const scrollOffset = instance.scrollOffset ?? scrollRef.current?.scrollTop ?? 0;
    return item.start + item.size <= scrollOffset && instance.scrollDirection !== "backward";
  };

  const lastMsg = !isStreaming && activeChat?.messages?.length
    ? activeChat.messages[activeChat.messages.length - 1]
    : null;

  const latestAsstId = lastMsg && lastMsg.role === "assistant" ? lastMsg.id : null;

  const latestHudRoll = useMemo(() => {
    if (isStreaming) {
      return liveAutoDiceRoll;
    }
    if (liveAutoDiceRoll) {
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
  }, [activeChat?.id, activeChat?.messages, isStreaming, liveAutoDiceRoll]);

  useEffect(() => {
    const chatId = activeChat?.id || null;
    if (!chatId) {
      lastScrolledChatIdRef.current = null;
      return;
    }
    if (lastScrolledChatIdRef.current !== chatId) {
      lastScrolledChatIdRef.current = chatId;
      suppressScrollAdjustRef.current = false;
      userInteractedScrollRef.current = false;
      lastKnownScrollTopRef.current = 0;
      if (scrollRef.current) {
        pendingUserScrollRef.current = false;
        let stopTimer: number | undefined;
        const raf = requestAnimationFrame(() => {
          if (displayMessages.length > 0) {
            virtualizer.scrollToIndex(displayMessages.length - 1, { align: "end" });
            stopTimer = window.setTimeout(() => {
              virtualizer.cancelScroll();
              if (scrollRef.current) {
                lastKnownScrollTopRef.current = scrollRef.current.scrollTop;
              }
            }, 600);
          } else if (scrollRef.current) {
            scrollRef.current.scrollTop = 0;
            lastKnownScrollTopRef.current = 0;
          }
        });
        return () => {
          cancelAnimationFrame(raf);
          if (stopTimer !== undefined) window.clearTimeout(stopTimer);
        };
      }
    }
  }, [activeChat?.id, displayMessages.length, virtualizer]);

  useEffect(() => {
    if (pendingUserScrollRef.current && displayMessages.length > 0 && scrollRef.current) {
      pendingUserScrollRef.current = false;
      virtualizer.cancelScroll();
      const raf = requestAnimationFrame(() => {
        const el = scrollRef.current;
        if (!el) return;
        if (displayMessages.length <= 2) {
          el.scrollTop = 0;
          lastKnownScrollTopRef.current = 0;
          return;
        }
        const lastIdx = displayMessages.length - 1;
        const userIdx = displayMessages[lastIdx]?.id === "streaming_live" ? Math.max(0, lastIdx - 1) : lastIdx;
        const offsetInfo = virtualizer.getOffsetForIndex(userIdx, "start");
        const maxTop = Math.max(0, el.scrollHeight - el.clientHeight);
        const targetTop = offsetInfo ? Math.max(0, Math.min(offsetInfo[0] - 24, maxTop)) : maxTop;
        el.scrollTop = targetTop;
        lastKnownScrollTopRef.current = el.scrollTop;
      });
      return () => cancelAnimationFrame(raf);
    }
  }, [displayMessages.length, virtualizer]);

  useLayoutEffect(() => {
    const prevStreaming = wasStreamingRef.current;
    const prevStreamingChatId = wasStreamingChatIdRef.current;
    wasStreamingRef.current = isStreaming;
    wasStreamingChatIdRef.current = isStreaming ? activeChatId : null;

    if (!prevStreaming && isStreaming) {
      virtualizer.cancelScroll();
      return;
    }

    if (
      prevStreaming &&
      !isStreaming &&
      prevStreamingChatId &&
      prevStreamingChatId === activeChatId &&
      activeChatId === lastScrolledChatIdRef.current
    ) {
      virtualizer.cancelScroll();
      const el = scrollRef.current;
      if (!el) return;

      suppressScrollAdjustRef.current = true;
      userInteractedScrollRef.current = false;

      const curTop = el.scrollTop;
      const baseTop =
        curTop > lastKnownScrollTopRef.current + 8 ? lastKnownScrollTopRef.current : curTop;
      const maxTop = Math.max(0, el.scrollHeight - el.clientHeight);
      const lockedTop = Math.max(0, Math.min(baseTop, maxTop));

      if (Math.abs(el.scrollTop - lockedTop) > 1) {
        el.scrollTop = lockedTop;
      }

      let raf2 = 0;
      const raf1 = requestAnimationFrame(() => {
        const node = scrollRef.current;
        if (node && !userInteractedScrollRef.current) {
          const clampMax = Math.max(0, node.scrollHeight - node.clientHeight);
          const nextTop = Math.max(0, Math.min(lockedTop, clampMax));
          if (Math.abs(node.scrollTop - nextTop) > 1) {
            node.scrollTop = nextTop;
          }
          raf2 = requestAnimationFrame(() => {
            const node2 = scrollRef.current;
            if (node2 && !userInteractedScrollRef.current) {
              const clampMax2 = Math.max(0, node2.scrollHeight - node2.clientHeight);
              const nextTop2 = Math.max(0, Math.min(lockedTop, clampMax2));
              if (Math.abs(node2.scrollTop - nextTop2) > 1) {
                node2.scrollTop = nextTop2;
              }
            }
          });
        }
      });

      const releaseTimer = window.setTimeout(() => {
        suppressScrollAdjustRef.current = false;
        if (scrollRef.current && !userInteractedScrollRef.current) {
          lastKnownScrollTopRef.current = scrollRef.current.scrollTop;
        }
      }, 350);

      return () => {
        cancelAnimationFrame(raf1);
        if (raf2) cancelAnimationFrame(raf2);
        window.clearTimeout(releaseTimer);
        suppressScrollAdjustRef.current = false;
      };
    }
  }, [activeChat?.id, isStreaming, virtualizer]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const vh = typeof window !== "undefined" ? window.innerHeight : 800;
    const isMobile = typeof window !== "undefined" && window.innerWidth < 640;
    const minH = composerExpanded ? (isMobile ? 150 : 260) : isMobile ? 44 : displayMessages.length === 0 ? 88 : 72;
    const maxH = composerExpanded
      ? Math.max(isMobile ? 160 : 260, Math.round(vh * (isMobile ? 0.42 : 0.5)))
      : isMobile
      ? Math.min(130, Math.round(vh * 0.22))
      : displayMessages.length === 0
      ? Math.min(340, Math.round(vh * 0.42))
      : Math.min(260, Math.round(vh * 0.34));
    const targetH = Math.min(Math.max(el.scrollHeight, minH), maxH);
    el.style.height = `${targetH}px`;
    el.style.overflowY = el.scrollHeight > maxH ? "auto" : "hidden";
  }, [input, composerExpanded, displayMessages.length]);

  const handleSend = async (overrideText?: string, diceSkill?: string) => {
    const txt = (overrideText ?? input).trim();
    if (!txt && selectedImgs.length === 0 && selectedVideos.length === 0 && selectedCards.length === 0) return;
    let rollRes = undefined;
    if (diceSkill && activeChat) {
      const r = await apiFetch<any>(`/api/chats/${activeChat.id}/roll`, {
        method: "POST",
        body: JSON.stringify({ skill: diceSkill }),
      });
      rollRes = r.roll;
      notify(`🎲 ${diceSkill}: ${rollRes.total} (${rollRes.tier_label})`);
    }
    if (!overrideText) {
      setInput("");
      setComposerExpanded(false);
    }
    const imgs = [...selectedImgs];
    const vids = [...selectedVideos];
    const turnCards = [...selectedCards];
    setSelectedImgs([]);
    setSelectedVideos([]);
    setSelectedCards([]);
    pendingUserScrollRef.current = true;
    await sendMessage({
      content: txt,
      images: imgs,
      videos: vids.map((v) => ({ id: v.id, url: v.url, frames: v.frames })),
      cards: turnCards,
      diceRoll: rollRes,
      cotEnabled,
    });
  };

  const handleCompressContext = async (archiveChapter = false) => {
    if (!activeChat || summarizing) return;
    setSummarizing(true);
    try {
      const res = await apiFetch<any>(`/api/chats/${activeChat.id}/summarize`, {
        method: "POST",
        body: JSON.stringify({
          model: settings?.model || activeChat.model || "",
          archive_chapter: archiveChapter,
        }),
      });
      if (res.status === "ignored") {
        notify(res.detail || "消息过少，无需压缩");
      } else {
        await selectChat(activeChat.id);
        notify(archiveChapter ? "已归档章节并压缩" : "上下文已压缩");
      }
    } catch (err: any) {
      notify(err?.message || "压缩失败");
    } finally {
      setSummarizing(false);
    }
  };

  const handleExportChat = () => {
    if (!activeChat) return;
    const blob = new Blob([JSON.stringify(activeChat, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(cleanDisplayTitle(activeChat.title) || activeChat.id).replace(/[\\/:*?"<>|]/g, "_")}.json`;
    a.click();
    URL.revokeObjectURL(url);
    notify("已导出对话");
  };

  const handleImportChatFile = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const f = ev.target.files?.[0];
    ev.target.value = "";
    if (!f) return;
    try {
      const raw = JSON.parse(await f.text());
      const res = await apiFetch<{ chat?: { id: string } }>("/api/chats/import", {
        method: "POST",
        body: JSON.stringify(raw),
      });
      await refreshChats(activeProjectId);
      if (res.chat?.id) await selectChat(res.chat.id);
      notify("已导入对话");
    } catch (err: any) {
      notify(err?.message || "导入失败");
    }
  };

  const handleClearChat = async () => {
    if (!activeChat || isStreaming) return;
    if (!window.confirm("确认清空当前对话的所有消息与摘要？")) return;
    await apiFetch(`/api/chats/${activeChat.id}`, {
      method: "PUT",
      body: JSON.stringify({ clear_history: true }),
    });
    await selectChat(activeChat.id);
    notify("已清空对话");
  };

  const currentHistoryOptEnabled =
    activeChat?.history_opt_enabled ??
    (activeProj?.auto_optimize_history === "on"
      ? true
      : activeProj?.auto_optimize_history === "off"
      ? false
      : settings?.auto_optimize_game_cards !== false &&
        activeProj?.id !== "proj_free_chat" &&
        activeProj?.category !== "自由对话" &&
        activeProj?.category !== "聊天");

  const handleToggleHistoryOpt = async () => {
    if (!activeProj || isStreaming) return;
    const nextEnabled = !currentHistoryOptEnabled;
    try {
      await apiFetch("/api/projects", {
        method: "POST",
        body: JSON.stringify({
          ...activeProj,
          auto_optimize_history: nextEnabled ? "on" : "off",
        }),
      });
      await refreshProjectsAndExplore();
      if (activeChat) {
        await selectChat(activeChat.id);
      }
      notify(nextEnabled ? "已开启历史面板精简（仅保留历史正文与最新状态栏）" : "已关闭历史面板精简");
    } catch (err: any) {
      notify(err?.message || "切换精简模式失败");
    }
  };

  const handlePickGalleryVideo = (item: GalleryItem) => {
    setSelectedVideos((prev) => [
      ...prev,
      {
        id: item.id,
        url: item.url,
        poster: item.thumb_url || "",
        filename: item.filename || item.id,
        durationSec: 0,
        frameCount: 0,
        frames: [],
      },
    ]);
  };

  const handleManualRoll = async () => {
    if (!activeChat) return;
    const r = await apiFetch<any>(`/api/chats/${activeChat.id}/roll`, {
      method: "POST",
      body: JSON.stringify({ skill: "自由检定" }),
    });
    const roll = r.roll;
    notify(`🎲 ${roll.expression} = ${roll.total} (${roll.tier_label})`);
    setInput((prev) => `${prev ? prev + "\n" : ""}[投骰 ${roll.expression}=${roll.total} ${roll.tier_label}] `);
  };

  const handleRerollChoices = async (targetMsgId?: string) => {
    if (!activeChat?.messages?.length || rerollingChoices) return;
    const targetAsst = targetMsgId
      ? activeChat.messages.find((m) => m.id === targetMsgId)
      : [...activeChat.messages].reverse().find((m) => m.role === "assistant");
    if (!targetAsst) return;
    setRerollingChoices(true);
    try {
      await apiFetch("/api/ai/reroll_choices", {
        method: "POST",
        body: JSON.stringify({ chat_id: activeChat.id, msg_id: targetAsst.id }),
      });
      await selectChat(activeChat.id);
    } finally {
      setRerollingChoices(false);
    }
  };

  const handleSearch = async (q: string) => {
    setSearchQ(q);
    if (!q.trim()) {
      setSearchHits([]);
      return;
    }
    const res = await apiFetch<any>(`/api/search?q=${encodeURIComponent(q)}&scope=messages&limit=10`);
    setSearchHits(res.messages || []);
  };

  const appendImageFiles = (files: File[]) => {
    files.forEach((f) => {
      const reader = new FileReader();
      reader.onload = () => {
        if (typeof reader.result === "string") {
          setSelectedImgs((prev) => [...prev, reader.result as string]);
        }
      };
      reader.readAsDataURL(f);
    });
  };

  const handleImagePick = (ev: React.ChangeEvent<HTMLInputElement>) => {
    appendImageFiles(Array.from(ev.target.files || []));
    ev.target.value = "";
  };

  const appendVideoFiles = async (files: File[]) => {
    const vids = files.filter(
      (f) => f.type.startsWith("video/") || /\.(mp4|webm|mov|m4v|ogg)$/i.test(f.name)
    );
    if (vids.length === 0) return;
    setUploadingVideo(true);
    try {
      for (const f of vids) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("folder", "视频素材");
        const up = await apiFetch<any>("/api/gallery/upload_video", {
          method: "POST",
          body: fd,
        });
        let backendFrames = Number(up.frame_count || 0);
        let fallbackFrames: string[] = [];
        let poster = up.thumb_url || "";
        let durationSec = Number(up.duration_sec || 0);
        if (backendFrames <= 0) {
          const browserRes = await extractVideoFramesAndPoster(f);
          fallbackFrames = browserRes.frames;
          if (!poster && browserRes.poster) poster = browserRes.poster;
          if (!durationSec && browserRes.durationSec) durationSec = browserRes.durationSec;
          backendFrames = fallbackFrames.length;
        }
        setSelectedVideos((prev) => [
          ...prev,
          {
            id: up.id,
            url: up.url,
            poster,
            filename: up.filename || f.name,
            durationSec: Math.round(durationSec),
            frameCount: backendFrames,
            frames: fallbackFrames,
            hasAudio: Boolean(up.has_audio),
            audioTranscript: String(up.audio_transcript || ""),
            compressed: Boolean(up.compressed),
          },
        ]);
      }
      notify("视频已就绪（已抽取多帧画面与音轨供 AI 分析）");
    } catch (err: any) {
      notify(err?.message || "上传视频失败");
    } finally {
      setUploadingVideo(false);
    }
  };

  const handleVideoPick = async (ev: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(ev.target.files || []);
    ev.target.value = "";
    await appendVideoFiles(files);
  };

  const handleComposerDrop = async (ev: React.DragEvent<HTMLDivElement>) => {
    const files = Array.from(ev.dataTransfer?.files || []);
    if (files.length === 0) return;
    const imgs = files.filter((f) => f.type.startsWith("image/"));
    const vids = files.filter((f) => f.type.startsWith("video/") || /\.(mp4|webm|mov|m4v|ogg)$/i.test(f.name));
    if (imgs.length > 0 || vids.length > 0) {
      ev.preventDefault();
      if (imgs.length > 0) appendImageFiles(imgs);
      if (vids.length > 0) await appendVideoFiles(vids);
    }
  };

  const handleTextareaPaste = (ev: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = Array.from(ev.clipboardData?.items || []);
    const imgFiles: File[] = [];
    for (const it of items) {
      if (it.type.startsWith("image/")) {
        const f = it.getAsFile();
        if (f) imgFiles.push(f);
      }
    }
    if (imgFiles.length > 0) {
      appendImageFiles(imgFiles);
    }
  };

  const saveEditedMessage = async (msgId: string) => {
    if (!activeChat) return;
    await apiFetch(`/api/chats/${activeChat.id}/messages/${msgId}`, {
      method: "PUT",
      body: JSON.stringify({ content: editingText }),
    });
    setEditingMsgId(null);
    await selectChat(activeChat.id);
  };

  const deleteMsg = async (msgId: string) => {
    if (!activeChat) return;
    await apiFetch(`/api/chats/${activeChat.id}/messages/${msgId}`, { method: "DELETE" });
    await selectChat(activeChat.id);
  };

  const branchAtMsg = async (msgId: string) => {
    if (!activeChat) return;
    const res = await apiFetch<any>(`/api/chats/${activeChat.id}/branch`, {
      method: "POST",
      body: JSON.stringify({ up_to_msg_id: msgId }),
    });
    await selectChat(res.chat.id);
    notify("已创建分支对话");
  };

  const renderSidebarBody = (isMobile: boolean) => (
    <>
      <div className="p-3 space-y-2 border-b" style={{ borderColor: "var(--border-subtle)" }}>
        <select
          value={activeProjectId}
          onChange={(e) => selectProject(e.target.value)}
          className="w-full rounded-lg border px-2.5 py-1.5 text-xs font-medium outline-none"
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
          onClick={() => {
            const skipOpening = Boolean(
              activeProj?.guided_meta?.skip_auto_opening || activeProj?.setup_deck?.enabled
            );
            createNewChat(
              activeProjectId,
              skipOpening ? undefined : activeProj?.opening_greetings?.[0]?.content
            );
            if (isMobile) setMobileSidebarOpen(false);
          }}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium"
          style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
        >
          <Plus className="h-3.5 w-3.5" />
          {t(lang, "play.newChat")}
        </button>
        {experienceMode === "pro" && (
          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
            <input
              value={searchQ}
              onChange={(e) => handleSearch(e.target.value)}
              placeholder={t(lang, "play.searchPlaceholder")}
              className="w-full rounded-lg border py-1.5 pl-8 pr-2 text-xs outline-none"
              style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
            />
          </div>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {searchHits.length > 0 ? (
          searchHits.map((h) => (
            <button
              key={h.node_id}
              type="button"
              onClick={() => {
                selectChat(h.chat_id);
                setSearchQ("");
                setSearchHits([]);
                if (isMobile) setMobileSidebarOpen(false);
              }}
              className="w-full rounded-lg border p-2 text-left text-xs"
              style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
            >
              <div className="font-medium truncate">{h.chat_title}</div>
              <div className="mt-0.5 line-clamp-2 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                {h.snippet}
              </div>
            </button>
          ))
        ) : (
          chats.map((c) => (
            <div
              key={c.id}
              className="group flex items-center justify-between rounded-lg px-2.5 py-2 text-xs cursor-pointer transition"
              style={{
                background: activeChat?.id === c.id ? "var(--accent-soft)" : "transparent",
                color: activeChat?.id === c.id ? "var(--accent)" : "var(--text-primary)",
              }}
              onClick={() => {
                selectChat(c.id);
                if (isMobile) setMobileSidebarOpen(false);
              }}
            >
              <div className="truncate flex-1 flex items-center gap-1.5 min-w-0">
                {Boolean(streamingByChat[c.id]) && (
                  <span
                    className="h-1.5 w-1.5 shrink-0 rounded-full animate-pulse"
                    style={{ background: "var(--accent)" }}
                  />
                )}
                <span className="truncate">{cleanDisplayTitle(c.title) || c.title}</span>
              </div>
              <button
                type="button"
                onClick={async (e) => {
                  e.stopPropagation();
                  if (streamingByChat[c.id]) {
                    await stopGeneration(c.id);
                  }
                  await apiFetch(`/api/chats/${c.id}`, { method: "DELETE" });
                  await useAppStore.getState().refreshChats(activeProjectId);
                }}
                className="opacity-70 md:opacity-0 md:group-hover:opacity-100 p-1 md:p-0.5"
                style={{ color: "var(--text-muted)" }}
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))
        )}
      </div>
    </>
  );

  return (
    <div className="flex h-full overflow-hidden">
      {/* Left Sidebar: Projects & Chats (Desktop) */}
      {showLeftSidebar && (
        <aside
          className="hidden md:flex w-64 shrink-0 flex-col border-r"
          style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
        >
          {renderSidebarBody(false)}
        </aside>
      )}

      {/* Mobile Slide-Over Sidebar */}
      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileSidebarOpen(false)} />
          <aside
            className="relative z-10 flex h-full w-[82vw] max-w-xs flex-col border-r shadow-2xl"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
          >
            <div
              className="flex items-center justify-between border-b px-3 py-2.5 text-xs font-semibold"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              <span>剧本与对话</span>
              <button
                type="button"
                onClick={() => setMobileSidebarOpen(false)}
                aria-label="关闭列表"
                className="rounded-lg p-1"
                style={{ color: "var(--text-muted)" }}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {renderSidebarBody(true)}
          </aside>
        </div>
      )}

      {/* Main Reading & Chat Stage */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Subheader */}
        <div
          className="flex items-center justify-between gap-2 border-b px-2.5 sm:px-4 py-1.5 sm:py-2 text-xs"
          style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
        >
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="打开剧本与对话列表"
              className="md:hidden inline-flex shrink-0 items-center justify-center rounded-lg border p-1.5"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
            >
              <Menu className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={toggleLeftSidebar}
              aria-label={
                showLeftSidebar
                  ? lang === "en-US"
                    ? "Collapse chat sidebar"
                    : "收起左侧对话列表"
                  : lang === "en-US"
                  ? "Expand chat sidebar"
                  : "展开左侧对话列表"
              }
              title={
                showLeftSidebar
                  ? lang === "en-US"
                    ? "Collapse chat sidebar"
                    : "收起左侧对话列表"
                  : lang === "en-US"
                  ? "Expand chat sidebar"
                  : "展开左侧对话列表"
              }
              className="hidden md:inline-flex shrink-0 items-center justify-center rounded-lg border p-1.5 transition hover:opacity-85"
              style={{
                borderColor: !showLeftSidebar ? "var(--accent)" : "var(--border-subtle)",
                background: !showLeftSidebar ? "var(--accent-soft)" : "transparent",
                color: !showLeftSidebar ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              {showLeftSidebar ? (
                <PanelLeftClose className="h-3.5 w-3.5" />
              ) : (
                <PanelLeftOpen className="h-3.5 w-3.5" />
              )}
            </button>
            <span className="font-semibold truncate">{cleanDisplayTitle(activeChat?.title) || activeProj?.name || "跑团舞台"}</span>
            {experienceMode === "pro" && activeChat?.context_tokens_est !== undefined && (
              <button
                type="button"
                data-plus-popover-toggle="true"
                onClick={() => setPlusMenuOpen((v) => !v)}
                className="inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] hover:opacity-80"
                style={{
                  borderColor: "var(--border-subtle)",
                  background: "var(--bg-elevated)",
                  color: "var(--text-secondary)",
                }}
                title="查看上下文与工具菜单"
              >
                <span className="hidden sm:inline">上下文</span>
                <span>
                  {(Math.round(activeChat.context_tokens_est / 100) / 10).toFixed(1).replace(/\.0$/, "")}K/
                  {Math.round((activeChat.max_context_tokens || 98304) / 1024)}K
                </span>
              </button>
            )}
            {experienceMode === "pro" && activeChat && (
              <button
                type="button"
                onClick={() => {
                  setInspectorRequestedTab("params");
                  setShowInspector(true);
                }}
                className="inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] hover:opacity-85"
                style={{
                  borderColor: chatParamEntries.length > 0 ? "var(--accent)" : "var(--border-subtle)",
                  background: chatParamEntries.length > 0 ? "var(--accent-soft)" : "var(--bg-elevated)",
                  color: chatParamEntries.length > 0 ? "var(--accent)" : "var(--text-secondary)",
                }}
                title={
                  chatParamEntries.length > 0
                    ? `本对话临时覆盖: ${chatParamEntries.map(([k, v]) => `${k}=${v}`).join(", ")}`
                    : "临时修改本对话的温度、上下文等参数（不影响剧本与全局）"
                }
              >
                <Sliders className="h-3 w-3" />
                {chatParamEntries.length > 0 ? (
                  <span>
                    {activeChat.chat_params?.temperature !== undefined
                      ? `临时参数 · T=${activeChat.chat_params.temperature}`
                      : `临时参数 (${chatParamEntries.length})`}
                  </span>
                ) : (
                  <span className="hidden sm:inline">调参</span>
                )}
              </button>
            )}
            {experienceMode === "pro" && lastCacheHitTokens > 0 && (
              <span className="hidden sm:inline shrink-0 rounded px-1.5 py-0.5 text-[10px]" style={{ background: "var(--success-soft)", color: "var(--success)" }}>
                KV 命中 {lastCacheHitTokens}
              </span>
            )}
            {latestHudRoll && (
              <button
                type="button"
                onClick={() => setShowInspector(true)}
                className="inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium hover:opacity-85"
                style={{
                  borderColor:
                    latestHudRoll.success === true
                      ? "var(--success)"
                      : latestHudRoll.success === false
                      ? "var(--danger)"
                      : "var(--border-subtle)",
                  background:
                    latestHudRoll.success === true
                      ? "var(--success-soft)"
                      : latestHudRoll.success === false
                      ? "var(--danger-soft)"
                      : "var(--accent-soft)",
                  color:
                    latestHudRoll.success === true
                      ? "var(--success)"
                      : latestHudRoll.success === false
                      ? "var(--danger)"
                      : "var(--accent)",
                }}
                title={`${latestHudRoll.skill || "判定"} · ${
                  latestHudRoll.primary_attr ? `${latestHudRoll.primary_attr} ${latestHudRoll.primary_rank || ""} · ` : ""
                }${latestHudRoll.game_difficulty ? `难度${latestHudRoll.game_difficulty} · ` : ""}${
                  typeof latestHudRoll.success_prob === "number" ? `成功率 ${latestHudRoll.success_prob}%` : ""
                }`}
              >
                <Dices
                  className={`h-3 w-3 shrink-0 ${
                    isStreaming && liveAutoDiceRoll ? "animate-pulse" : ""
                  }`}
                />
                <span className="font-mono font-semibold">{latestHudRoll.total}</span>
                <span>·</span>
                <span>{latestHudRoll.tier_label}</span>
              </button>
            )}
          </div>
          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {(Boolean(activeProj?.setup_deck?.enabled) ||
              (activeProj?.id === "proj_default" && advancedScenarios.length > 0)) &&
              displayMessages.length > 0 && (
                <button
                  type="button"
                  onClick={() => createNewChat(activeProjectId)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 text-[11px]"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  <Plus className="h-3 w-3" />
                  {activeProj?.setup_deck?.enabled
                    ? t(lang, "play.setup")
                    : lang === "en-US"
                    ? "Scenarios"
                    : "选剧本"}
                </button>
              )}
            <div ref={headerMenuRef} className="relative">
              <button
                type="button"
                disabled={!activeChat}
                onClick={() => setHeaderMenuOpen((v) => !v)}
                className="inline-flex shrink-0 items-center justify-center rounded-lg border p-1.5 transition hover:opacity-85 disabled:opacity-40"
                style={{
                  borderColor: headerMenuOpen ? "var(--accent)" : "var(--border-subtle)",
                  background: headerMenuOpen ? "var(--accent-soft)" : "transparent",
                  color: headerMenuOpen ? "var(--accent)" : "var(--text-secondary)",
                }}
                title={t(lang, "play.chatActions")}
                aria-expanded={headerMenuOpen}
                aria-label={t(lang, "play.chatActions")}
              >
                <MoreHorizontal className="h-3.5 w-3.5" />
              </button>

              {headerMenuOpen && activeChat && (
                <div
                  className="absolute right-0 top-full z-30 mt-1.5 w-48 rounded-xl border p-1.5 shadow-2xl text-xs"
                  style={{
                    background: "var(--bg-panel)",
                    borderColor: "var(--border-strong)",
                    color: "var(--text-primary)",
                  }}
                >
                  {experienceMode === "pro" ? (
                    <>
                      <button
                        type="button"
                        onClick={() => {
                          setHeaderMenuOpen(false);
                          setActiveModal("promptLog");
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left transition hover:brightness-110"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <Terminal className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--accent)" }} />
                        <span>{t(lang, "play.promptLog")}</span>
                      </button>
                      <button
                        type="button"
                        disabled={!activeChat || isStreaming}
                        onClick={() => {
                          setHeaderMenuOpen(false);
                          handleExportChat();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left transition hover:brightness-110 disabled:opacity-40"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <Download className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-secondary)" }} />
                        <span>{t(lang, "play.exportChat")}</span>
                      </button>
                      <button
                        type="button"
                        disabled={!activeChat || isStreaming}
                        onClick={() => {
                          setHeaderMenuOpen(false);
                          importChatInputRef.current?.click();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left transition hover:brightness-110 disabled:opacity-40"
                        style={{ color: "var(--text-primary)" }}
                      >
                        <Upload className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-secondary)" }} />
                        <span>{t(lang, "play.importChat")}</span>
                      </button>
                      <div className="my-1 border-t" style={{ borderColor: "var(--border-subtle)" }} />
                      <button
                        type="button"
                        disabled={!activeChat || isStreaming}
                        onClick={() => {
                          setHeaderMenuOpen(false);
                          void handleClearChat();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left transition hover:brightness-110 disabled:opacity-40"
                        style={{ color: "var(--danger)" }}
                      >
                        <Trash2 className="h-3.5 w-3.5 shrink-0" />
                        <span>{t(lang, "play.clearChat")}</span>
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={!activeChat || isStreaming}
                        onClick={() => {
                          setHeaderMenuOpen(false);
                          void handleClearChat();
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left transition hover:brightness-110 disabled:opacity-40"
                        style={{ color: "var(--danger)" }}
                      >
                        <Trash2 className="h-3.5 w-3.5 shrink-0" />
                        <span>{t(lang, "play.clearChat")}</span>
                      </button>
                      <div className="my-1 border-t" style={{ borderColor: "var(--border-subtle)" }} />
                      <button
                        type="button"
                        onClick={() => {
                          setHeaderMenuOpen(false);
                          void setExperienceMode("pro");
                        }}
                        className="flex w-full flex-col items-start rounded-lg px-2.5 py-1.5 text-left transition hover:brightness-110"
                        style={{ color: "var(--accent)" }}
                      >
                        <span className="inline-flex items-center gap-2 font-medium">
                          <Sliders className="h-3.5 w-3.5 shrink-0" />
                          <span>{t(lang, "play.switchPro")}</span>
                        </span>
                        <span className="pl-5 text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {t(lang, "play.switchProHint")}
                        </span>
                      </button>
                    </>
                  )}
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={() => setShowInspector((v) => !v)}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 text-[11px]"
              style={{
                borderColor: showInspector ? "var(--accent)" : "var(--border-subtle)",
                background: showInspector ? "var(--accent-soft)" : "transparent",
                color: showInspector ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              <PanelRight className="h-3.5 w-3.5" />
              {experienceMode === "simple" ? t(lang, "play.inspector") : t(lang, "play.inspectorPro")}
            </button>
          </div>
        </div>

        {!hasAnyModel && (
          <div
            className="mx-2.5 sm:mx-4 mt-2.5 sm:mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 sm:px-4 py-2 sm:py-2.5 text-xs"
            style={{ borderColor: "var(--warn)", background: "var(--warn-soft)" }}
          >
            <span className="min-w-0">{t(lang, "play.noModelHint")}</span>
            <button
              type="button"
              onClick={openOnboarding}
              className="shrink-0 rounded-lg px-3 py-1 font-medium"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              {t(lang, "play.configModel")}
            </button>
          </div>
        )}

        {/* Virtualized Messages */}
        <div
          ref={scrollRef}
          style={{ overflowAnchor: "none" }}
          onScroll={(e) => {
            if (!suppressScrollAdjustRef.current) {
              lastKnownScrollTopRef.current = e.currentTarget.scrollTop;
            }
          }}
          onWheel={() => {
            userInteractedScrollRef.current = true;
            virtualizer.cancelScroll();
          }}
          onTouchStart={() => {
            userInteractedScrollRef.current = true;
            virtualizer.cancelScroll();
          }}
          className="flex-1 overflow-y-auto px-2.5 sm:px-4 py-3 sm:py-4"
        >
          {displayMessages.length === 0 ? (
            activeProj?.setup_deck?.enabled ? (
              <InteractiveSetupDeck
                key={`${activeProj.id}:${activeChat?.id || "new"}`}
                config={activeProj.setup_deck}
                onStart={(promptText) => handleSend(promptText)}
                onFillInput={(promptText) => {
                  setInput(promptText);
                  notify(lang === "en-US" ? "Filled into input box" : "已填入底部输入框");
                }}
                disabled={isStreaming}
              />
            ) : activeProj?.id === "proj_default" && advancedScenarios.length > 0 ? (
              <div className="mx-auto max-w-4xl py-3 sm:py-6 space-y-4">
                <div className="text-center space-y-1">
                  <h3 className="text-lg font-bold tracking-wide">
                    {lang === "en-US" ? "Advanced TRPG · Built-in Campaigns" : "高级跑团 · 内置完整跑团剧本"}
                  </h3>
                  <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    {lang === "en-US"
                      ? "All 5 full-rule campaigns (worldbook, state HUD, dice ruleset & companion cards) are built right in—or type freely below for a custom sandbox."
                      : "已内置 5 套完整规则剧本（含独立世界书、数值状态栏、专属骰制与配套角色卡），点击即开局；也可直接在底部输入开启自由沙盒。"}
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {advancedScenarios.map((sc) => {
                    const isDetailOpen = Boolean(expandedScenarioIds[sc.id]);
                    const ogs = sc.opening_greetings || [];
                    return (
                      <div
                        key={sc.id}
                        className="flex flex-col justify-between rounded-2xl border p-3.5 sm:p-4 transition"
                        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
                      >
                        <div className="space-y-2">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <h4 className="text-sm sm:text-base font-semibold truncate">{sc.name}</h4>
                                {sc.group_enabled && (
                                  <span
                                    className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium"
                                    style={{ background: "var(--success-soft)", color: "var(--success)" }}
                                  >
                                    <Users className="h-2.5 w-2.5" />
                                    {lang === "en-US" ? "Party" : "群聊小队"}
                                  </span>
                                )}
                              </div>
                            </div>
                            <span
                              className="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium"
                              style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                            >
                              {sc.category} · {String(sc.ruleset || "D20").toUpperCase()}
                            </span>
                          </div>

                          <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                            {sc.description}
                          </p>

                          {sc.detailed_description?.trim() && (
                            <div className="space-y-1.5">
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedScenarioIds((prev) => ({
                                    ...prev,
                                    [sc.id]: !prev[sc.id],
                                  }))
                                }
                                className="inline-flex items-center gap-1 text-[11px] font-medium hover:opacity-80"
                                style={{ color: "var(--accent)" }}
                              >
                                <span>{isDetailOpen ? t(lang, "lib.hideDetails") : t(lang, "lib.details")}</span>
                                {isDetailOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                              </button>
                              {isDetailOpen && (
                                <div
                                  className="rounded-xl border px-3 py-2 text-[11px] leading-relaxed space-y-1"
                                  style={{
                                    borderColor: "var(--border-subtle)",
                                    background: "var(--bg-elevated)",
                                    color: "var(--text-secondary)",
                                  }}
                                >
                                  {sc.detailed_description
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

                          {sc.tags?.length > 0 && (
                            <div className="flex flex-wrap gap-1 pt-0.5">
                              {sc.tags.map((tg) => (
                                <span
                                  key={tg}
                                  className="rounded px-2 py-0.5 text-[10px]"
                                  style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
                                >
                                  {tg}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>

                        <div
                          className={`mt-3.5 flex flex-wrap items-center gap-2 border-t pt-2.5 text-xs ${
                            experienceMode === "pro" ? "justify-between" : "justify-end"
                          }`}
                          style={{ borderColor: "var(--border-subtle)" }}
                        >
                          {experienceMode === "pro" && (
                            <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                              {lang === "en-US"
                                ? `Lorebook ${sc.world_book_count} · Chars ${sc.bundled_cards_count}`
                                : `世界书 ${sc.world_book_count} 条 · 角色卡 ${sc.bundled_cards_count} 张`}
                            </span>
                          )}
                          <div className="flex flex-wrap items-center justify-end gap-1.5">
                            {ogs.length > 1 ? (
                              ogs.map((og, idx) => (
                                <button
                                  key={og.id || idx}
                                  type="button"
                                  disabled={isStreaming}
                                  onClick={() => launchAdvancedScenario(sc.id, og.id)}
                                  className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[11px] font-medium transition hover:brightness-105 disabled:opacity-50 ${
                                    idx === 0 ? "" : "border"
                                  }`}
                                  style={
                                    idx === 0
                                      ? { background: "var(--accent)", color: "var(--accent-fg)" }
                                      : { borderColor: "var(--border-strong)", color: "var(--text-primary)", background: "var(--bg-elevated)" }
                                  }
                                >
                                  {idx === 0 && <Play className="h-3 w-3" />}
                                  <span>{og.title || (lang === "en-US" ? `Opening ${idx + 1}` : `开局 ${idx + 1}`)}</span>
                                </button>
                              ))
                            ) : (
                              <button
                                type="button"
                                disabled={isStreaming}
                                onClick={() => launchAdvancedScenario(sc.id, ogs[0]?.id)}
                                className="inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium transition hover:brightness-105 disabled:opacity-50"
                                style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                              >
                                <Play className="h-3.5 w-3.5" />
                                <span>{t(lang, "lib.startPlay")}</span>
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}

                  <div
                    className="flex flex-col justify-between rounded-2xl border p-3.5 sm:p-4 transition"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <h4 className="text-sm sm:text-base font-semibold" style={{ color: "var(--accent)" }}>
                          {lang === "en-US" ? "Free Sandbox Advanced TRPG" : "自由沙盒高级跑团"}
                        </h4>
                        <span
                          className="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium"
                          style={{ background: "var(--bg-panel)", color: "var(--text-muted)" }}
                        >
                          D20 · HUD
                        </span>
                      </div>
                      <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                        {lang === "en-US"
                          ? "Start with the full HP/stamina/gear/NPC HUD and D20 check system in an open custom world—or type your own premise below."
                          : "启用完整生命/精力/装备/背包/NPC好感面板与 D20 检定引擎，按你的自定义设定或挂载角色卡直接开演。"}
                      </p>
                    </div>
                    <div className="mt-3.5 flex justify-end border-t pt-2.5" style={{ borderColor: "var(--border-subtle)" }}>
                      <button
                        type="button"
                        disabled={isStreaming}
                        onClick={() =>
                          handleSend(
                            lang === "en-US"
                              ? "Launch a free-form sandbox TRPG session: open a high-tension first scene dynamically tailored to my character card or setup."
                              : "请开启自由沙盒高级跑团：根据我的角色卡或设定直接拉入充满张力的第一幕，并初始化状态面板。"
                          )
                        }
                        className="inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-1.5 text-xs font-medium transition hover:brightness-105 disabled:opacity-50"
                        style={{ borderColor: "var(--accent)", color: "var(--accent)", background: "var(--accent-soft)" }}
                      >
                        <Play className="h-3.5 w-3.5" />
                        <span>{lang === "en-US" ? "Launch Sandbox" : "开启自由沙盒"}</span>
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="mx-auto max-w-2xl py-4 sm:py-8 space-y-3 sm:space-y-4">
                <div className="text-center space-y-1">
                  <h3 className="text-lg font-semibold">{activeProj?.name || t(lang, "play.welcome")}</h3>
                  <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    {activeProj?.description ||
                      (activeProj?.opening_greetings?.length
                        ? t(lang, "play.emptyHintGreeting")
                        : t(lang, "play.emptyHintOpen"))}
                  </p>
                </div>
                {activeProj?.opening_greetings?.length ? (
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    {activeProj.opening_greetings.map((og) => (
                      <button
                        key={og.id}
                        type="button"
                        onClick={() => handleSend(og.content)}
                        className="rounded-xl border p-3.5 text-left transition hover:opacity-90"
                        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}
                      >
                        <div className="text-sm font-medium" style={{ color: "var(--accent)" }}>
                          {og.title}
                        </div>
                        <p className="mt-1 line-clamp-3 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                          {og.content}
                        </p>
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            )
          ) : (
            <div
              className="mx-auto max-w-3xl relative"
              style={{ height: `${virtualizer.getTotalSize()}px` }}
            >
              {virtualizer.getVirtualItems().map((vRow) => {
                const msg = displayMessages[vRow.index];
                const isLive = msg.id === "streaming_live";
                const isUser = msg.role === "user";
                const swipeCount = msg.swipe_count || 1;
                const swipeIdx = msg.active_swipe_idx || 0;
                const isLatestAsst = !isLive && !isUser && msg.id === latestAsstId;
                const msgChoices = !isLive && !isUser ? getMessageChoices(msg) : [];
                const showChoiceCards = msgChoices.length > 0 && !(isLatestAsst && choicesCollapsed);
                let prevUserId: string | null = null;
                if (!isLive && !isUser) {
                  for (let j = vRow.index - 1; j >= 0; j -= 1) {
                    if (displayMessages[j]?.role === "user") {
                      prevUserId = displayMessages[j].id;
                      break;
                    }
                  }
                }

                return (
                  <div
                    key={`${activeChat?.id || "none"}:${vRow.index}`}
                    data-index={vRow.index}
                    ref={virtualizer.measureElement}
                    style={{
                      position: "absolute",
                      top: 0,
                      left: 0,
                      width: "100%",
                      transform: `translateY(${vRow.start}px)`,
                    }}
                    className="pb-3 sm:pb-4"
                  >
                    <div
                      className={`rounded-2xl border px-3 sm:px-4 py-2.5 sm:py-3 ${isUser ? "ml-auto max-w-[92%] sm:max-w-[85%]" : "w-full"}`}
                      style={{
                        borderColor: "var(--border-subtle)",
                        background: isUser ? "var(--bg-user-bubble)" : "var(--bg-ai-bubble)",
                      }}
                    >
                      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 text-[11px]" style={{ color: "var(--text-muted)" }}>
                        <span className="font-medium truncate min-w-0" style={{ color: isUser ? "var(--text-secondary)" : "var(--accent)" }}>
                          {isUser
                            ? t(lang, "play.player")
                            : msg.speaker_name || String(activeChat?.variables?._scenario_name || "") || activeProj?.name || "DM"}
                        </span>
                        {!isLive && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {!isUser && swipeCount > 1 && (
                              <span className="inline-flex items-center gap-0.5 rounded border px-1" style={{ borderColor: "var(--border-subtle)" }}>
                                <button
                                  type="button"
                                  disabled={swipeIdx <= 0}
                                  onClick={() => switchSwipe(msg.id, swipeIdx - 1)}
                                  className="disabled:opacity-30"
                                >
                                  <ChevronLeft className="h-3 w-3" />
                                </button>
                                <span>
                                  {swipeIdx + 1}/{swipeCount}
                                </span>
                                <button
                                  type="button"
                                  disabled={swipeIdx + 1 >= swipeCount}
                                  onClick={() => switchSwipe(msg.id, swipeIdx + 1)}
                                  className="disabled:opacity-30"
                                >
                                  <ChevronRight className="h-3 w-3" />
                                </button>
                              </span>
                            )}
                            {!isUser && experienceMode === "pro" && (
                              <button type="button" onClick={() => triggerSwipeGenerate(msg.id)} title={t(lang, "play.swipeTooltip")}>
                                +{t(lang, "play.addSwipe")}
                              </button>
                            )}
                            {isUser && (
                              <button
                                type="button"
                                disabled={isStreaming}
                                onClick={() => sendMessage({ content: "", regenerate: true, targetUserMsgId: msg.id, cotEnabled })}
                                title={t(lang, "play.regenTooltip")}
                                className="inline-flex items-center gap-1 disabled:opacity-40 hover:opacity-90"
                              >
                                <RotateCcw className="h-3 w-3" />
                                {!isStreaming && vRow.index === displayMessages.length - 1 && (
                                  <span style={{ color: "var(--accent)" }}>{t(lang, "play.retry")}</span>
                                )}
                              </button>
                            )}
                            {experienceMode === "pro" && (
                              <button type="button" onClick={() => branchAtMsg(msg.id)} title={t(lang, "play.branchTooltip")}>
                                <GitBranch className="h-3 w-3" />
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => {
                                setEditingMsgId(msg.id);
                                setEditingText(msg.content);
                              }}
                            >
                              {t(lang, "play.edit")}
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                navigator.clipboard.writeText(msg.content);
                                notify(t(lang, "play.copied"));
                              }}
                            >
                              <Copy className="h-3 w-3" />
                            </button>
                            <button type="button" onClick={() => deleteMsg(msg.id)}>
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </div>
                        )}
                      </div>

                      {msg.dice_rolls?.filter((dr) => !dr.hidden).map((dr, idx) => (
                        <div
                          key={idx}
                          className="mb-2 inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium"
                          style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                        >
                          <Dices className="h-3.5 w-3.5" />
                          <span>
                            {dr.skill ? `${dr.skill} · ` : ""}
                            {dr.expression} = {dr.total} ({dr.tier_label})
                          </span>
                        </div>
                      ))}

                      {msg.character_cards?.length ? (
                        <div className="mb-2 flex flex-wrap gap-1.5">
                          {msg.character_cards.map((c, i) => (
                            <span
                              key={c.id || i}
                              className="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[11px]"
                              style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)", color: "var(--accent)" }}
                            >
                              <Users className="h-3 w-3" />
                              {c.name}
                            </span>
                          ))}
                        </div>
                      ) : null}

                      {msg.images?.length ? (
                        <div className="mb-2 flex flex-wrap gap-2">
                          {msg.images.map((im, i) => (
                            <img key={i} src={im} alt="" className="max-h-48 rounded-lg object-cover" />
                          ))}
                        </div>
                      ) : null}

                      {msg.videos?.length ? (
                        <div className="mb-2 flex flex-wrap gap-2">
                          {msg.videos.map((vidUrl, i) => (
                            <video
                              key={i}
                              src={vidUrl}
                              controls
                              playsInline
                              preload="metadata"
                              className="max-h-56 sm:max-h-72 max-w-full rounded-xl border bg-black"
                              style={{ borderColor: "var(--border-subtle)" }}
                            />
                          ))}
                        </div>
                      ) : null}

                      {editingMsgId === msg.id ? (
                        <div className="space-y-2">
                          <textarea
                            value={editingText}
                            onChange={(e) => setEditingText(e.target.value)}
                            rows={5}
                            className="w-full rounded-lg border p-2 text-xs outline-none"
                            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                          />
                          <div className="flex justify-end gap-2 text-xs">
                            <button type="button" onClick={() => setEditingMsgId(null)}>
                              {t(lang, "common.cancel")}
                            </button>
                            <button
                              type="button"
                              onClick={() => saveEditedMessage(msg.id)}
                              className="rounded px-3 py-1 font-medium"
                              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                            >
                              {t(lang, "common.save")}
                            </button>
                          </div>
                        </div>
                      ) : isLive && !msg.content ? (
                        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                          {streamingStatus || t(lang, "play.generating")}
                        </span>
                      ) : (
                        <IncrementalMarkdown
                          content={msg.content}
                          isStreaming={isLive}
                          stripTrailingChoices={showChoiceCards}
                          variant={activeProj?.guided_meta?.theme_variant}
                        />
                      )}

                      {experienceMode === "pro" && !isLive && (msg.triggered_worldbooks?.length || 0) > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1">
                          {msg.triggered_worldbooks!.map((w: any, idx: number) => (
                            <span
                              key={idx}
                              className="rounded px-1.5 py-0.5 text-[10px]"
                              style={{ background: "var(--bg-hover)", color: "var(--text-secondary)" }}
                            >
                              {typeof w === "string" ? w : w.name}
                            </span>
                          ))}
                        </div>
                      )}

                      {!isLive && !isUser && (msgChoices.length > 0 || isLatestAsst) && (
                        <div
                          className="mt-3 pt-2.5 border-t space-y-2"
                          style={{ borderColor: "var(--border-subtle)" }}
                        >
                          <div
                            className="flex flex-wrap items-center justify-between gap-2 text-[11px]"
                            style={{ color: "var(--text-muted)" }}
                          >
                            <span className="font-medium">
                              {msgChoices.length > 0 ? `${t(lang, "play.actionChoices")} (${msgChoices.length})` : t(lang, "play.quickActions")}
                            </span>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {isLatestAsst && (
                                <>
                                  <button
                                    type="button"
                                    disabled={isStreaming || rerollingChoices}
                                    onClick={() => handleRerollChoices(msg.id)}
                                    className="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 disabled:opacity-40 hover:opacity-90"
                                    style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                                  >
                                    <RefreshCw className={`h-3 w-3 ${rerollingChoices ? "animate-spin" : ""}`} />
                                    {rerollingChoices ? t(lang, "play.rerolling") : t(lang, "play.rerollChoices")}
                                  </button>
                                  <button
                                    type="button"
                                    disabled={isStreaming}
                                    onClick={() => handleSend(t(lang, "play.autoContinuePrompt"))}
                                    className="rounded-lg border px-2 py-0.5 disabled:opacity-40 hover:opacity-90"
                                    style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                                  >
                                    {t(lang, "play.autoContinue")}
                                  </button>
                                  <button
                                    type="button"
                                    disabled={!activeChat || isStreaming}
                                    onClick={handleManualRoll}
                                    className="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 disabled:opacity-40 hover:opacity-90"
                                    style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                                  >
                                    <Dices className="h-3 w-3" />
                                    {t(lang, "play.rollDice")}
                                  </button>
                                </>
                              )}
                              {prevUserId && editingMsgId !== msg.id && (
                                <button
                                  type="button"
                                  disabled={isStreaming}
                                  onClick={() =>
                                    void sendMessage({
                                      content: "",
                                      regenerate: true,
                                      targetUserMsgId: prevUserId!,
                                      cotEnabled,
                                    })
                                  }
                                  title={t(lang, "play.regen")}
                                  className="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 disabled:opacity-40 hover:opacity-90"
                                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                                >
                                  <RotateCcw className="h-3 w-3" />
                                  {t(lang, "play.regen")}
                                </button>
                              )}
                              {isLatestAsst && msgChoices.length > 0 && (
                                <button
                                  type="button"
                                  onClick={() => setChoicesCollapsed((v) => !v)}
                                  className="inline-flex items-center gap-0.5 rounded-lg border px-2 py-0.5 hover:opacity-80"
                                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                                >
                                  {choicesCollapsed ? (
                                    <>
                                      <span>{t(lang, "play.expand")}</span>
                                      <ChevronUp className="h-3 w-3" />
                                    </>
                                  ) : (
                                    <>
                                      <span>{t(lang, "play.collapse")}</span>
                                      <ChevronDown className="h-3 w-3" />
                                    </>
                                  )}
                                </button>
                              )}
                            </div>
                          </div>

                          {showChoiceCards && (
                            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                              {msgChoices.map((ch) => {
                                const parsed = parseChoiceCard(ch);
                                return (
                                  <div
                                    key={ch.index}
                                    role="button"
                                    tabIndex={0}
                                    title={ch.text}
                                    onClick={(e) => {
                                      if (isStreaming) return;
                                      if (e.shiftKey) {
                                        setInput(ch.text);
                                        return;
                                      }
                                      handleSend(`${ch.index}. ${ch.text}`, ch.dice_skill);
                                    }}
                                    onKeyDown={(e) => {
                                      if (isStreaming) return;
                                      if (e.key === "Enter" || e.key === " ") {
                                        e.preventDefault();
                                        handleSend(`${ch.index}. ${ch.text}`, ch.dice_skill);
                                      }
                                    }}
                                    className="group flex flex-col justify-between gap-1 rounded-xl border px-2.5 py-1.5 sm:px-3 sm:py-2 text-left text-xs cursor-pointer transition hover:brightness-110"
                                    style={{
                                      borderColor: ch.dice_skill ? "var(--accent)" : "var(--border-subtle)",
                                      background: "var(--bg-elevated)",
                                      color: "var(--text-primary)",
                                    }}
                                  >
                                    <div className="flex items-center justify-between gap-1.5 min-w-0">
                                      <div className="flex items-center gap-1.5 min-w-0">
                                        <span
                                          className="inline-flex h-4 min-w-[16px] shrink-0 items-center justify-center rounded px-1 text-[10px] font-semibold"
                                          style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                                        >
                                          {ch.index}
                                        </span>
                                        {parsed.title && (
                                          <span className="font-medium truncate" style={{ color: "var(--text-primary)" }}>
                                            {parsed.title}
                                          </span>
                                        )}
                                        {ch.dice_skill && (
                                          <span
                                            className="shrink-0 rounded px-1.5 py-0.5 text-[10px]"
                                            style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                                          >
                                            🎲 {ch.dice_skill}
                                          </span>
                                        )}
                                      </div>
                                      <button
                                        type="button"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          setInput(ch.text);
                                        }}
                                        className="opacity-80 sm:opacity-0 sm:group-hover:opacity-100 inline-flex shrink-0 items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] transition"
                                        style={{ color: "var(--text-muted)", background: "var(--bg-hover)" }}
                                        title={t(lang, "play.fillTooltip")}
                                      >
                                        <CornerDownLeft className="h-2.5 w-2.5" />
                                        {t(lang, "play.fill")}
                                      </button>
                                    </div>
                                    <div
                                      className="line-clamp-2 text-[11px] leading-relaxed"
                                      style={{ color: parsed.title ? "var(--text-secondary)" : "var(--text-primary)" }}
                                    >
                                      {parsed.detail}
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </div>
                      )}

                      {!isLive && !isUser && editingMsgId !== msg.id && prevUserId && !(msgChoices.length > 0 || isLatestAsst) && (
                        <div
                          className="mt-2.5 pt-2 border-t flex items-center justify-end text-[11px]"
                          style={{ borderColor: "var(--border-subtle)" }}
                        >
                          <button
                            type="button"
                            disabled={isStreaming}
                            onClick={() =>
                              void sendMessage({
                                content: "",
                                regenerate: true,
                                targetUserMsgId: prevUserId!,
                                cotEnabled,
                              })
                            }
                            title={t(lang, "play.regenTooltip")}
                            className="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 disabled:opacity-40 hover:opacity-90"
                            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                          >
                            <RotateCcw className="h-3 w-3" />
                            {t(lang, "play.regen")}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {engineDiagnosis && (!engineDiagnosisChatId || engineDiagnosisChatId === activeChatId) && (
            <DiagnosisCard diagnosis={engineDiagnosis} />
          )}
        </div>

        {/* Bottom Input Dock */}
        <div className="border-t px-2.5 sm:px-4 py-2 sm:py-3" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}>
          <div className="mx-auto max-w-3xl space-y-2">
            {displayMessages.length > 0 && (activeProj?.quick_replies?.length ?? 0) > 0 && (
              <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
                {(activeProj?.quick_replies || []).map((rawQr, idx) => {
                  const qr =
                    typeof rawQr === "string"
                      ? { id: `qr_${idx}`, label: rawQr.slice(0, 16), content: rawQr, auto_send: true }
                      : rawQr;
                  if (!qr?.content?.trim() && !qr?.label?.trim()) return null;
                  return (
                    <button
                      key={qr.id || idx}
                      type="button"
                      disabled={isStreaming}
                      onClick={() => {
                        const txt = (qr.content || qr.label || "").trim();
                        if (!txt) return;
                        if (qr.auto_send !== false) {
                          void handleSend(txt);
                        } else {
                          setInput((prev) => (prev ? `${prev}\n${txt}` : txt));
                          textareaRef.current?.focus();
                        }
                      }}
                      className="inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition hover:opacity-90 disabled:opacity-45"
                      style={{
                        borderColor: "var(--border-subtle)",
                        background: "var(--bg-input)",
                        color: "var(--text-secondary)",
                      }}
                      title={qr.content || qr.label}
                    >
                      <Zap className="h-3 w-3 shrink-0" style={{ color: "var(--accent)" }} />
                      <span>{qr.label || qr.content}</span>
                    </button>
                  );
                })}
              </div>
            )}
            <div
              onDragOver={(e) => {
                if (e.dataTransfer?.types?.includes("Files")) e.preventDefault();
              }}
              onDrop={handleComposerDrop}
              className="rounded-2xl border transition focus-within:border-[var(--accent)]"
              style={{
                background: "var(--bg-input)",
                borderColor: "var(--border-strong)",
              }}
            >
              {(selectedImgs.length > 0 || selectedVideos.length > 0 || selectedCards.length > 0 || uploadingVideo) && (
                <div
                  className="flex flex-wrap items-center gap-2 border-b px-3 py-2.5"
                  style={{ borderColor: "var(--border-subtle)" }}
                >
                  {selectedCards.map((c) => (
                    <div
                      key={c.id}
                      className="inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px]"
                      style={{ borderColor: "var(--accent)", background: "var(--accent-soft)", color: "var(--accent)" }}
                    >
                      <Users className="h-3 w-3 shrink-0" />
                      <span className="max-w-[110px] truncate font-medium">{c.name}</span>
                      <button
                        type="button"
                        onClick={() => setSelectedCards((prev) => prev.filter((x) => x.id !== c.id))}
                        className="rounded-full p-0.5 hover:opacity-75"
                        title="移除角色卡"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </div>
                  ))}
                  {selectedImgs.map((im, idx) => (
                    <div key={`img-${idx}`} className="relative group">
                      <img
                        src={im}
                        alt=""
                        className="h-14 w-14 rounded-lg border object-cover"
                        style={{ borderColor: "var(--border-subtle)" }}
                      />
                      <button
                        type="button"
                        onClick={() => setSelectedImgs((prev) => prev.filter((_, i) => i !== idx))}
                        className="absolute -right-1.5 -top-1.5 flex h-4 w-4 items-center justify-center rounded-full shadow"
                        style={{ background: "var(--bg-panel)", color: "var(--text-primary)", border: "1px solid var(--border-strong)" }}
                        title="移除图片"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </div>
                  ))}
                  {selectedVideos.map((vid, idx) => (
                    <div
                      key={vid.id}
                      className="relative flex items-center gap-2 rounded-lg border px-2 py-1 text-[11px]"
                      style={{ borderColor: "var(--accent)", background: "var(--bg-panel)" }}
                    >
                      {vid.poster ? (
                        <img src={vid.poster} alt="" className="h-10 w-14 rounded object-cover" />
                      ) : (
                        <div className="flex h-10 w-14 items-center justify-center rounded" style={{ background: "var(--bg-elevated)" }}>
                          <Film className="h-4 w-4" style={{ color: "var(--accent)" }} />
                        </div>
                      )}
                      <div className="max-w-[155px] min-w-0 pr-4">
                        <div className="truncate font-medium">{vid.filename}</div>
                        <div className="text-[10px] truncate" style={{ color: "var(--text-muted)" }}>
                          {vid.durationSec ? `${vid.durationSec}s · ` : ""}
                          {vid.frameCount > 0 ? `已抽 ${vid.frameCount} 帧` : "视频"}
                          {vid.hasAudio ? (vid.audioTranscript ? " · 音频已转写" : " · 含音轨") : ""}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setSelectedVideos((prev) => prev.filter((_, i) => i !== idx))}
                        className="absolute -right-1.5 -top-1.5 flex h-4 w-4 items-center justify-center rounded-full shadow"
                        style={{ background: "var(--bg-panel)", color: "var(--text-primary)", border: "1px solid var(--border-strong)" }}
                        title="移除视频"
                      >
                        <X className="h-2.5 w-2.5" />
                      </button>
                    </div>
                  ))}
                  {uploadingVideo && (
                    <span className="text-[11px]" style={{ color: "var(--accent)" }}>
                      正在压缩转码、抽帧并识别音频...
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedImgs([]);
                      setSelectedVideos([]);
                      setSelectedCards([]);
                    }}
                    className="ml-auto text-[11px] hover:underline"
                    style={{ color: "var(--text-muted)" }}
                  >
                    清空 ({selectedImgs.length + selectedVideos.length + selectedCards.length})
                  </button>
                </div>
              )}

              <input ref={imgInputRef} type="file" accept="image/*" multiple className="hidden" onChange={handleImagePick} />
              <input
                ref={vidInputRef}
                type="file"
                accept="video/mp4,video/webm,video/quicktime,video/ogg,.mp4,.webm,.mov,.m4v"
                multiple
                disabled={uploadingVideo}
                className="hidden"
                onChange={handleVideoPick}
              />
              <input
                ref={importChatInputRef}
                type="file"
                accept="application/json,.json"
                className="hidden"
                onChange={handleImportChatFile}
              />

              <textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onPaste={handleTextareaPaste}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey && !(e.nativeEvent as any).isComposing) {
                    e.preventDefault();
                    if (!isStreaming) handleSend();
                  }
                }}
                rows={2}
                placeholder={t(lang, "play.inputPlaceholder")}
                className="w-full resize-none bg-transparent px-3 sm:px-3.5 pt-2.5 sm:pt-3 pb-1.5 sm:pb-2 text-sm leading-relaxed outline-none"
                style={{ color: "var(--text-primary)" }}
              />

              <div
                className="flex flex-wrap items-center justify-between gap-1.5 sm:gap-2 border-t px-2 sm:px-3 py-1.5 sm:py-2 text-[11px] sm:text-xs"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <ComposerPlusMenu
                    open={plusMenuOpen}
                    onOpenChange={setPlusMenuOpen}
                    experienceMode={experienceMode}
                    disabled={!activeChat || isStreaming}
                    uploadingVideo={uploadingVideo}
                    summarizing={summarizing}
                    hasSummary={Boolean(activeChat?.summary?.trim())}
                    hasAuthorNote={Boolean(activeChat?.author_note?.content?.trim()) && activeChat?.author_note?.enabled !== false}
                    selectedCardsCount={selectedCards.length}
                    cotEnabled={cotEnabled}
                    historyOptEnabled={currentHistoryOptEnabled}
                    historyOptSavedTokens={activeChat?.history_opt_saved_tokens || 0}
                    contextTokensEst={activeChat?.context_tokens_est || 0}
                    maxContextTokens={activeChat?.max_context_tokens || 98304}
                    contextClampedByEngine={Boolean(activeChat?.context_clamped_by_engine)}
                    summarizedCount={activeChat?.summarized_count || 0}
                    onPickImage={() => imgInputRef.current?.click()}
                    onPickVideo={() => vidInputRef.current?.click()}
                    onOpenGallery={() => setActiveModal("gallery")}
                    onOpenCards={() => setActiveModal("cards")}
                    onOpenSummary={() => setActiveModal("summary")}
                    onOpenAuthorNote={() => setActiveModal("authorNote")}
                    onToggleCot={() => setCotEnabled((v) => !v)}
                    onToggleHistoryOpt={() => void handleToggleHistoryOpt()}
                    onCompressContext={() => void handleCompressContext(false)}
                  />
                  {!cotEnabled && (
                    <span
                      className="rounded-lg border px-1.5 py-0.5 text-[10px]"
                      style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}
                    >
                      {t(lang, "play.cotOff")}
                    </span>
                  )}
                  {experienceMode === "pro" && selectedCards.length > 0 && (
                    <span
                      className="rounded-lg px-1.5 py-0.5 text-[10px]"
                      style={{ background: "var(--accent-soft)", color: "var(--accent)" }}
                    >
                      {t(lang, "play.charsLabel")}×{selectedCards.length}
                    </span>
                  )}
                </div>

                <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
                  {input.length > 0 && (
                    <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {input.length} {t(lang, "play.words")}
                    </span>
                  )}
                  {experienceMode === "pro" && (
                    <button
                      type="button"
                      onClick={() => setComposerExpanded((v) => !v)}
                      className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] hover:opacity-80"
                      style={{
                        borderColor: composerExpanded ? "var(--accent)" : "var(--border-subtle)",
                        color: composerExpanded ? "var(--accent)" : "var(--text-muted)",
                      }}
                      title={composerExpanded ? t(lang, "play.collapse") : t(lang, "play.expand")}
                    >
                      {composerExpanded ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
                      <span className="hidden sm:inline">{composerExpanded ? t(lang, "play.collapse") : t(lang, "play.expand")}</span>
                    </button>
                  )}
                  {isStreaming ? (
                    <button
                      type="button"
                      onClick={() => void stopGeneration(activeChatId || undefined)}
                      className="inline-flex h-7 sm:h-8 items-center gap-1.5 rounded-lg px-3 sm:px-3.5 text-xs font-medium"
                      style={{ background: "var(--danger)", color: "#fff" }}
                    >
                      <Square className="h-3.5 w-3.5" />
                      {t(lang, "play.stop")}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleSend()}
                      className="inline-flex h-7 sm:h-8 items-center gap-1.5 rounded-lg px-3 sm:px-3.5 text-xs font-medium"
                      style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
                    >
                      <Send className="h-3.5 w-3.5" />
                      {t(lang, "play.send")}
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {showInspector && (
        <InspectorDrawer
          onClose={() => setShowInspector(false)}
          requestedTab={inspectorRequestedTab}
          onRequestedTabHandled={() => setInspectorRequestedTab(null)}
        />
      )}

      {activeModal === "promptLog" && activeChat && (
        <PromptLogModal chatId={activeChat.id} onClose={() => setActiveModal(null)} />
      )}
      {activeModal === "summary" && activeChat && (
        <SummaryModal
          chat={activeChat}
          summarizing={summarizing}
          onCompress={handleCompressContext}
          onSaved={() => selectChat(activeChat.id)}
          onClose={() => setActiveModal(null)}
        />
      )}
      {activeModal === "gallery" && (
        <GalleryPickerModal
          onPickImage={(url) => setSelectedImgs((prev) => [...prev, url])}
          onPickVideo={handlePickGalleryVideo}
          onClose={() => setActiveModal(null)}
        />
      )}
      {activeModal === "cards" && (
        <CharCardPickerModal
          cards={cards}
          selected={selectedCards}
          onChange={setSelectedCards}
          onClose={() => setActiveModal(null)}
        />
      )}
      {activeModal === "authorNote" && activeChat && (
        <AuthorNoteModal
          chat={activeChat}
          onSaved={() => selectChat(activeChat.id)}
          onClose={() => setActiveModal(null)}
        />
      )}
    </div>
  );
}
