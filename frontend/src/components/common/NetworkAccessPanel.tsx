import React, { useEffect, useState } from "react";
import { Copy, Globe, Lock, RefreshCw, ShieldAlert, Wifi } from "lucide-react";
import { apiFetch } from "../../api/client";
import { useAppStore } from "../../stores/useAppStore";

export interface NetworkInfoState {
  local_url: string;
  lan_url: string;
  public_url: string;
  access_mode: "local" | "lan" | "public";
  port: number;
  active_port: number;
  bind_host: string;
  needs_restart: boolean;
  lan_ip: string;
  lan_ips: string[];
  filtered_virtual_ips: string[];
  lan_ip_override: string;
  configured_public_url: string;
  allowed_origins: string[];
  require_remote_auth: boolean;
  has_passcode: boolean;
  client_scope: string;
  client_ip: string;
  firewall_cmd: string;
  tunnel_available: boolean;
  tunnel_running: boolean;
  tunnel_url: string;
  tunnel_error: string;
}

interface Props {
  compact?: boolean;
  onUpdated?: (info: NetworkInfoState) => void;
}

export function NetworkAccessPanel({ compact = false, onUpdated }: Props) {
  const { notify } = useAppStore();
  const [info, setInfo] = useState<NetworkInfoState | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [probingIp, setProbingIp] = useState(false);
  const [togglingTunnel, setTogglingTunnel] = useState(false);

  const [accessMode, setAccessMode] = useState<"local" | "lan" | "public">("lan");
  const [port, setPort] = useState<number>(8765);
  const [lanOverride, setLanOverride] = useState("");
  const [publicUrl, setPublicUrl] = useState("");
  const [allowedOrigins, setAllowedOrigins] = useState("");
  const [requireAuth, setRequireAuth] = useState(true);
  const [newPasscode, setNewPasscode] = useState("");

  const syncFromPayload = (d: NetworkInfoState) => {
    setInfo(d);
    setAccessMode(d.access_mode || "lan");
    setPort(d.port || 8765);
    setLanOverride(d.lan_ip_override || "");
    setPublicUrl(d.configured_public_url || "");
    setAllowedOrigins((d.allowed_origins || []).join(", "));
    setRequireAuth(d.require_remote_auth !== false);
    onUpdated?.(d);
  };

  const loadInfo = async () => {
    setLoading(true);
    try {
      const d = await apiFetch<NetworkInfoState>("/api/network_info");
      syncFromPayload(d);
    } catch (err: any) {
      notify(err?.message || "读取网络信息失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInfo();
  }, []);

  const isLocalClient = !info || info.client_scope === "local";

  const copyText = async (txt: string, label: string) => {
    if (!txt) return;
    try {
      await navigator.clipboard.writeText(txt);
      notify(`已复制${label}`);
    } catch {
      notify("复制失败");
    }
  };

  const savePatch = async (patch: Record<string, any>, toastLabel = "网络设置已保存") => {
    if (!isLocalClient) {
      notify("仅限宿主机本机修改网络配置");
      return;
    }
    setSaving(true);
    try {
      const res = await apiFetch<NetworkInfoState>("/api/network/config", {
        method: "POST",
        body: JSON.stringify(patch),
      });
      syncFromPayload(res);
      if (patch.new_passcode || patch.clear_passcode) setNewPasscode("");
      notify(toastLabel);
    } catch (err: any) {
      notify(err?.message || "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handleDetectPublicIp = async () => {
    setProbingIp(true);
    try {
      const res = await apiFetch<any>("/api/network/detect_public_ip", { method: "POST" });
      if (res.ok && res.suggested_url) {
        setPublicUrl(res.suggested_url);
        notify(`已探测公网 IP: ${res.ip}`);
      } else {
        notify(res.error || "公网 IP 探测失败");
      }
    } catch (err: any) {
      notify(err?.message || "探测失败");
    } finally {
      setProbingIp(false);
    }
  };

  const handleTunnelToggle = async () => {
    if (!info) return;
    setTogglingTunnel(true);
    try {
      const ep = info.tunnel_running ? "/api/network/tunnel/stop" : "/api/network/tunnel/start";
      await apiFetch(ep, { method: "POST" });
      await loadInfo();
      notify(info.tunnel_running ? "隧道已停止" : "公网隧道已启动");
    } catch (err: any) {
      notify(err?.message || "隧道操作失败");
    } finally {
      setTogglingTunnel(false);
    }
  };

  const genRandomPasscode = () => {
    const chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    let s = "";
    for (let i = 0; i < 6; i++) s += chars[Math.floor(Math.random() * chars.length)];
    setNewPasscode(s);
  };

  if (loading && !info) {
    return (
      <div className="py-6 text-center text-xs" style={{ color: "var(--text-muted)" }}>
        正在读取网络状态...
      </div>
    );
  }

  return (
    <div className={compact ? "space-y-3 text-xs" : "space-y-4 text-xs"}>
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex items-center gap-1.5 text-sm font-semibold">
          <Wifi className="h-4 w-4" style={{ color: "var(--accent)" }} />
          <span>局域网与公网访问</span>
        </div>
        <div className="flex items-center gap-2">
          {!isLocalClient && (
            <span className="rounded px-2 py-0.5 text-[10px]" style={{ background: "var(--warn-soft)", color: "var(--warn)" }}>
              当前为远程访问 · 仅宿主机可改
            </span>
          )}
          <button
            type="button"
            onClick={loadInfo}
            className="inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px]"
            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
          >
            <RefreshCw className="h-3 w-3" />
            刷新
          </button>
        </div>
      </div>

      {/* Scope selector */}
      <div className="space-y-1.5">
        <div style={{ color: "var(--text-secondary)" }}>访问范围（实时生效）</div>
        <div className="grid grid-cols-3 gap-2">
          {(
            [
              ["local", "仅本机", "仅 127.0.0.1"],
              ["lan", "局域网", "同 Wi-Fi / 内网"],
              ["public", "公网", "公网 IP / 域名"],
            ] as const
          ).map(([val, title, sub]) => {
            const active = accessMode === val;
            return (
              <button
                key={val}
                type="button"
                disabled={!isLocalClient || saving}
                onClick={() => {
                  setAccessMode(val);
                  savePatch({ access_mode: val }, `已切换为：${title}`);
                }}
                className="rounded-xl border px-3 py-2 text-left transition disabled:opacity-50"
                style={{
                  borderColor: active ? "var(--accent)" : "var(--border-subtle)",
                  background: active ? "var(--accent-soft)" : "var(--bg-input)",
                }}
              >
                <div className="font-semibold" style={{ color: active ? "var(--accent)" : "var(--text-primary)" }}>
                  {title}
                </div>
                <div className="text-[10px] truncate" style={{ color: "var(--text-muted)" }}>
                  {sub}
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {info?.needs_restart && (
        <div
          className="flex items-center gap-2 rounded-xl border px-3 py-2 text-[11px]"
          style={{ borderColor: "var(--warn)", background: "var(--warn-soft)", color: "var(--warn)" }}
        >
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>端口或监听地址已修改，重启服务端后生效（当前端口 {info.active_port}）。</span>
        </div>
      )}

      {/* Address cards */}
      <div
        className="rounded-xl border p-3 space-y-2.5"
        style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span style={{ color: "var(--text-muted)" }}>本机地址</span>
          <div className="flex items-center gap-2">
            <code className="font-mono text-[11px]">{info?.local_url}</code>
            <button
              type="button"
              onClick={() => copyText(info?.local_url || "", "本机地址")}
              className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px]"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              <Copy className="h-3 w-3" />
              复制
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-2" style={{ borderColor: "var(--border-subtle)" }}>
          <div className="flex items-center gap-2">
            <span style={{ color: "var(--text-muted)" }}>局域网地址</span>
            {info && info.lan_ips.length > 1 && isLocalClient && (
              <select
                value={lanOverride || info.lan_ip}
                onChange={(e) => {
                  setLanOverride(e.target.value);
                  savePatch({ lan_ip_override: e.target.value }, "局域网网卡已切换");
                }}
                className="rounded border px-1.5 py-0.5 text-[10px] outline-none"
                style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
              >
                {info.lan_ips.map((ip) => (
                  <option key={ip} value={ip}>
                    {ip}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div className="flex items-center gap-2">
            <code className="font-mono text-[11px] font-semibold" style={{ color: "var(--accent)" }}>
              {info?.lan_url}
            </code>
            <button
              type="button"
              onClick={() => copyText(info?.lan_url || "", "局域网地址")}
              className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px]"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              <Copy className="h-3 w-3" />
              复制
            </button>
          </div>
        </div>

        {(info?.filtered_virtual_ips?.length || 0) > 0 && (
          <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
            已自动过滤虚拟网卡 IP：{info!.filtered_virtual_ips.join(", ")}
          </div>
        )}

        {info?.public_url && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t pt-2" style={{ borderColor: "var(--border-subtle)" }}>
            <span style={{ color: "var(--text-muted)" }}>当前公网地址</span>
            <div className="flex items-center gap-2">
              <code className="font-mono text-[11px] font-semibold" style={{ color: "var(--success)" }}>
                {info.public_url}
              </code>
              <button
                type="button"
                onClick={() => copyText(info.public_url, "公网地址")}
                className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px]"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <Copy className="h-3 w-3" />
                复制
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Public & Port & Passcode controls */}
      {isLocalClient && (
        <div className="space-y-3">
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
            <label className="sm:col-span-2 space-y-1">
              <span className="inline-flex items-center gap-1" style={{ color: "var(--text-secondary)" }}>
                <Globe className="h-3.5 w-3.5" />
                公网 / 映射域名
              </span>
              <div className="flex gap-1.5">
                <input
                  value={publicUrl}
                  onChange={(e) => setPublicUrl(e.target.value)}
                  placeholder="https://trpg.example.com 或 http://公网IP:8765"
                  className="min-w-0 flex-1 rounded-lg border px-2.5 py-1.5 outline-none"
                  style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <button
                  type="button"
                  disabled={probingIp}
                  onClick={handleDetectPublicIp}
                  className="shrink-0 rounded-lg border px-2.5 py-1 text-[11px] disabled:opacity-50"
                  style={{ borderColor: "var(--border-subtle)" }}
                >
                  {probingIp ? "探测中" : "探测IP"}
                </button>
              </div>
            </label>

            <label className="space-y-1">
              <span style={{ color: "var(--text-secondary)" }}>监听端口</span>
              <input
                type="number"
                min={1024}
                max={65535}
                value={port}
                onChange={(e) => setPort(Number(e.target.value))}
                className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </label>
          </div>

          <label className="block space-y-1">
            <span style={{ color: "var(--text-secondary)" }}>允许域名（逗号分隔，反代/内网穿透自动放行）</span>
            <input
              value={allowedOrigins}
              onChange={(e) => setAllowedOrigins(e.target.value)}
              placeholder="play.example.com, *.trycloudflare.com"
              className="w-full rounded-lg border px-2.5 py-1.5 outline-none"
              style={{ background: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
          </label>

          {/* Passcode Protection */}
          <div
            className="rounded-xl border p-3 space-y-2"
            style={{ borderColor: "var(--border-subtle)", background: "var(--bg-input)" }}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="inline-flex items-center gap-1.5 font-medium">
                <input
                  type="checkbox"
                  checked={requireAuth}
                  onChange={(e) => setRequireAuth(e.target.checked)}
                />
                <Lock className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                <span>远程访问口令保护</span>
              </label>
              <span
                className="rounded px-1.5 py-0.5 text-[10px]"
                style={{
                  background: info?.has_passcode ? "var(--success-soft)" : "var(--bg-hover)",
                  color: info?.has_passcode ? "var(--success)" : "var(--text-muted)",
                }}
              >
                {info?.has_passcode ? "已设口令 · 本机免输" : "未设口令"}
              </span>
            </div>

            <div className="flex flex-wrap gap-1.5">
              <input
                type="text"
                value={newPasscode}
                onChange={(e) => setNewPasscode(e.target.value)}
                placeholder={info?.has_passcode ? "输入新口令以修改（留空保持原口令）" : "输入至少 4 位口令（开放公网强烈建议设置）"}
                className="min-w-0 flex-1 rounded-lg border px-2.5 py-1.5 outline-none"
                style={{ background: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
              />
              <button
                type="button"
                onClick={genRandomPasscode}
                className="rounded-lg border px-2.5 py-1 text-[11px]"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                随机口令
              </button>
              {info?.has_passcode && (
                <button
                  type="button"
                  onClick={() => savePatch({ clear_passcode: true }, "已清除访问口令")}
                  className="rounded-lg border px-2.5 py-1 text-[11px]"
                  style={{ borderColor: "var(--danger)", color: "var(--danger)" }}
                >
                  清除口令
                </button>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex flex-wrap items-center gap-2">
              {info?.tunnel_available && (
                <button
                  type="button"
                  disabled={togglingTunnel}
                  onClick={handleTunnelToggle}
                  className="rounded-lg border px-3 py-1.5 font-medium"
                  style={{
                    borderColor: info.tunnel_running ? "var(--danger)" : "var(--border-strong)",
                    color: info.tunnel_running ? "var(--danger)" : "var(--text-primary)",
                  }}
                >
                  {togglingTunnel ? "处理中" : info.tunnel_running ? "停止公网隧道" : "启动临时公网隧道"}
                </button>
              )}
              <button
                type="button"
                onClick={() => copyText(info?.firewall_cmd || "", "防火墙放行命令")}
                className="rounded-lg border px-2.5 py-1.5 text-[11px]"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
              >
                复制防火墙命令
              </button>
            </div>

            <button
              type="button"
              disabled={saving}
              onClick={() =>
                savePatch({
                  access_mode: accessMode,
                  port,
                  lan_ip_override: lanOverride,
                  public_url: publicUrl,
                  allowed_origins: allowedOrigins,
                  require_remote_auth: requireAuth,
                  ...(newPasscode.trim() ? { new_passcode: newPasscode.trim() } : {}),
                })
              }
              className="rounded-lg px-4 py-1.5 font-semibold disabled:opacity-50"
              style={{ background: "var(--accent)", color: "var(--accent-fg)" }}
            >
              {saving ? "保存中..." : "应用网络配置"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
