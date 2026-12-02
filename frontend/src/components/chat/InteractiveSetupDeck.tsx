import React, { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronUp, ClipboardCopy, CornerDownLeft, Play, Shield, Skull } from "lucide-react";
import { t } from "../../i18n";
import { useAppStore } from "../../stores/useAppStore";
import type { SetupDeckConfig, SetupDeckOptionCard, SetupDeckSection } from "../../types/api";
import { ExpandableField } from "../common/ExpandableField";

export function matchesDeckWhen(
  when: Record<string, string | string[]> | undefined,
  selections: Record<string, string>
): boolean {
  if (!when) return true;
  const entries = Object.entries(when);
  if (entries.length === 0) return true;
  return entries.every(([k, expected]) => {
    const cur = selections[k] || "";
    if (Array.isArray(expected)) return expected.includes(cur);
    return cur === expected;
  });
}

function interpolateTokens(tpl: string, map: Record<string, string>, keepUnknown = false): string {
  if (!tpl) return "";
  return tpl.replace(/\{\{\s*([a-zA-Z0-9_\u4e00-\u9fff.]+)\s*\}\}/g, (match, k) => {
    if (Object.prototype.hasOwnProperty.call(map, k)) return map[k] ?? "";
    return keepUnknown ? match : "";
  });
}

export function resolveEffectiveSelections(
  config: SetupDeckConfig,
  rawSelections: Record<string, string>
): { selections: Record<string, string>; chosenMap: Record<string, SetupDeckOptionCard> } {
  const sel: Record<string, string> = { ...rawSelections };
  const chosenMap: Record<string, SetupDeckOptionCard> = {};
  for (const sec of config.sections || []) {
    if (!matchesDeckWhen(sec.when, sel)) continue;
    const visOpts = (sec.options || []).filter((o) => matchesDeckWhen(o.when, sel));
    if (visOpts.length === 0) continue;
    let chosen = visOpts.find((o) => o.id === sel[sec.id]);
    if (!chosen) {
      chosen = visOpts.find((o) => o.id === sec.default_option_id) || visOpts[0];
    }
    sel[sec.id] = chosen.id;
    chosenMap[sec.id] = chosen;
  }
  return { selections: sel, chosenMap };
}

export function renderSetupDeckPrompt(
  config: SetupDeckConfig,
  rawSelections: Record<string, string>,
  customValues: Record<string, Record<string, string>>,
  notes: string,
  emptyLabel = "未填写"
): string {
  const { chosenMap } = resolveEffectiveSelections(config, rawSelections);
  const tokens: Record<string, string> = {};

  for (const [secId, opt] of Object.entries(chosenMap)) {
    tokens[`${secId}_id`] = opt.id || "";
    tokens[`${secId}_title`] = opt.title || "";
    const secFields = customValues[secId] || {};
    const localMap: Record<string, string> = {};
    for (const cf of opt.custom_fields || []) {
      const val = (secFields[cf.key] ?? cf.default_value ?? "").trim() || emptyLabel;
      localMap[cf.key] = val;
      tokens[`${secId}.${cf.key}`] = val;
    }
    tokens[secId] = interpolateTokens(opt.prompt_text || opt.title || "", localMap, true);
  }

  for (const secId of Object.keys(chosenMap)) {
    tokens[secId] = interpolateTokens(tokens[secId], tokens, false).trim();
  }

  const cleanNotes = (notes || "").trim();
  if (config.notes_enabled !== false && cleanNotes) {
    tokens.notes = cleanNotes;
    tokens.notes_block = `\n\n${config.notes_prompt_prefix || ""}${cleanNotes}`;
  } else {
    tokens.notes = "";
    tokens.notes_block = "";
  }

  const tpl = (config.prompt_template || "").trim();
  if (tpl) {
    return interpolateTokens(tpl, tokens, false).replace(/\n{3,}/g, "\n\n").trim();
  }
  const parts = (config.sections || [])
    .map((s) => tokens[s.id])
    .filter(Boolean);
  if (tokens.notes_block) parts.push(tokens.notes_block.trim());
  return parts.join("\n\n").trim();
}

