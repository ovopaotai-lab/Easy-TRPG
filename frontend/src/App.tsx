import React, { useEffect, useState } from "react";
import { BookMarked, Cpu, Dices, MessageSquare, Settings, Sliders, Sparkles, Wifi, X } from "lucide-react";
import { apiFetch } from "./api/client";
import { NetworkAccessPanel, type NetworkInfoState } from "./components/common/NetworkAccessPanel";
import { OnboardingWizard } from "./components/onboarding/OnboardingWizard";
import { t } from "./i18n";
import { useAppStore } from "./stores/useAppStore";
import type { AppTab } from "./types/api";
import { EngineView } from "./views/EngineView";
import { LibraryView } from "./views/LibraryView";
import { PlayView } from "./views/PlayView";
import { SettingsView } from "./views/SettingsView";
import { StudioView } from "./views/StudioView";

export function App() {
  const {
    initialized,
    activeTab,
    experienceMode,
    lang,
    settings,
    localModels,
    remoteModels,
    favoriteModels,
    showOnboarding,
    toastMsg,
    initApp,
    setTab,
    setExperienceMode,
    setLang,
    saveSettingsPatch,
    openOnboarding,
  } = useAppStore();

  const [showNetworkModal, setShowNetworkModal] = useState(false);
  const [netInfo, setNetInfo] = useState<NetworkInfoState | null>(null);

  useEffect(() => {
    initApp();
    apiFetch<NetworkInfoState>("/api/network_info")
      .then((d) => setNetInfo(d))
      .catch(() => {});
  }, []);

  if (!initialized) {
    return (
      <div className="flex h-full items-center justify-center text-sm" style={{ color: "var(--text-secondary)" }}>
        {lang === "en-US" ? "Loading Easy-TRPG 2.1..." : "正在加载 Easy-TRPG 2.1..."}
      </div>
    );
  }

  const tabs: Array<{ id: AppTab; label: string; icon: React.ReactNode }> =
    experienceMode === "simple"
      ? [
          { id: "play", label: t(lang, "nav.play"), icon: <MessageSquare className="h-4 w-4" /> },
          { id: "library", label: t(lang, "nav.library"), icon: <BookMarked className="h-4 w-4" /> },
          { id: "engine", label: t(lang, "nav.engine"), icon: <Cpu className="h-4 w-4" /> },
        ]
      : [
          { id: "play", label: t(lang, "nav.play"), icon: <MessageSquare className="h-4 w-4" /> },
          { id: "library", label: t(lang, "nav.library.pro"), icon: <BookMarked className="h-4 w-4" /> },
          { id: "studio", label: t(lang, "nav.studio"), icon: <Sliders className="h-4 w-4" /> },
          { id: "engine", label: t(lang, "nav.engine.pro"), icon: <Cpu className="h-4 w-4" /> },
          { id: "settings", label: t(lang, "nav.settings"), icon: <Settings className="h-4 w-4" /> },
        ];

  const favSet = new Set(favoriteModels);
  const sortedRemote = [
    ...remoteModels.filter((id) => favSet.has(id)),
    ...remoteModels.filter((id) => !favSet.has(id)),
  ];
  const allModels = [
    ...localModels.map((m) => ({ id: m.id, label: `${t(lang, "header.localModelPrefix")} ${m.name}` })),
    ...sortedRemote.map((id) => ({ id, label: favSet.has(id) ? `★ ${id}` : id })),
  ];

  return (
    <div className="flex h-full flex-col">
      {/* Slim Top Navigation Bar */}
      <header
        className="flex h-11 md:h-12 shrink-0 items-center justify-between gap-2 border-b px-2.5 md:px-4 safe-pt"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
      >
        <div className="flex items-center gap-2 md:gap-4 shrink-0">
          <div className="flex items-center gap-2 font-semibold text-sm">
            <Dices className="h-5 w-5" style={{ color: "var(--accent)" }} />
            <span className="hidden sm:inline">Easy-TRPG</span>
          </div>

          <nav className="hidden md:flex items-center gap-1">
            {tabs.map((tb) => {
              const active = activeTab === tb.id;
              return (
                <button
                  key={tb.id}
                  type="button"
                  onClick={() => setTab(tb.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition"
                  style={{
                    background: active ? "var(--accent-soft)" : "transparent",
                    color: active ? "var(--accent)" : "var(--text-secondary)",
                  }}
                >
                  {tb.icon}
                  <span>{tb.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="flex flex-1 md:flex-initial items-center justify-end gap-1.5 sm:gap-2 min-w-0 text-xs">
          <select
            value={settings?.model || ""}
            onChange={(e) => saveSettingsPatch({ model: e.target.value })}
            className="block min-w-0 flex-1 max-w-[190px] sm:flex-initial sm:w-auto sm:max-w-[200px] rounded-lg border px-2 sm:px-2.5 py-1 text-xs outline-none"
            style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
          >
            <option value="">{t(lang, "header.selectModel")}</option>
            {allModels.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>

          {experienceMode === "pro" && (
            <button
              type="button"
              onClick={() => setShowNetworkModal(true)}
              title={netInfo ? `LAN: ${netInfo.lan_url}` : t(lang, "header.netModal")}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 sm:px-2.5 py-1"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
            >
              <Wifi className="h-3.5 w-3.5" style={{ color: netInfo?.access_mode === "public" ? "var(--success)" : "var(--accent)" }} />
              <span className="hidden sm:inline">
                {netInfo?.access_mode === "local"
                  ? t(lang, "header.netLocal")
                  : netInfo?.access_mode === "public"
                  ? t(lang, "header.netPublic")
                  : t(lang, "header.netLan")}
              </span>
            </button>
          )}

          <button
            type="button"
            onClick={() => void setLang(lang === "en-US" ? "zh-CN" : "en-US")}
            title={lang === "en-US" ? "Switch to 简体中文" : "Switch to English"}
            className="inline-flex shrink-0 items-center justify-center rounded-lg border px-2 py-1 text-[11px] font-medium"
            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
          >
            {lang === "en-US" ? "中文" : "EN"}
          </button>

          <button
            type="button"
            onClick={openOnboarding}
            title={t(lang, "header.guideTitle")}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 sm:px-2.5 py-1"
            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
          >
            <Sparkles className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span className="hidden sm:inline">{t(lang, "header.guide")}</span>
          </button>

          <button
            type="button"
            onClick={() => setExperienceMode(experienceMode === "simple" ? "pro" : "simple")}
            title={experienceMode === "simple" ? t(lang, "mode.simple") : t(lang, "mode.pro")}
            className="inline-flex items-center gap-1 shrink-0 whitespace-nowrap rounded-lg border px-2 sm:px-2.5 py-1 font-medium"
            style={{
              borderColor: experienceMode === "pro" ? "var(--accent)" : "var(--border-subtle)",
              background: experienceMode === "pro" ? "var(--accent-soft)" : "var(--bg-input)",
              color: experienceMode === "pro" ? "var(--accent)" : "var(--text-secondary)",
            }}
          >
            {experienceMode === "simple" ? (
              <Sparkles className="h-3.5 w-3.5" />
            ) : (
              <Sliders className="h-3.5 w-3.5" />
            )}
            <span className="sm:hidden">{experienceMode === "simple" ? t(lang, "mode.simpleShort") : t(lang, "mode.proShort")}</span>
            <span className="hidden sm:inline">
              {experienceMode === "simple" ? t(lang, "mode.simple") : t(lang, "mode.pro")}
            </span>
          </button>
        </div>
      </header>

      {/* Active Workspace */}
      <main className="flex-1 min-h-0 overflow-hidden">
        {activeTab === "play" && <PlayView />}
        {activeTab === "library" && <LibraryView />}
        {activeTab === "studio" && <StudioView />}
        {activeTab === "engine" && <EngineView />}
        {activeTab === "settings" && <SettingsView />}
      </main>

      {/* Mobile Bottom Navigation */}
      <nav
        className="md:hidden flex shrink-0 items-center justify-around border-t px-1 safe-pb"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
      >
        {tabs.map((tb) => {
          const active = activeTab === tb.id;
          return (
            <button
              key={tb.id}
              type="button"
              onClick={() => setTab(tb.id)}
              className="flex flex-1 flex-col items-center justify-center gap-0.5 py-1.5 text-[10px] font-medium transition"
              style={{
                color: active ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              <span
                className="flex items-center justify-center rounded-full px-3 py-0.5"
                style={{ background: active ? "var(--accent-soft)" : "transparent" }}
              >
                {tb.icon}
              </span>
              <span className="truncate leading-tight">{tb.label}</span>
            </button>
          );
        })}
      </nav>

      {showOnboarding && <OnboardingWizard />}

      {showNetworkModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-3">
          <div
            className="w-full max-w-xl max-h-[90vh] overflow-y-auto rounded-2xl border p-4 sm:p-5 shadow-2xl"
            style={{ background: "var(--bg-panel)", borderColor: "var(--border-strong)" }}
          >
            <div className="mb-3 flex items-center justify-between border-b pb-2" style={{ borderColor: "var(--border-subtle)" }}>
              <span className="text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                {t(lang, "header.netModal")}
              </span>
              <button
                type="button"
                onClick={() => setShowNetworkModal(false)}
                className="rounded-lg p-1 hover:opacity-80"
                style={{ color: "var(--text-muted)" }}
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <NetworkAccessPanel compact onUpdated={(info) => setNetInfo(info)} />
          </div>
        </div>
      )}

      {toastMsg && (
        <div
          className="fixed bottom-16 md:bottom-5 left-3 right-3 sm:left-auto sm:right-5 z-50 text-center sm:text-left rounded-xl border px-4 py-2 text-xs font-medium shadow-lg"
          style={{
            background: "var(--bg-elevated)",
            borderColor: "var(--accent)",
            color: "var(--text-primary)",
          }}
        >
          {toastMsg}
        </div>
      )}
    </div>
  );
}
export default App;
