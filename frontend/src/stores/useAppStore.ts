import { create } from "zustand";
import { apiFetch, streamSSE } from "../api/client";
import type {
  AdvancedScenarioSummary,
  AppTab,
  BranchNode,
  CharacterCard,
  ChatFull,
  ChatSummary,
  DiceRollResult,
  EngineDiagnosis,
  ExperienceMode,
  HardwareSnapshot,
  LangId,
  LocalModelMeta,
  ProjectData,
  PromptPreset,
  ProviderPreset,
  ThemeId,
  UserSettings,
} from "../types/api";

const bc = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("easy-trpg-sync") : null;

export interface ChatStreamEntry {
  replaceMsgId: string | null;
  text: string;
  status: string;
  liveAutoDiceRoll: DiceRollResult | null;
  abort: AbortController;
}

interface AppState {
  initialized: boolean;
  activeTab: AppTab;
  experienceMode: ExperienceMode;
  theme: ThemeId;
  lang: LangId;
  showOnboarding: boolean;
  toastMsg: string;

  settings: UserSettings | null;
  hardware: HardwareSnapshot | null;
  providerPresets: ProviderPreset[];
  localModels: LocalModelMeta[];
  remoteModels: string[];
  favoriteModels: string[];

  projects: ProjectData[];
  exploreApps: ProjectData[];
  advancedScenarios: AdvancedScenarioSummary[];
  activeProjectId: string;

  chats: ChatSummary[];
  activeChat: ChatFull | null;
  branchTree: BranchNode[];

  cards: CharacterCard[];
  presets: PromptPreset[];

  streamingByChat: Record<string, ChatStreamEntry>;
  lastCacheHitTokens: number;
  engineDiagnosis: EngineDiagnosis | null;
  engineDiagnosisChatId: string | null;

  initApp: () => Promise<void>;
  setTab: (tab: AppTab) => void;
  setExperienceMode: (mode: ExperienceMode) => Promise<void>;
  setTheme: (theme: ThemeId) => Promise<void>;
  setLang: (lang: LangId) => Promise<void>;
  dismissOnboarding: () => Promise<void>;
  openOnboarding: () => void;
  notify: (msg: string) => void;
  clearDiagnosis: () => void;

  refreshModels: () => Promise<void>;
  refreshProjectsAndExplore: () => Promise<void>;
  refreshChats: (projectId?: string) => Promise<void>;
  selectProject: (projectId: string) => Promise<void>;
  selectChat: (chatId: string) => Promise<void>;
  createNewChat: (projectId?: string, openingContent?: string) => Promise<string | null>;
  installExploreCampaign: (appId: string) => Promise<void>;
  launchAdvancedScenario: (scenarioId: string, openingId?: string) => Promise<void>;
  saveSettingsPatch: (patch: Partial<UserSettings>) => Promise<UserSettings>;

  sendMessage: (opts: {
    content: string;
    images?: string[];
    videos?: Array<{ id: string; url: string; frames: string[] }>;
    cards?: CharacterCard[];
    regenerate?: boolean;
    targetUserMsgId?: string;
    diceRoll?: DiceRollResult;
    cotEnabled?: boolean;
  }) => Promise<void>;
  stopGeneration: (chatId?: string) => Promise<void>;
  triggerSwipeGenerate: (msgId: string) => Promise<void>;
  switchSwipe: (msgId: string, swipeIdx: number) => Promise<void>;
  checkoutBranchNode: (nodeId: string) => Promise<void>;
  triggerGroupTurn: (cardId?: string) => Promise<void>;
  handleDiagnosisAction: (action: string) => Promise<void>;
}