function DeckPortrait({ src, alt, fallback }: { src?: string; alt: string; fallback: string }) {
  const [broken, setBroken] = useState(false);
  if (!src || broken) {
    return (
      <div
        className="flex h-12 w-12 sm:h-14 sm:w-14 shrink-0 items-center justify-center rounded-xl border text-xs font-bold"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)", color: "var(--text-secondary)" }}
      >
        {fallback || alt.slice(0, 2)}
      </div>
    );
  }
  return (
    <img
      src={src}
      alt={alt}
      onError={() => setBroken(true)}
      className="h-12 w-12 sm:h-14 sm:w-14 shrink-0 rounded-xl border object-cover"
      style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
    />
  );
}

interface InteractiveSetupDeckProps {
  config: SetupDeckConfig;
  onStart: (prompt: string) => void;
  onFillInput?: (prompt: string) => void;
  disabled?: boolean;
  previewOnly?: boolean;
}

export function InteractiveSetupDeck({
  config,
  onStart,
  onFillInput,
  disabled = false,
  previewOnly = false,
}: InteractiveSetupDeckProps) {
  const lang = useAppStore((s) => s.lang);
  const emptyFieldLabel = t(lang, "deck.notSet");
  const [rawSelections, setRawSelections] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const sec of config.sections || []) {
      if (sec.default_option_id) init[sec.id] = sec.default_option_id;
    }
    return init;
  });
  const [customValues, setCustomValues] = useState<Record<string, Record<string, string>>>({});
  const [notes, setNotes] = useState("");
  const [previewOpen, setPreviewOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  // Sync defaults if config sections change (e.g. inside Studio preview)
  useEffect(() => {
    setRawSelections((prev) => {
      const next = { ...prev };
      for (const sec of config.sections || []) {
        if (!next[sec.id] && sec.default_option_id) next[sec.id] = sec.default_option_id;
      }
      return next;
    });
  }, [config]);

  const { selections, chosenMap } = useMemo(
    () => resolveEffectiveSelections(config, rawSelections),
    [config, rawSelections]
  );

  const finalPrompt = useMemo(
    () => renderSetupDeckPrompt(config, selections, customValues, notes, emptyFieldLabel),
    [config, selections, customValues, notes, emptyFieldLabel]
  );

  const isDangerTheme = useMemo(() => {
    const cond = config.header?.accent_danger_when;
    if (cond && Object.keys(cond).length > 0 && matchesDeckWhen(cond, selections)) return true;
    return Object.values(chosenMap).some((opt) => Boolean(opt.danger_accent));
  }, [config.header?.accent_danger_when, selections, chosenMap]);

  const accentColor = isDangerTheme ? "var(--danger)" : "var(--accent)";
  const accentSoft = isDangerTheme ? "var(--danger-soft)" : "var(--accent-soft)";
  const accentFg = isDangerTheme ? "#ffffff" : "var(--accent-fg)";

  const cardStyle = (selected: boolean) => ({
    borderColor: selected ? accentColor : "var(--border-subtle)",
    background: selected ? accentSoft : "var(--bg-elevated)",
    color: "var(--text-primary)",
  });

  const factionSec = (config.sections || []).find((s) => s.layout === "faction_toggle" && matchesDeckWhen(s.when, selections));
  const bodySections = (config.sections || []).filter((s) => s.layout !== "faction_toggle" && matchesDeckWhen(s.when, selections));

  // Group consecutive compact_grid sections cleanly in a 3-col grid like SWAT2's bottom config strip
  const groupedBody: Array<SetupDeckSection | SetupDeckSection[]> = [];
  let compactBuf: SetupDeckSection[] = [];
  const flushCompact = () => {
    if (compactBuf.length > 0) {
      groupedBody.push([...compactBuf]);
      compactBuf = [];
    }
  };
  for (const sec of bodySections) {
    if (sec.layout === "compact_grid") {
      compactBuf.push(sec);
    } else {
      flushCompact();
      groupedBody.push(sec);
    }
  }
  flushCompact();

  const updateCustomField = (secId: string, key: string, val: string) => {
    setCustomValues((prev) => ({
      ...prev,
      [secId]: { ...(prev[secId] || {}), [key]: val },
    }));
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(finalPrompt);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      onFillInput?.(finalPrompt);
    }
  };

  const renderSectionContent = (sec: SetupDeckSection) => {
    const visOpts = (sec.options || []).filter((o) => matchesDeckWhen(o.when, selections));
    if (visOpts.length === 0) return null;
    const chosen = chosenMap[sec.id] || visOpts[0];

    if (sec.layout === "pills") {
      return (
        <div key={sec.id} className="rounded-xl border px-3 py-2.5 flex flex-wrap items-center gap-1.5 text-[11px]" style={{ borderColor: "var(--border-subtle)", background: "var(--bg-elevated)" }}>
          <span className="font-medium shrink-0" style={{ color: "var(--text-secondary)" }}>
            {sec.title}：
          </span>
          {visOpts.map((opt) => {
            const active = chosen?.id === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => setRawSelections((p) => ({ ...p, [sec.id]: opt.id }))}
                className="rounded-lg border px-2.5 py-0.5 font-medium transition hover:brightness-105"
                style={{
                  borderColor: active ? accentColor : "var(--border-subtle)",
                  background: active ? accentSoft : "var(--bg-panel)",
                  color: active ? accentColor : "var(--text-secondary)",
                }}
              >
                {opt.title}
              </button>
            );
          })}
        </div>
      );
    }

    const gridCols =
      sec.layout === "cards_2"
        ? "grid-cols-1 md:grid-cols-2"
        : sec.layout === "cards_4"
        ? "grid-cols-1 sm:grid-cols-2 lg:grid-cols-4"
        : "grid-cols-1 md:grid-cols-3";

    return (
      <section
        key={sec.id}
        className="rounded-2xl border p-3.5 sm:p-4 space-y-3"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-semibold" style={{ color: accentColor }}>
            {sec.title}
          </span>
          {sec.subtitle && (
            <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
              {sec.subtitle}
            </span>
          )}
        </div>

        <div className={`grid gap-2.5 ${gridCols}`}>
          {visOpts.map((opt) => {
            const active = chosen?.id === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => setRawSelections((p) => ({ ...p, [sec.id]: opt.id }))}
                className="flex flex-col justify-between rounded-xl border p-3 text-left transition hover:brightness-105"
                style={cardStyle(active)}
              >
                <div>
                  <div className="flex items-start gap-2.5">
                    {opt.avatar && (
                      <DeckPortrait
                        src={opt.avatar}
                        alt={opt.title}
                        fallback={opt.avatar_fallback || opt.title.slice(0, 2)}
                      />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-1.5">
                        <span className="text-xs sm:text-sm font-bold truncate">{opt.title}</span>
                        {opt.badge && (
                          <span
                            className="shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold"
                            style={{ background: accentSoft, color: accentColor }}
                          >
                            {opt.badge}
                          </span>
                        )}
                      </div>
                      {opt.subtitle && (
                        <div className="text-[11px] truncate" style={{ color: "var(--text-muted)" }}>
                          {opt.subtitle}
                        </div>
                      )}
                      {opt.description && (
                        <p className="mt-1 text-[11px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                          {opt.description}
                        </p>
                      )}
                    </div>
                  </div>
                </div>

                {(opt.attrs?.length ?? 0) > 0 && (
                  <div
                    className="mt-2 grid grid-cols-4 gap-1 rounded-lg border p-1.5 text-center"
                    style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
                  >
                    {opt.attrs!.map((at, i) => (
                      <div key={i}>
                        <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {at.label}
                        </div>
                        <div className="text-xs font-bold" style={{ color: opt.danger_accent ? "var(--danger)" : accentColor }}>
                          {at.value}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </button>
            );
          })}
        </div>

        {(chosen?.custom_fields?.length ?? 0) > 0 && (
          <div
            className="mt-2 rounded-xl border p-3 sm:p-4 space-y-2.5"
            style={{ borderColor: "var(--border-strong)", background: "var(--bg-elevated)" }}
          >
            <div className="text-xs font-semibold">{chosen.title} · {t(lang, "deck.customSuffix")}</div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {chosen.custom_fields!.map((cf) => {
                const curVal = customValues[sec.id]?.[cf.key] ?? cf.default_value ?? "";
                if (cf.kind === "textarea") {
                  return (
                    <div key={cf.key} className="sm:col-span-2 lg:col-span-3">
                      <ExpandableField
                        label={cf.label}
                        value={curVal}
                        onChange={(v) => updateCustomField(sec.id, cf.key, v)}
                        rows={2}
                        expandedRows={6}
                        placeholder={cf.placeholder}
                      />
                    </div>
                  );
                }
                if (cf.kind === "select") {
                  return (
                    <label key={cf.key} className="space-y-1 text-[11px]">
                      <span style={{ color: "var(--text-muted)" }}>{cf.label}</span>
                      <select
                        value={curVal}
                        onChange={(e) => updateCustomField(sec.id, cf.key, e.target.value)}
                        className="w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none"
                        style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
                      >
                        {(cf.options || []).map((o) => (
                          <option key={o} value={o}>{o}</option>
                        ))}
                      </select>
                    </label>
                  );
                }
                return (
                  <label key={cf.key} className="space-y-1 text-[11px]">
                    <span style={{ color: "var(--text-muted)" }}>{cf.label}</span>
                    <input
                      value={curVal}
                      onChange={(e) => updateCustomField(sec.id, cf.key, e.target.value)}
                      placeholder={cf.placeholder}
                      className="w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none"
                      style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)", color: "var(--text-primary)" }}
                    />
                  </label>
                );
              })}
            </div>
          </div>
        )}
      </section>
    );
  };

  return (
    <div className="mx-auto max-w-4xl py-2 sm:py-3 space-y-3.5">
      {/* Header Banner */}
      <div
        className="relative overflow-hidden rounded-2xl border p-4 sm:p-5"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-3.5 min-w-0">
            {config.header?.cover_url && (
              <img
                src={config.header.cover_url}
                alt={config.header.title || "cover"}
                className="h-14 w-20 shrink-0 rounded-xl border object-cover"
                style={{ borderColor: "var(--border-subtle)" }}
              />
            )}
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2 className="text-base sm:text-lg font-bold tracking-wide truncate">
                  {config.header?.title || "交互式开局配置"}
                </h2>
                {config.header?.badge && (
                  <span
                    className="shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold"
                    style={{ background: "var(--danger-soft)", color: "var(--danger)" }}
                  >
                    {config.header.badge}
                  </span>
                )}
              </div>
              {config.header?.subtitle && (
                <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                  {config.header.subtitle}
                </p>
              )}
              {(config.header?.tags?.length ?? 0) > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {config.header.tags.map((tg) => (
                    <span
                      key={tg}
                      className="rounded px-1.5 py-0.5 text-[10px] font-medium"
                      style={{
                        background: tg === "R18G" ? "var(--danger-soft)" : "var(--bg-elevated)",
                        color: tg === "R18G" ? "var(--danger)" : "var(--text-secondary)",
                      }}
                    >
                      {tg}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          {factionSec && (
            <div className="grid grid-cols-2 gap-2 shrink-0">
              {(factionSec.options || []).map((opt, i) => {
                const active = selections[factionSec.id] === opt.id;
                const isDangerOpt = Boolean(opt.danger_accent);
                const cFg = isDangerOpt ? "var(--danger)" : "var(--accent)";
                const cBg = isDangerOpt ? "var(--danger-soft)" : "var(--accent-soft)";
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setRawSelections((p) => ({ ...p, [factionSec.id]: opt.id }))}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition"
                    style={{
                      borderColor: active ? cFg : "var(--border-subtle)",
                      background: active ? cBg : "var(--bg-elevated)",
                      color: active ? cFg : "var(--text-secondary)",
                    }}
                  >
                    {i === 0 ? <Shield className="h-3.5 w-3.5" /> : <Skull className="h-3.5 w-3.5" />}
                    {opt.title}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Dynamic Sections */}
      {groupedBody.map((item, idx) => {
        if (!Array.isArray(item)) {
          return renderSectionContent(item);
        }
        return (
          <section
            key={`compact-${idx}`}
            className="rounded-2xl border p-3.5 sm:p-4 space-y-3"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
          >
            <div className={`grid grid-cols-1 gap-3 ${item.length === 1 ? "" : item.length === 2 ? "md:grid-cols-2" : "md:grid-cols-3"}`}>
              {item.map((sec) => {
                const visOpts = (sec.options || []).filter((o) => matchesDeckWhen(o.when, selections));
                const activeId = selections[sec.id];
                return (
                  <div key={sec.id} className="space-y-1.5">
                    <div className="text-[11px] font-medium" style={{ color: "var(--text-secondary)" }}>
                      {sec.title}
                    </div>
                    <div className={`grid gap-1.5 ${visOpts.length >= 4 ? "grid-cols-2" : "grid-cols-1"}`}>
                      {visOpts.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setRawSelections((p) => ({ ...p, [sec.id]: opt.id }))}
                          className="rounded-lg border px-2.5 py-1.5 text-left text-xs transition"
                          style={cardStyle(activeId === opt.id)}
                        >
                          <div className="font-semibold">{opt.title}</div>
                          {opt.subtitle && (
                            <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                              {opt.subtitle}
                            </div>
                          )}
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        );
      })}

      {/* Optional Supplemental Notes */}
      {config.notes_enabled !== false && (
        <section
          className="rounded-2xl border p-3.5 sm:p-4"
          style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
        >
          <ExpandableField
            label={config.notes_label || t(lang, "deck.notesLabel")}
            value={notes}
            onChange={setNotes}
            rows={2}
            expandedRows={6}
            placeholder={config.notes_placeholder || t(lang, "deck.notesPlaceholder")}
          />
        </section>
      )}

      {/* Action Dock */}
      <div
        className="rounded-2xl border p-3.5 sm:p-4 space-y-3"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-panel)" }}
      >
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={disabled || previewOnly}
            onClick={() => onStart(finalPrompt)}
            className="inline-flex flex-1 sm:flex-none items-center justify-center gap-1.5 rounded-xl px-5 py-2.5 text-xs sm:text-sm font-semibold transition hover:brightness-110 disabled:opacity-50"
            style={{ background: accentColor, color: accentFg }}
          >
            <Play className="h-4 w-4" />
            {previewOnly
              ? `${config.start_button_label || t(lang, "deck.start")}${t(lang, "deck.previewSuffix")}`
              : config.start_button_label || t(lang, "deck.start")}
          </button>
          {onFillInput && !previewOnly && (
            <button
              type="button"
              disabled={disabled}
              onClick={() => onFillInput(finalPrompt)}
              className="inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium"
              style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
            >
              <CornerDownLeft className="h-3.5 w-3.5" />
              {t(lang, "deck.fillInput")}
            </button>
          )}
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium"
            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
          >
            <ClipboardCopy className="h-3.5 w-3.5" />
            {copied ? t(lang, "deck.copied") : t(lang, "deck.copyPrompt")}
          </button>
          <button
            type="button"
            onClick={() => setPreviewOpen((v) => !v)}
            className="ml-auto inline-flex items-center gap-1 text-xs"
            style={{ color: "var(--text-muted)" }}
          >
            <span>{previewOpen ? t(lang, "deck.hidePrompt") : t(lang, "deck.previewPrompt")}</span>
            {previewOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        {previewOpen && (
          <pre
            className="max-h-56 overflow-auto whitespace-pre-wrap rounded-xl border p-3 font-mono text-[11px] leading-relaxed"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)", color: "var(--text-secondary)" }}
          >
            {finalPrompt}
          </pre>
        )}
      </div>
    </div>
  );
}