export const useAppStore = create<AppState>((set, get) => {
  let selectChatSeq = 0;

  const setChatStream = (chatId: string, entry: ChatStreamEntry) => {
    set((s) => ({
      streamingByChat: { ...s.streamingByChat, [chatId]: entry },
    }));
  };

  const patchChatStream = (
    chatId: string,
    ctrl: AbortController,
    updater: (prev: ChatStreamEntry) => ChatStreamEntry
  ) => {
    set((s) => {
      const prev = s.streamingByChat[chatId];
      if (!prev || prev.abort !== ctrl) return s;
      return {
        streamingByChat: { ...s.streamingByChat, [chatId]: updater(prev) },
      };
    });
  };

  const clearChatStream = (chatId: string, ctrl?: AbortController) => {
    set((s) => {
      const prev = s.streamingByChat[chatId];
      if (!prev || (ctrl && prev.abort !== ctrl)) return s;
      const next = { ...s.streamingByChat };
      delete next[chatId];
      return { streamingByChat: next };
    });
  };

  const pollUntilGenerationComplete = async (chatId: string, ctrl: AbortController): Promise<boolean> => {
    let consecutiveNetErrs = 0;
    for (let i = 0; i < 240; i++) {
      if (ctrl.signal.aborted) return false;
      try {
        const latest = await apiFetch<ChatFull>(`/api/chats/${chatId}`);
        consecutiveNetErrs = 0;
        if (ctrl.signal.aborted) return false;

        if (latest.is_generating) {
          patchChatStream(chatId, ctrl, (prev) => ({
            ...prev,
            text: typeof latest.partial_text === "string" ? latest.partial_text : prev.text,
            status:
              latest.generating_status ||
              (latest.partial_text
                ? ""
                : get().lang === "en-US"
                ? "Syncing background generation..."
                : "连接波动，正在同步后台生成..."),
          }));
          await new Promise((r) => setTimeout(r, 1200));
          continue;
        }

        if (ctrl.signal.aborted) return false;
        clearChatStream(chatId, ctrl);
        if (latest.last_error) {
          if (latest.last_error.diagnosis) {
            if (get().activeChat?.id === chatId) {
              set({ engineDiagnosis: latest.last_error.diagnosis, engineDiagnosisChatId: chatId });
            }
          } else if (get().activeChat?.id === chatId) {
            get().notify(latest.last_error.error || (get().lang === "en-US" ? "Generation failed" : "生成失败"));
          }
        }

        if (get().activeChat?.id === chatId) {
          const treeRes = await apiFetch<{ nodes: BranchNode[] }>(`/api/chats/${chatId}/tree`).catch(() => ({ nodes: [] as BranchNode[] }));
          if (ctrl.signal.aborted) return false;
          if (get().activeChat?.id === chatId) {
            set({
              activeChat: latest,
              branchTree: treeRes.nodes || [],
            });
          }
        }
        if (latest.project_id === get().activeProjectId) {
          await get().refreshChats(get().activeProjectId).catch(() => {});
        }
        return true;
      } catch {
        consecutiveNetErrs += 1;
        if (consecutiveNetErrs > 5) return false;
        await new Promise((r) => setTimeout(r, 1500));
      }
    }
    return false;
  };

  return {
  initialized: false,
  activeTab: "play",
  experienceMode: "simple",
  theme: "lamplight-dark",
  lang: "zh-CN",
  showOnboarding: false,
  toastMsg: "",

  settings: null,
  hardware: null,
  providerPresets: [],
  localModels: [],
  remoteModels: [],
  favoriteModels: [],

  projects: [],
  exploreApps: [],
  advancedScenarios: [],
  activeProjectId: "proj_fast_trpg",

  chats: [],
  activeChat: null,
  branchTree: [],

  cards: [],
  presets: [],

  streamingByChat: {},
  lastCacheHitTokens: 0,
  engineDiagnosis: null,
  engineDiagnosisChatId: null,

  notify: (msg: string) => {
    set({ toastMsg: msg });
    setTimeout(() => {
      if (get().toastMsg === msg) set({ toastMsg: "" });
    }, 3200);
  },

  clearDiagnosis: () => set({ engineDiagnosis: null, engineDiagnosisChatId: null }),

  initApp: async () => {
    try {
      const [settings, modelsRes, projectsRes, exploreRes, scenariosRes, cardsRes, presetsRes, provPresets] =
        await Promise.all([
          apiFetch<UserSettings>("/api/settings"),
          apiFetch<any>("/api/models"),
          apiFetch<ProjectData[]>("/api/projects"),
          apiFetch<any>("/api/explore"),
          apiFetch<any>("/api/trpg/scenarios"),
          apiFetch<CharacterCard[]>("/api/character_cards"),
          apiFetch<any>("/api/presets"),
          apiFetch<any>("/api/providers/presets"),
        ]);

      const theme: ThemeId = (settings.theme as ThemeId) || "lamplight-dark";
      const lang: LangId = (settings.language as LangId) || "zh-CN";
      const experienceMode: ExperienceMode = settings.experience_mode === "pro" ? "pro" : "simple";
      document.documentElement.setAttribute("data-theme", theme);

      const localModels: LocalModelMeta[] = modelsRes.local_models || [];
      const remoteModels: string[] = modelsRes.models || [];
      const activeProjId =
        settings.active_project_id && projectsRes.some((p) => p.id === settings.active_project_id)
          ? settings.active_project_id
          : projectsRes[0]?.id || "proj_fast_trpg";

      // Show onboarding ONLY when user hasn't finished it AND has neither local models nor remote models/key
      const hasAnyBrain = localModels.length > 0 || remoteModels.length > 0 || Boolean(settings.has_api_key);
      const shouldOnboard = !settings.onboarding_completed && !hasAnyBrain;

      set({
        initialized: true,
        settings,
        theme,
        lang,
        experienceMode,
        hardware: modelsRes.hardware || null,
        localModels,
        remoteModels,
        favoriteModels: modelsRes.favorite_models || [],
        providerPresets: provPresets.presets || [],
        projects: projectsRes,
        exploreApps: exploreRes.apps || [],
        advancedScenarios: scenariosRes?.scenarios || [],
        activeProjectId: activeProjId,
        cards: cardsRes || [],
        presets: presetsRes.presets || [],
        showOnboarding: shouldOnboard,
      });

      await get().refreshChats(activeProjId);
      const chats = get().chats;
      if (chats.length > 0) {
        await get().selectChat(chats[0].id);
      }

      if (bc) {
        bc.onmessage = (ev) => {
          if (ev.data?.type === "sync_chats") {
            get().refreshChats(get().activeProjectId);
          } else if (ev.data?.type === "sync_projects") {
            get().refreshProjectsAndExplore();
          }
        };
      }
    } catch (err: any) {
      set({ initialized: true });
      get().notify(`初始化失败: ${err?.message || err}`);
    }
  },

  setTab: (tab) => set({ activeTab: tab }),

  setExperienceMode: async (mode) => {
    set({ experienceMode: mode });
    if (mode === "simple" && (get().activeTab === "studio" || get().activeTab === "settings")) {
      set({ activeTab: "play" });
    }
    const isEn = get().lang === "en-US";
    get().notify(
      mode === "simple"
        ? isEn
          ? "Switched to Simple Mode"
          : "已切换至简单模式（纯净沉浸）"
        : isEn
        ? "Switched to Pro Mode"
        : "已切换至专业模式（全功能工坊）"
    );
    await get().saveSettingsPatch({ experience_mode: mode });
  },

  setTheme: async (theme) => {
    document.documentElement.setAttribute("data-theme", theme);
    set({ theme });
    await get().saveSettingsPatch({ theme });
  },

  setLang: async (lang) => {
    set({ lang });
    await get().saveSettingsPatch({ language: lang });
    try {
      const [projects, explore, scenariosRes, cards, chats] = await Promise.all([
        apiFetch<ProjectData[]>("/api/projects"),
        apiFetch<any>(`/api/explore?lang=${encodeURIComponent(lang)}`),
        apiFetch<any>(`/api/trpg/scenarios?lang=${encodeURIComponent(lang)}`),
        apiFetch<CharacterCard[]>("/api/character_cards"),
        apiFetch<ChatSummary[]>(`/api/chats?project_id=${encodeURIComponent(get().activeProjectId)}`),
      ]);
      set({
        projects,
        exploreApps: explore.apps || [],
        advancedScenarios: scenariosRes?.scenarios || [],
        cards: cards || [],
        chats: chats || [],
      });
      const curChat = get().activeChat;
      if (curChat) {
        await get().selectChat(curChat.id);
      }
      if (bc) {
        bc.postMessage({ type: "sync_projects" });
      }
    } catch {
      /* ignore background refresh failure */
    }
    get().notify(lang === "en-US" ? "Switched to English" : "已切换为简体中文");
  },

  dismissOnboarding: async () => {
    set({ showOnboarding: false });
    await get().saveSettingsPatch({ onboarding_completed: true });
  },

  openOnboarding: () => set({ showOnboarding: true }),

  saveSettingsPatch: async (patch) => {
    const res = await apiFetch<any>("/api/settings", {
      method: "POST",
      body: JSON.stringify(patch),
    });
    const updated = res.settings || res;
    set({ settings: updated });
    return updated;
  },

  refreshModels: async () => {
    const res = await apiFetch<any>("/api/models");
    set({
      localModels: res.local_models || [],
      remoteModels: res.models || [],
      favoriteModels: res.favorite_models || [],
      hardware: res.hardware || get().hardware,
    });
  },

  refreshProjectsAndExplore: async () => {
    const [projects, explore, scenariosRes] = await Promise.all([
      apiFetch<ProjectData[]>("/api/projects"),
      apiFetch<any>("/api/explore"),
      apiFetch<any>("/api/trpg/scenarios"),
    ]);
    set({
      projects,
      exploreApps: explore.apps || [],
      advancedScenarios: scenariosRes?.scenarios || [],
    });
  },

  refreshChats: async (projectId) => {
    const pid = projectId ?? get().activeProjectId;
    const chats = await apiFetch<ChatSummary[]>(`/api/chats?project_id=${encodeURIComponent(pid)}`);
    set({ chats });
  },

  selectProject: async (projectId) => {
    set({ activeProjectId: projectId, activeChat: null, branchTree: [] });
    await get().saveSettingsPatch({ active_project_id: projectId });
    await get().refreshChats(projectId);
    const list = get().chats;
    if (list.length > 0) {
      await get().selectChat(list[0].id);
    }
  },

  selectChat: async (chatId) => {
    const mySeq = ++selectChatSeq;
    const [chat, treeRes] = await Promise.all([
      apiFetch<ChatFull>(`/api/chats/${chatId}`),
      apiFetch<{ active_node_id: string; nodes: BranchNode[] }>(`/api/chats/${chatId}/tree`),
    ]);
    if (mySeq !== selectChatSeq) return;
    if (!chat.is_generating) {
      clearChatStream(chatId);
    }
    set((s) => ({
      activeChat: chat,
      branchTree: treeRes.nodes || [],
      ...(s.engineDiagnosisChatId !== chatId
        ? { engineDiagnosis: null, engineDiagnosisChatId: null }
        : {}),
    }));
    if (chat.is_generating && !get().streamingByChat[chatId]) {
      const pollCtrl = new AbortController();
      setChatStream(chatId, {
        replaceMsgId: null,
        text: chat.partial_text || "",
        status: chat.generating_status || (get().lang === "en-US" ? "Generating in background..." : "后台生成中..."),
        liveAutoDiceRoll: null,
        abort: pollCtrl,
      });
      void (async () => {
        try {
          await pollUntilGenerationComplete(chatId, pollCtrl);
        } finally {
          clearChatStream(chatId, pollCtrl);
        }
      })();
    }
  },

  createNewChat: async (projectId, openingContent) => {
    const pid = projectId || get().activeProjectId;
    const chat = await apiFetch<ChatFull>("/api/chats", {
      method: "POST",
      body: JSON.stringify({
        project_id: pid,
        include_opening: Boolean(openingContent),
        opening_content: openingContent || "",
      }),
    });
    await get().refreshChats(pid);
    await get().selectChat(chat.id);
    bc?.postMessage({ type: "sync_chats" });
    return chat.id;
  },

  installExploreCampaign: async (appId) => {
    const res = await apiFetch<any>("/api/explore/install", {
      method: "POST",
      body: JSON.stringify({ app_id: appId }),
    });
    await get().refreshProjectsAndExplore();
    const cards = await apiFetch<CharacterCard[]>("/api/character_cards");
    set({ cards, activeProjectId: res.project.id, activeTab: "play" });
    await get().refreshChats(res.project.id);
    if (res.chat_id) {
      await get().selectChat(res.chat_id);
    }
    bc?.postMessage({ type: "sync_projects" });
    get().notify(`已进入剧本「${res.project.name}」`);
  },

  launchAdvancedScenario: async (scenarioId, openingId) => {
    const curProjId = get().activeProjectId;
    if (curProjId !== "proj_default") {
      set({ activeProjectId: "proj_default" });
      await get().saveSettingsPatch({ active_project_id: "proj_default" });
    }
    const curChat = get().activeChat;
    let targetChatId = "";
    if (
      curChat &&
      curChat.project_id === "proj_default" &&
      (curChat.messages || []).length === 0
    ) {
      const res = await apiFetch<any>(`/api/chats/${curChat.id}/apply_scenario`, {
        method: "POST",
        body: JSON.stringify({ scenario_id: scenarioId, opening_id: openingId || "" }),
      });
      targetChatId = res.chat?.id || curChat.id;
    } else {
      const created = await apiFetch<ChatFull>("/api/chats", {
        method: "POST",
        body: JSON.stringify({
          project_id: "proj_default",
          scenario_id: scenarioId,
          opening_id: openingId || "",
        }),
      });
      targetChatId = created.id;
    }
    const [cards] = await Promise.all([
      apiFetch<CharacterCard[]>("/api/character_cards"),
      get().refreshChats("proj_default"),
    ]);
    set({ cards });
    if (targetChatId) {
      await get().selectChat(targetChatId);
    }
    bc?.postMessage({ type: "sync_chats" });
    const sc = get().advancedScenarios.find((s) => s.id === scenarioId);
    const scName = sc?.name || scenarioId;
    get().notify(get().lang === "en-US" ? `Loaded campaign "${scName}"` : `已载入剧本「${scName}」`);
  },

  sendMessage: async ({ content, images, videos, cards, regenerate, targetUserMsgId, diceRoll, cotEnabled }) => {
    let chat = get().activeChat;
    if (!chat) {
      const cid = await get().createNewChat();
      if (!cid) return;
      chat = get().activeChat;
      if (!chat) return;
    }

    const targetChatId = chat.id;
    const targetProjectId = chat.project_id;
    let replaceMsgId: string | null = null;
    if (regenerate) {
      const msgs = chat.messages || [];
      let uIdx = -1;
      if (targetUserMsgId) {
        uIdx = msgs.findIndex((m) => m.id === targetUserMsgId);
      } else {
        for (let i = msgs.length - 1; i >= 0; i -= 1) {
          if (msgs[i].role === "user") {
            uIdx = i;
            break;
          }
        }
      }
      if (uIdx >= 0 && msgs[uIdx + 1]?.role === "assistant") {
        replaceMsgId = msgs[uIdx + 1].id;
      }
    }

    get().streamingByChat[targetChatId]?.abort.abort();
    const ctrl = new AbortController();
    setChatStream(targetChatId, {
      replaceMsgId,
      text: "",
      status: get().lang === "en-US" ? "Preparing..." : "准备中...",
      liveAutoDiceRoll: null,
      abort: ctrl,
    });
    if (get().engineDiagnosisChatId === targetChatId) {
      set({ engineDiagnosis: null, engineDiagnosisChatId: null });
    }

    const videoList = videos || [];
    const videoUrls = videoList.map((v) => v.url);
    const videoIds = videoList.map((v) => v.id);
    const videoFrameImages = videoList.flatMap((v) => v.frames || []).slice(0, 36);

    // Optimistic append user message for instant UI feedback
    if (!regenerate && (content.trim() || (images && images.length > 0) || videoUrls.length > 0)) {
      const optMsg = {
        id: "tmp_" + Date.now(),
        role: "user" as const,
        content: content.trim() || (videoUrls.length > 0 ? "【附带视频】" : "【附带图片】"),
        images: images || [],
        videos: videoUrls,
        dice_rolls: diceRoll ? [diceRoll] : [],
        timestamp: Date.now() / 1000,
      };
      if (get().activeChat?.id === targetChatId) {
        set((s) =>
          s.activeChat?.id === targetChatId
            ? { activeChat: { ...s.activeChat, messages: [...s.activeChat.messages, optMsg] } }
            : s
        );
      }
    }

    let receivedDone = false;
    let receivedError = false;
    try {
      await streamSSE(
        "/api/chat/stream",
        {
          chat_id: targetChatId,
          content,
          model: get().settings?.model || chat.model || "",
          images_base64: images || [],
          video_ids: videoIds,
          video_frame_images: videoFrameImages,
          character_cards: cards || [],
          regenerate: Boolean(regenerate),
          target_user_msg_id: targetUserMsgId,
          dice_roll: diceRoll,
          ...(typeof cotEnabled === "boolean" ? { cot_enabled: cotEnabled } : {}),
        },
        (ev) => {
          if (ev.status) {
            patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, status: String(ev.status) }));
          } else if (ev.dice_roll) {
            patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, liveAutoDiceRoll: ev.dice_roll as DiceRollResult }));
          } else if (ev.chunk) {
            patchChatStream(targetChatId, ctrl, (prev) => ({
              ...prev,
              text: prev.text + String(ev.chunk),
              status: "",
            }));
          } else if (typeof ev.replace === "string") {
            patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, text: ev.replace }));
          } else if (ev.error) {
            receivedError = true;
            if (ev.diagnosis) {
              if (get().activeChat?.id === targetChatId) {
                set({ engineDiagnosis: ev.diagnosis as EngineDiagnosis, engineDiagnosisChatId: targetChatId });
              }
            } else {
              get().notify(String(ev.error));
            }
          } else if (ev.done) {
            receivedDone = true;
            set({ lastCacheHitTokens: Number(ev.cache_read_tokens || 0) });
            if (ev.auto_summarize_scheduled) {
              window.setTimeout(() => {
                const st = get();
                if (!st.streamingByChat[targetChatId] && st.activeChat?.id === targetChatId) {
                  void st.selectChat(targetChatId);
                }
              }, 4500);
            }
          }
        },
        ctrl.signal
      );
      if (!receivedDone && !receivedError && !ctrl.signal.aborted) {
        await pollUntilGenerationComplete(targetChatId, ctrl);
      } else {
        clearChatStream(targetChatId, ctrl);
        if (get().activeChat?.id === targetChatId) {
          await get().selectChat(targetChatId);
        }
        if (targetProjectId === get().activeProjectId) {
          await get().refreshChats(get().activeProjectId);
        }
      }
      bc?.postMessage({ type: "sync_chats" });
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        const recovered = !receivedDone && !receivedError ? await pollUntilGenerationComplete(targetChatId, ctrl) : false;
        if (!recovered && get().activeChat?.id === targetChatId) {
          get().notify(err?.message || "连接已断开，请重试");
        }
      }
    } finally {
      clearChatStream(targetChatId, ctrl);
    }
  },

  stopGeneration: async (chatId) => {
    const cid = chatId || get().activeChat?.id;
    if (!cid) return;
    get().streamingByChat[cid]?.abort.abort();
    clearChatStream(cid);
    await apiFetch(`/api/chats/${cid}/stop`, { method: "POST" }).catch(() => {});
    if (get().activeChat?.id === cid) {
      await get().selectChat(cid).catch(() => {});
    }
  },

  triggerSwipeGenerate: async (msgId) => {
    const chat = get().activeChat;
    if (!chat) return;
    const targetChatId = chat.id;
    get().streamingByChat[targetChatId]?.abort.abort();
    const ctrl = new AbortController();
    setChatStream(targetChatId, {
      replaceMsgId: msgId,
      text: "",
      status: get().lang === "en-US" ? "Generating alternate..." : "正在生成新候选回复...",
      liveAutoDiceRoll: null,
      abort: ctrl,
    });
    if (get().engineDiagnosisChatId === targetChatId) {
      set({ engineDiagnosis: null, engineDiagnosisChatId: null });
    }
    let receivedDone = false;
    let receivedError = false;
    try {
      await streamSSE(
        `/api/chats/${targetChatId}/messages/${msgId}/swipe`,
        { model: get().settings?.model || chat.model || "" },
        (ev) => {
          if (ev.status) patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, status: String(ev.status) }));
          else if (ev.dice_roll) patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, liveAutoDiceRoll: ev.dice_roll as DiceRollResult }));
          else if (ev.chunk) patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, text: prev.text + String(ev.chunk), status: "" }));
          else if (typeof ev.replace === "string") patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, text: ev.replace }));
          else if (ev.error) {
            receivedError = true;
            if (ev.diagnosis) {
              if (get().activeChat?.id === targetChatId) {
                set({ engineDiagnosis: ev.diagnosis as EngineDiagnosis, engineDiagnosisChatId: targetChatId });
              }
            } else get().notify(String(ev.error));
          } else if (ev.done) {
            receivedDone = true;
          }
        },
        ctrl.signal
      );
      if (!receivedDone && !receivedError && !ctrl.signal.aborted) {
        await pollUntilGenerationComplete(targetChatId, ctrl);
      } else {
        clearChatStream(targetChatId, ctrl);
        if (get().activeChat?.id === targetChatId) {
          await get().selectChat(targetChatId);
        }
      }
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        const recovered = !receivedDone && !receivedError ? await pollUntilGenerationComplete(targetChatId, ctrl) : false;
        if (!recovered && get().activeChat?.id === targetChatId) get().notify(err?.message || "连接已断开，请重试");
      }
    } finally {
      clearChatStream(targetChatId, ctrl);
    }
  },

  switchSwipe: async (msgId, swipeIdx) => {
    const chat = get().activeChat;
    if (!chat) return;
    const res = await apiFetch<any>(`/api/chats/${chat.id}/messages/${msgId}/active_swipe`, {
      method: "PUT",
      body: JSON.stringify({ swipe_idx: swipeIdx }),
    });
    if (res.chat) set({ activeChat: res.chat });
  },

  checkoutBranchNode: async (nodeId) => {
    const chat = get().activeChat;
    if (!chat) return;
    const res = await apiFetch<any>(`/api/chats/${chat.id}/checkout`, {
      method: "POST",
      body: JSON.stringify({ node_id: nodeId }),
    });
    set({ activeChat: res.chat, branchTree: res.tree?.nodes || [] });
  },

  triggerGroupTurn: async (cardId) => {
    const chat = get().activeChat;
    if (!chat) return;
    const targetChatId = chat.id;
    get().streamingByChat[targetChatId]?.abort.abort();
    const ctrl = new AbortController();
    setChatStream(targetChatId, {
      replaceMsgId: null,
      text: "",
      status: get().lang === "en-US" ? "Partner thinking..." : "队友思考中...",
      liveAutoDiceRoll: null,
      abort: ctrl,
    });
    let receivedDone = false;
    let receivedError = false;
    try {
      await streamSSE(
        `/api/chats/${targetChatId}/group_turn`,
        { card_id: cardId || "", model: get().settings?.model || chat.model || "" },
        (ev) => {
          if (ev.status) patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, status: String(ev.status) }));
          else if (ev.dice_roll) patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, liveAutoDiceRoll: ev.dice_roll as DiceRollResult }));
          else if (ev.chunk) patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, text: prev.text + String(ev.chunk), status: "" }));
          else if (typeof ev.replace === "string") patchChatStream(targetChatId, ctrl, (prev) => ({ ...prev, text: ev.replace }));
          else if (ev.error) {
            receivedError = true;
            get().notify(String(ev.error));
          } else if (ev.done) {
            receivedDone = true;
          }
        },
        ctrl.signal
      );
      if (!receivedDone && !receivedError && !ctrl.signal.aborted) {
        await pollUntilGenerationComplete(targetChatId, ctrl);
      } else {
        clearChatStream(targetChatId, ctrl);
        if (get().activeChat?.id === targetChatId) {
          await get().selectChat(targetChatId);
        }
      }
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        const recovered = !receivedDone && !receivedError ? await pollUntilGenerationComplete(targetChatId, ctrl) : false;
        if (!recovered && get().activeChat?.id === targetChatId) get().notify(err?.message || "连接已断开，请重试");
      }
    } finally {
      clearChatStream(targetChatId, ctrl);
    }
  },

  handleDiagnosisAction: async (action) => {
    if (action === "enable_low_spec") {
      await get().saveSettingsPatch({ low_spec_mode: "on", max_context_k: 8 });
      set({ engineDiagnosis: null, engineDiagnosisChatId: null });
      get().notify("已开启低配安全模式，请重新发送");
    } else if (action === "open_engine_downloads") {
      set({ activeTab: "engine", engineDiagnosis: null, engineDiagnosisChatId: null });
    } else if (action === "open_api_setup") {
      set({ showOnboarding: true, engineDiagnosis: null, engineDiagnosisChatId: null });
    } else if (action === "run_preflight") {
      set({ activeTab: "engine", engineDiagnosis: null, engineDiagnosisChatId: null });
    }
  },
  };
});
