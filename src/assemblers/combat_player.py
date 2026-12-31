"""2D Tactical Combat Replay Player & Fullscreen Theater Modal (Module 4 `src/assemblers/combat_player.py`).
Renders an interactive 60-FPS monotonic 4Hz 2D battleground player over the calibrated 7.42 terrain map (`[58.5..197.5]`) with:
  - Edge-Safe Overscan framing + unrestricted free drag-to-pan at ANY zoom (Lotus Pool / outer-edge fights never clip!)
  - Live 22 Dynamic Towers (standing turret + 700-range aura -> collapse shockwave -> fallen ruin + hover fall timestamp)
  - Allied Green (`#22c55e`) & Enemy Red (`#ef4444`) basic auto-attack tracer projectiles (`⚔️ 普攻` toggle)
  - All 10 Heroes' spells & key tactical items (self / ally / enemy color-coded laser beams, AOE ripples & status auras)
  - Click-to-Enlarge Fullscreen Theater Modal (`⛶ 点击放大`) synced with the second-by-second action feed
"""

from __future__ import annotations

import html
import json
from typing import Any, Dict

from src.assemblers.asset_manager import AssetManager
from src.features.entities import MicroSequenceWindow
from src.strategies.base import fmt_clock


def _esc(v: Any) -> str:
    return html.escape(str(v if v is not None else ""))


def render_combat_replay_widget(
    mw: MicroSequenceWindow,
    player_id: str,
    am: AssetManager,
    map_image_href: str = "../assets/dota_map_740.webp",
    rel_assets_prefix: str = "../assets",
) -> str:
    """Render an inline 2D Tactical Combat Replay Player bound to `player_id`."""
    rp = mw.replay_payload
    if not rp or not rp.get("frames"):
        return ""

    payload_copy: Dict[str, Any] = dict(rp)
    payload_copy["map_href"] = map_image_href
    payload_copy["title"] = mw.title
    payload_copy["outcome"] = mw.outcome_label

    enriched_heroes = []
    for h in rp.get("heroes", []):
        hc = dict(h)
        hc["icon"] = am.hero_icon_href(
            hero_id=int(h.get("hero_id", 0)),
            hero_cn=str(h.get("hero_cn", "")),
            rel_prefix=rel_assets_prefix,
        )
        enriched_heroes.append(hc)
    payload_copy["heroes"] = enriched_heroes

    json_str = json.dumps(payload_copy, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    start_lbl = fmt_clock(int(rp["start_sec"]))
    end_lbl = fmt_clock(int(rp["end_sec"]))
    fps_lbl = _esc(rp.get("fps_mode", "4Hz"))
    cmd_esc = _esc(rp.get("console_cmd", ""))

    span = max(1.0, float(rp["end_sec"]) - float(rp["start_sec"]))
    bm_spans = []
    for bm in rp.get("bookmarks", []):
        pct = max(1.0, min(99.0, (float(bm["t"]) - float(rp["start_sec"])) / span * 100.0))
        c_cls = f"cr-bm-{_esc(bm.get('color', 'indigo'))}"
        t_val = float(bm["t"])
        lbl_esc = _esc(bm.get("label", ""))
        bm_spans.append(
            f'<button type="button" class="cr-bm-dot {c_cls}" style="left:{pct:.1f}%" '
            f'title="{lbl_esc}" onclick="seekCombatPlayer(\'{_esc(player_id)}\',{t_val:.2f},event)"></button>'
        )

    return f"""
    <div class="combat-replay-card" id="cr-card-{_esc(player_id)}" data-player-id="{_esc(player_id)}">
      <script type="application/json" id="cr-data-{_esc(player_id)}">{json_str}</script>

      <div class="cr-topbar">
        <div class="cr-clock-box">
          <span class="cr-live-dot"></span>
          <strong class="cr-time-readout" data-role="clock">{start_lbl}.0</strong>
          <span class="cr-time-total">/ {end_lbl}</span>
          <span class="cr-fps-tag">{fps_lbl}</span>
        </div>
        <div class="cr-tool-btns">
          <button type="button" class="cr-tbtn active" data-role="cam-focus" onclick="setCombatCamera('{_esc(player_id)}','focus',this)" title="自动聚焦本波交火区域">🎯 战场</button>
          <button type="button" class="cr-tbtn" data-role="cam-full" onclick="setCombatCamera('{_esc(player_id)}','full',this)" title="切换全图俯视视野">🗺️ 全图</button>
          <button type="button" class="cr-tbtn" onclick="resetCombatView('{_esc(player_id)}')" title="重置拖拽与缩放偏移">↺ 重置</button>
          <button type="button" class="cr-tbtn active" data-role="aa-btn" onclick="toggleCombatAttacks('{_esc(player_id)}',this)" title="显示/隐藏友方(绿)与敌方(红)普攻弹道">⚔️ 普攻</button>
          <button type="button" class="cr-tbtn active" data-role="ring-btn" onclick="toggleCombatRangeRing('{_esc(player_id)}',this)" title="显示/隐藏你的850码安全施法距离圈">📏 站位圈</button>
          <button type="button" class="cr-tbtn" onclick="copyDotaGotoCmd('{cmd_esc}',this)" title="复制 Dota 2 客户端控制台跳帧指令">📋 跳帧</button>
          <button type="button" class="cr-tbtn cr-expand-btn" onclick="openCombatTheater('{_esc(player_id)}')" title="打开大屏剧院模式复盘本波团战">⛶ 放大</button>
        </div>
      </div>

      <div class="cr-stage-wrap" ondblclick="openCombatTheater('{_esc(player_id)}')">
        <canvas class="cr-canvas" id="cr-canvas-{_esc(player_id)}" width="520" height="520"></canvas>
        <div class="cr-hover-badge" data-role="hover-tip" style="display:none;"></div>
        <button type="button" class="cr-corner-expand" onclick="openCombatTheater('{_esc(player_id)}')" title="点击放大团战播放器">⛶ 放大全屏观看</button>
        <div class="cr-stage-hint">任意倍率按住拖拽平移 · 滚轮缩放 · 悬停防御塔查看掉塔时间</div>
      </div>

      <div class="cr-controls">
        <button type="button" class="cr-play-btn" data-role="play-btn" onclick="toggleCombatPlay('{_esc(player_id)}')">▶ 播放</button>
        <button type="button" class="cr-step-btn" onclick="stepCombatPlayer('{_esc(player_id)}',-1)" title="后退 1 秒">-1s</button>
        <button type="button" class="cr-step-btn" onclick="stepCombatPlayer('{_esc(player_id)}',1)" title="前进 1 秒">+1s</button>

        <div class="cr-scrubber-wrap">
          <input type="range" class="cr-range" data-role="scrubber"
            min="{float(rp['start_sec']):.2f}" max="{float(rp['end_sec']):.2f}" step="0.05" value="{float(rp['start_sec']):.2f}"
            oninput="scrubCombatPlayer('{_esc(player_id)}',this.value)"/>
          <div class="cr-bm-layer">{''.join(bm_spans)}</div>
        </div>

        <div class="cr-speed-pills" data-role="speed-group">
          <button type="button" class="cr-spd-btn" onclick="setCombatSpeed('{_esc(player_id)}',0.5,this)">0.5x</button>
          <button type="button" class="cr-spd-btn active" onclick="setCombatSpeed('{_esc(player_id)}',1.0,this)">1x</button>
          <button type="button" class="cr-spd-btn" onclick="setCombatSpeed('{_esc(player_id)}',2.0,this)">2x</button>
        </div>
      </div>

      <div class="cr-legend-bar">
        <span><i class="cr-lg cr-lg-me"></i>你</span>
        <span><i class="cr-lg cr-lg-aa-ally"></i>友方普攻</span>
        <span><i class="cr-lg cr-lg-aa-enemy"></i>敌方普攻</span>
        <span><i class="cr-lg cr-lg-spell"></i>你技能</span>
        <span><i class="cr-lg cr-lg-ally-sp"></i>友军技能/道具</span>
        <span><i class="cr-lg cr-lg-enemy-sp"></i>敌方技能/道具</span>
        <span><i class="cr-lg cr-lg-tower"></i>存活/已掉塔</span>
      </div>
    </div>
    """


COMBAT_PLAYER_CSS = """
  .combat-replay-card {
    background:#0f172a;
    border:1px solid #1e293b;
    border-radius:14px;
    padding:11px 12px;
    color:#f8fafc;
    display:flex;
    flex-direction:column;
    gap:9px;
    box-shadow:0 8px 24px -8px rgba(15,23,42,0.35);
  }
  .cr-topbar { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; }
  .cr-clock-box { display:flex; align-items:center; gap:5px; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; }
  .cr-live-dot { width:7px; height:7px; border-radius:50%; background:#10b981; box-shadow:0 0 6px #10b981; }
  .cr-time-readout { font-size:13.5px; color:#ffffff; font-weight:800; }
  .cr-time-total { font-size:11.5px; color:#94a3b8; }
  .cr-fps-tag { font-size:10px; font-weight:700; color:#a5b4fc; background:rgba(99,102,241,0.2); border:1px solid rgba(129,140,248,0.35); padding:1px 6px; border-radius:4px; }

  .cr-tool-btns { display:flex; align-items:center; gap:3.5px; flex-wrap:wrap; }
  .cr-tbtn {
    border:1px solid #334155; background:#1e293b; color:#cbd5e1;
    font-size:10.8px; font-weight:600; padding:3.5px 6.5px; border-radius:6px;
    cursor:pointer; transition:all 0.14s;
  }
  .cr-tbtn:hover { background:#334155; color:#ffffff; }
  .cr-tbtn.active { background:#312e81; border-color:#6366f1; color:#e0e7ff; }
  .cr-expand-btn { background:#4f46e5 !important; border-color:#6366f1 !important; color:#ffffff !important; font-weight:700; }
  .cr-expand-btn:hover { background:#4338ca !important; }

  .cr-stage-wrap {
    position:relative; width:100%; aspect-ratio:1/1; max-height:475px; margin:0 auto;
    border-radius:11px; overflow:hidden; background:#090e1a; border:1px solid #1e293b;
  }
  .cr-canvas { width:100%; height:100%; display:block; cursor:grab; }
  .cr-canvas:active { cursor:grabbing; }
  .cr-hover-badge {
    position:absolute; left:9px; top:9px; pointer-events:none;
    background:rgba(15,23,42,0.92); border:1px solid #818cf8; color:#f8fafc;
    font-size:11.5px; font-weight:700; padding:4px 9px; border-radius:7px;
    box-shadow:0 4px 12px rgba(0,0,0,0.45); max-width:74%;
  }
  .cr-corner-expand {
    position:absolute; right:9px; top:9px;
    background:rgba(15,23,42,0.82); backdrop-filter:blur(6px);
    border:1px solid rgba(148,163,184,0.35); color:#f8fafc;
    font-size:11px; font-weight:700; padding:4px 9px; border-radius:7px;
    cursor:pointer; opacity:0.88; transition:all 0.15s;
  }
  .cr-corner-expand:hover { opacity:1; background:#4f46e5; border-color:#818cf8; }
  .cr-stage-hint {
    position:absolute; left:9px; bottom:7px; pointer-events:none;
    font-size:10.2px; color:rgba(226,232,240,0.75);
    background:rgba(2,6,23,0.68); padding:2px 7px; border-radius:5px;
  }

  .cr-controls { display:flex; align-items:center; gap:7px; flex-wrap:wrap; }
  .cr-play-btn {
    border:none; background:#10b981; color:#022c22; font-weight:800; font-size:12px;
    padding:6px 12px; border-radius:8px; cursor:pointer; min-width:68px; transition:background 0.14s;
  }
  .cr-play-btn:hover { background:#34d399; }
  .cr-play-btn.is-playing { background:#f59e0b; color:#451a03; }
  .cr-step-btn {
    border:1px solid #334155; background:#1e293b; color:#cbd5e1;
    font-size:11px; font-weight:700; padding:5px 7px; border-radius:7px; cursor:pointer;
  }
  .cr-step-btn:hover { background:#334155; color:#ffffff; }

  .cr-scrubber-wrap { position:relative; flex:1; min-width:130px; height:24px; display:flex; align-items:center; }
  .cr-range { width:100%; accent-color:#6366f1; cursor:pointer; margin:0; z-index:2; }
  .cr-bm-layer { position:absolute; left:6px; right:6px; top:1px; height:7px; pointer-events:none; z-index:3; }
  .cr-bm-dot {
    position:absolute; top:0; transform:translateX(-50%);
    width:7px; height:7px; border-radius:50%; border:1px solid #0f172a;
    padding:0; cursor:pointer; pointer-events:auto;
  }
  .cr-bm-indigo { background:#818cf8; }
  .cr-bm-emerald { background:#34d399; }
  .cr-bm-rose { background:#fb7185; }
  .cr-bm-amber { background:#fbbf24; }

  .cr-speed-pills { display:flex; background:#1e293b; padding:2px; border-radius:7px; gap:2px; }
  .cr-spd-btn { border:none; background:transparent; color:#94a3b8; font-size:10.5px; font-weight:700; padding:3px 6.5px; border-radius:5px; cursor:pointer; }
  .cr-spd-btn.active { background:#4f46e5; color:#ffffff; }

  .cr-legend-bar { display:flex; justify-content:center; flex-wrap:wrap; gap:8px; font-size:10.3px; color:#94a3b8; }
  .cr-legend-bar span { display:inline-flex; align-items:center; gap:3.5px; }
  .cr-lg { width:8px; height:8px; border-radius:50%; display:inline-block; }
  .cr-lg-me { background:#facc15; box-shadow:0 0 0 1.5px #6366f1; }
  .cr-lg-aa-ally { background:#22c55e; width:9px; height:2.5px; border-radius:2px; }
  .cr-lg-aa-enemy { background:#ef4444; width:9px; height:2.5px; border-radius:2px; }
  .cr-lg-spell { background:#818cf8; width:11px; height:3px; border-radius:2px; }
  .cr-lg-ally-sp { background:#2dd4bf; width:11px; height:3px; border-radius:2px; }
  .cr-lg-enemy-sp { background:#fb923c; width:11px; height:3px; border-radius:2px; }
  .cr-lg-tower { background:#10b981; border:1px solid #ffffff; border-radius:2px; width:7px; height:7px; }

  /* Clickable & Auto-Synced Action Log Rows */
  .ms-row[data-sec] { cursor:pointer; transition:background 0.12s; }
  .ms-row[data-sec]:hover { background:#eef2ff !important; }
  .ms-row.is-now {
    background:#e0e7ff !important;
    border-left-color:#4f46e5 !important;
    box-shadow:inset 0 0 0 1px rgba(99,102,241,0.35);
  }

  /* Fullscreen Theater Modal for Combat Replay Player */
  .cr-theater-backdrop {
    position:fixed; inset:0; z-index:9999;
    background:rgba(2,6,23,0.86); backdrop-filter:blur(8px);
    display:none; align-items:center; justify-content:center; padding:18px;
  }
  .cr-theater-backdrop.open { display:flex; }
  .cr-theater-dialog {
    width:min(95vw, 1280px); max-height:93vh;
    background:#0f172a; border:1px solid #334155; border-radius:18px;
    padding:16px 20px; color:#f8fafc;
    display:flex; flex-direction:column; gap:12px;
    box-shadow:0 25px 60px -15px rgba(0,0,0,0.75);
    overflow:hidden;
  }
  .cr-th-header { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; border-bottom:1px solid #1e293b; padding-bottom:10px; }
  .cr-th-title h3 { margin:0; font-size:17px; color:#ffffff; }
  .cr-th-title span { font-size:12px; color:#94a3b8; }
  .cr-th-close {
    border:1px solid #475569; background:#1e293b; color:#f8fafc;
    font-size:12.5px; font-weight:700; padding:6px 14px; border-radius:9px; cursor:pointer;
  }
  .cr-th-close:hover { background:#e11d48; border-color:#f43f5e; }

  .cr-th-body { display:grid; grid-template-columns:minmax(360px, 1.35fr) 400px; gap:16px; align-items:start; overflow-y:auto; }
  .cr-th-stage-col { display:flex; flex-direction:column; gap:10px; }
  .cr-th-canvas-box {
    position:relative; width:100%; max-width:min(71vh, 720px); aspect-ratio:1/1; margin:0 auto;
    border-radius:14px; overflow:hidden; border:1px solid #334155; background:#090e1a;
  }
  .cr-th-log-col {
    background:#ffffff; color:#0f172a; border-radius:13px; padding:13px 14px;
    max-height:min(74vh, 735px); display:flex; flex-direction:column;
  }
  .cr-th-log-col .ms-feed { max-height:none; flex:1; overflow-y:auto; }
  @media (max-width:980px) {
    .cr-th-body { grid-template-columns:1fr; }
    .cr-th-log-col { max-height:260px; }
  }
"""


COMBAT_PLAYER_JS = """
(function() {
  const players = {};
  const imgCache = {};
  let activeTheaterId = null;

  function loadImg(src) {
    if (!src) return null;
    if (imgCache[src]) return imgCache[src];
    const im = new Image();
    im.src = src;
    imgCache[src] = im;
    return im;
  }

  function fmtMMSS(sec) {
    const neg = sec < 0;
    const abs = Math.floor(Math.abs(sec));
    const m = Math.floor(abs / 60);
    const s = abs % 60;
    return (neg ? '-' : '') + String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
  }

  function fmtTimeTenths(sec) {
    const neg = sec < 0;
    const abs = Math.abs(sec);
    const m = Math.floor(abs / 60);
    const s = Math.floor(abs % 60);
    const d = Math.floor((abs - Math.floor(abs)) * 10);
    return (neg ? '-' : '') + String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0') + '.' + d;
  }

  class CombatPlayer {
    constructor(id, data) {
      this.id = id;
      this.data = data;
      this.mapMin = (data.map_bounds && data.map_bounds.length === 2) ? Number(data.map_bounds[0]) : 58.5;
      this.mapMax = (data.map_bounds && data.map_bounds.length === 2) ? Number(data.map_bounds[1]) : 197.5;
      this.mapSpan = this.mapMax - this.mapMin;
      this.overscanMargin = 18.0; // Allows free panning well past map edges so edge/Lotus fights center effortlessly

      this.tStart = Number(data.start_sec);
      this.tEnd = Number(data.end_sec);
      this.t = this.tStart;
      this.playing = false;
      this.speed = 1.0;
      this.showRangeRing = true;
      this.showAttacks = true;
      this.camMode = 'focus';
      this.zoom = 1.0;
      this.panX = 0.0;
      this.panY = 0.0;
      this.lastRafTs = 0;

      this.mapImg = loadImg(data.map_href);
      this.heroBySlot = {};
      (data.heroes || []).forEach(h => {
        this.heroBySlot[h.slot] = h;
        if (h.icon) loadImg(h.icon);
      });

      this.cardEl = document.getElementById('cr-card-' + id);
      this.inlineCanvas = document.getElementById('cr-canvas-' + id);
      this.theaterCanvas = null;
      this.feedContainer = this.cardEl ? this.cardEl.closest('.micro-card')?.querySelector('.ms-feed') : null;

      if (this.inlineCanvas) {
        this.bindCanvasGestures(this.inlineCanvas, this.cardEl.querySelector('[data-role="hover-tip"]'));
      }
      if (this.mapImg && !this.mapImg.complete) {
        this.mapImg.addEventListener('load', () => this.render());
      }
      this.render();
    }

    getActiveCanvas() {
      return this.theaterCanvas || this.inlineCanvas;
    }

    getBaseViewport() {
      if (this.camMode === 'full') {
        const pad = 4.0;
        return { minX: this.mapMin - pad, maxX: this.mapMax + pad, minY: this.mapMin - pad, maxY: this.mapMax + pad };
      }
      const b = this.data.bbox || { min_x: this.mapMin, max_x: this.mapMax, min_y: this.mapMin, max_y: this.mapMax };
      return { minX: b.min_x, maxX: b.max_x, minY: b.min_y, maxY: b.max_y };
    }

    getCurrentViewport() {
      const base = this.getBaseViewport();
      const baseSpan = Math.max(18.0, base.maxX - base.minX);
      const span = Math.max(14.0, Math.min(this.mapSpan + 16.0, baseSpan / this.zoom));
      const baseCx = (base.minX + base.maxX) / 2.0;
      const baseCy = (base.minY + base.maxY) / 2.0;
      const half = span / 2.0;
      const limMin = this.mapMin - this.overscanMargin + half;
      const limMax = this.mapMax + this.overscanMargin - half;
      let cx = baseCx + this.panX;
      let cy = baseCy + this.panY;
      if (limMin <= limMax) {
        cx = Math.max(limMin, Math.min(limMax, cx));
        cy = Math.max(limMin, Math.min(limMax, cy));
      }
      // Keep panX/panY clamped to actual cx/cy so dragging never accumulates dead wall lag!
      this.panX = cx - baseCx;
      this.panY = cy - baseCy;
      return { minX: cx - half, maxX: cx + half, minY: cy - half, maxY: cy + half, span: span };
    }

    bindCanvasGestures(canvas, tipEl) {
      let dragging = false;
      let lx = 0, ly = 0;

      canvas.addEventListener('wheel', (e) => {
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.18 : (1 / 1.18);
        this.zoom = Math.max(0.85, Math.min(5.0, this.zoom * factor));
        this.render();
      }, { passive: false });

      canvas.addEventListener('mousedown', (e) => {
        dragging = true;
        lx = e.clientX;
        ly = e.clientY;
      });

      window.addEventListener('mousemove', (e) => {
        if (dragging) {
          const rect = canvas.getBoundingClientRect();
          if (rect.width <= 0) return;
          const vp = this.getCurrentViewport();
          const dxGrid = ((e.clientX - lx) / rect.width) * vp.span;
          const dyGrid = ((e.clientY - ly) / rect.height) * vp.span;
          lx = e.clientX;
          ly = e.clientY;
          this.panX -= dxGrid;
          this.panY += dyGrid;
          this.render();
          return;
        }
        // Hover hit-test on Towers & Heroes for instant fall-time / status tooltip
        if (!tipEl || e.target !== canvas) return;
        const rect = canvas.getBoundingClientRect();
        if (rect.width <= 0) return;
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;
        const vp = this.getCurrentViewport();
        const gx = vp.minX + (mx / rect.width) * vp.span;
        const gy = vp.maxY - (my / rect.height) * vp.span;
        const hitThresh = (14.0 / rect.width) * vp.span;

        let foundTip = '';
        for (const tw of (this.data.towers || [])) {
          if (Math.hypot(tw.x - gx, tw.y - gy) <= hitThresh) {
            const aliveNow = (tw.destroyed_sec == null || this.t < tw.destroyed_sec);
            if (aliveNow) {
              const later = tw.destroyed_sec != null ? `（后续于 ${fmtMMSS(tw.destroyed_sec)} 告破）` : '（全场未掉）';
              foundTip = `🛡️ ${tw.name_cn} · 当前存活${later}`;
            } else {
              foundTip = `✖ ${tw.name_cn} · 已于 ${fmtMMSS(tw.destroyed_sec)} 告破`;
            }
            break;
          }
        }
        if (foundTip) {
          tipEl.textContent = foundTip;
          tipEl.style.display = 'block';
        } else {
          tipEl.style.display = 'none';
        }
      });

      canvas.addEventListener('mouseleave', () => {
        if (tipEl) tipEl.style.display = 'none';
      });
      window.addEventListener('mouseup', () => { dragging = false; });
    }

    interpolateUnits(t) {
      const frames = this.data.frames || [];
      if (!frames.length) return {};
      let lo = 0, hi = frames.length - 1;
      if (t <= frames[0].t) { hi = 0; }
      else if (t >= frames[hi].t) { lo = hi; }
      else {
        while (hi - lo > 1) {
          const mid = (lo + hi) >> 1;
          if (frames[mid].t <= t) lo = mid;
          else hi = mid;
        }
      }
      const f0 = frames[lo], f1 = frames[hi];
      const dt = f1.t - f0.t;
      const alpha = dt > 0.0001 ? Math.max(0, Math.min(1, (t - f0.t) / dt)) : 0;
      const m0 = {}, m1 = {};
      (f0.u || []).forEach(u => { m0[u[0]] = u; });
      (f1.u || []).forEach(u => { m1[u[0]] = u; });

      const out = {};
      Object.keys(this.heroBySlot).forEach(sk => {
        const slot = Number(sk);
        const a = m0[slot] || m1[slot];
        const b = m1[slot] || m0[slot];
        if (!a || !b) return;
        const dist = Math.hypot(b[1] - a[1], b[2] - a[2]);
        // Blink / TP / Haunt teleport (>13.5 grid cells in 0.25s): snap cleanly without sliding across terrain
        const useSnap = dist > 13.5;
        const x = useSnap ? (alpha < 0.5 ? a[1] : b[1]) : (a[1] + (b[1] - a[1]) * alpha);
        const y = useSnap ? (alpha < 0.5 ? a[2] : b[2]) : (a[2] + (b[2] - a[2]) * alpha);
        const hp = Math.round(a[3] + (b[3] - a[3]) * alpha);
        const alive = (alpha < 0.5 ? a[4] : b[4]) === 1;
        out[slot] = { slot, x, y, hp, alive, blinked: (useSnap && alpha >= 0.4 && alpha <= 0.95) };
      });
      return out;
    }

    syncUI() {
      const containers = [this.cardEl];
      if (activeTheaterId === this.id) {
        containers.push(document.getElementById('cr-theater-dialog'));
      }
      const clockStr = fmtTimeTenths(this.t);
      containers.forEach(box => {
        if (!box) return;
        const clk = box.querySelector('[data-role="clock"]');
        if (clk) clk.textContent = clockStr;
        const scr = box.querySelector('[data-role="scrubber"]');
        if (scr) scr.value = this.t.toFixed(2);
        const pb = box.querySelector('[data-role="play-btn"]');
        if (pb) {
          pb.textContent = this.playing ? '⏸ 暂停' : '▶ 播放';
          pb.classList.toggle('is-playing', this.playing);
        }
      });

      const secNow = Math.floor(this.t + 0.12);
      const feeds = [this.feedContainer];
      if (activeTheaterId === this.id) {
        feeds.push(document.getElementById('cr-th-feed'));
      }
      feeds.forEach(fd => {
        if (!fd) return;
        let activeRow = null;
        fd.querySelectorAll('.ms-row[data-sec]').forEach(r => {
          if (r.style.display === 'none') return;
          const rs = Number(r.getAttribute('data-sec'));
          const hit = (rs === secNow);
          r.classList.toggle('is-now', hit);
          if (hit && !activeRow) activeRow = r;
        });
        if (this.playing && activeRow) {
          const topRel = activeRow.offsetTop - fd.offsetTop;
          if (topRel < fd.scrollTop || topRel > fd.scrollTop + fd.clientHeight - 44) {
            fd.scrollTop = Math.max(0, topRel - fd.clientHeight * 0.35);
          }
        }
      });
    }

    render() {
      this.syncUI();
      const canvas = this.getActiveCanvas();
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      const cssSize = rect.width > 40 ? rect.width : (canvas === this.theaterCanvas ? 680 : 450);
      const dpr = Math.min(2.2, window.devicePixelRatio || 1);
      const pxSize = Math.round(cssSize * dpr);
      if (canvas.width !== pxSize || canvas.height !== pxSize) {
        canvas.width = pxSize;
        canvas.height = pxSize;
      }
      const ctx = canvas.getContext('2d');
      ctx.save();
      ctx.scale(dpr, dpr);
      const W = cssSize, H = cssSize;
      const isLarge = W >= 560;

      // Sleek tactical dark overscan background (visible when camera pans beyond map edge!)
      ctx.fillStyle = '#090e1a';
      ctx.fillRect(0, 0, W, H);

      const vp = this.getCurrentViewport();
      const toScreen = (gx, gy) => ({
        x: ((gx - vp.minX) / vp.span) * W,
        y: ((vp.maxY - gy) / vp.span) * H
      });

      // 1. Calibrated 7.42 Terrain Basemap with Edge-Safe Overscan Sub-Rect Clipping!
      if (this.mapImg && this.mapImg.complete && this.mapImg.naturalWidth > 0) {
        const visMinX = Math.max(this.mapMin, vp.minX);
        const visMaxX = Math.min(this.mapMax, vp.maxX);
        const visMinY = Math.max(this.mapMin, vp.minY);
        const visMaxY = Math.min(this.mapMax, vp.maxY);

        if (visMaxX > visMinX && visMaxY > visMinY) {
          const imgW = this.mapImg.naturalWidth;
          const imgH = this.mapImg.naturalHeight;
          const sx = ((visMinX - this.mapMin) / this.mapSpan) * imgW;
          const sy = ((this.mapMax - visMaxY) / this.mapSpan) * imgH;
          const sw = ((visMaxX - visMinX) / this.mapSpan) * imgW;
          const sh = ((visMaxY - visMinY) / this.mapSpan) * imgH;

          const topLeft = toScreen(visMinX, visMaxY);
          const botRight = toScreen(visMaxX, visMinY);
          const dw = botRight.x - topLeft.x;
          const dh = botRight.y - topLeft.y;

          ctx.drawImage(this.mapImg, sx, sy, sw, sh, topLeft.x, topLeft.y, dw, dh);
          ctx.fillStyle = 'rgba(2, 6, 23, 0.17)';
          ctx.fillRect(topLeft.x, topLeft.y, dw, dh);
          // Subtle map boundary frame when overscan border is visible
          ctx.strokeStyle = 'rgba(148, 163, 184, 0.26)';
          ctx.lineWidth = 1.2;
          ctx.strokeRect(topLeft.x, topLeft.y, dw, dh);
        }
      }

      // 2. Live 22 Dynamic Towers (Standing Fortress + 700-range aura vs Fallen Ruin + Collapse Shockwave)
      (this.data.towers || []).forEach(tw => {
        const tp = toScreen(tw.x, tw.y);
        if (tp.x < -30 || tp.x > W + 30 || tp.y < -30 || tp.y > H + 30) return;
        const aliveNow = (tw.destroyed_sec == null || this.t < tw.destroyed_sec);
        const sz = isLarge ? (tw.tier < 4 ? 12 : 9.5) : (tw.tier < 4 ? 9.5 : 7.5);
        const half = sz / 2;

        ctx.save();
        if (aliveNow) {
          // Subtle 700-unit (~5.47 grid cells) tower attack/true-sight perimeter when zoomed onto battleground
          if (vp.span <= 78.0) {
            const rTower = (5.47 / vp.span) * W;
            ctx.beginPath();
            ctx.arc(tp.x, tp.y, rTower, 0, Math.PI * 2);
            ctx.strokeStyle = tw.is_ally ? 'rgba(16, 185, 129, 0.20)' : 'rgba(244, 63, 94, 0.22)';
            ctx.lineWidth = 1.1;
            ctx.setLineDash([3, 3]);
            ctx.stroke();
            ctx.setLineDash([]);
          }
          ctx.fillStyle = tw.is_ally ? '#10b981' : '#f43f5e';
          ctx.strokeStyle = '#ffffff';
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.roundRect(tp.x - half, tp.y - half, sz, sz, 2.5);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = '#ffffff';
          ctx.beginPath();
          ctx.arc(tp.x, tp.y, isLarge ? 2.2 : 1.7, 0, Math.PI * 2);
          ctx.fill();
        } else {
          // Tower collapse burst animation if destroyed right during playback!
          const sinceFall = this.t - tw.destroyed_sec;
          if (sinceFall >= 0 && sinceFall <= 1.8) {
            const fp = sinceFall / 1.8;
            ctx.beginPath();
            ctx.arc(tp.x, tp.y, 10 + fp * 28, 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(251, 191, 36, ${1 - fp})`;
            ctx.lineWidth = 2.6;
            ctx.stroke();
          }
          const rim = tw.is_ally ? '#6ee7b7' : '#fda4af';
          ctx.fillStyle = 'rgba(15, 23, 42, 0.82)';
          ctx.strokeStyle = rim;
          ctx.lineWidth = 1.2;
          ctx.setLineDash([2, 1.5]);
          ctx.beginPath();
          ctx.roundRect(tp.x - half, tp.y - half, sz, sz, 2);
          ctx.fill();
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.strokeStyle = rim;
          ctx.beginPath();
          ctx.moveTo(tp.x - 2.5, tp.y - 2.5); ctx.lineTo(tp.x + 2.5, tp.y + 2.5);
          ctx.moveTo(tp.x + 2.5, tp.y - 2.5); ctx.lineTo(tp.x - 2.5, tp.y + 2.5);
          ctx.stroke();
        }
        ctx.restore();
      });

      const units = this.interpolateUnits(this.t);

      // 3. YOUR 850-unit (~6.65 grid cells) Pos 4 Safe Cast Positioning Ring
      const meHero = (this.data.heroes || []).find(h => h.is_me);
      if (this.showRangeRing && meHero && units[meHero.slot] && units[meHero.slot].alive) {
        const mp = toScreen(units[meHero.slot].x, units[meHero.slot].y);
        const r850 = (6.65 / vp.span) * W;
        ctx.save();
        ctx.beginPath();
        ctx.arc(mp.x, mp.y, r850, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(250, 204, 21, 0.42)';
        ctx.lineWidth = 1.4;
        ctx.setLineDash([5, 4]);
        ctx.stroke();
        ctx.fillStyle = 'rgba(250, 204, 21, 0.035)';
        ctx.fill();
        ctx.restore();
      }

      // 4. Fallen Hero Tombstones & Kill Shockwaves
      (this.data.kills || []).forEach(kl => {
        if (this.t < kl.t) return;
        let gx = kl.x, gy = kl.y;
        if ((gx == null || gy == null) && units[kl.victim]) {
          gx = units[kl.victim].x; gy = units[kl.victim].y;
        }
        if (gx == null || gy == null) return;
        const kp = toScreen(gx, gy);
        const age = this.t - kl.t;
        if (age <= 1.4) {
          const p = age / 1.4;
          ctx.save();
          ctx.beginPath();
          ctx.arc(kp.x, kp.y, 14 + p * 34, 0, Math.PI * 2);
          ctx.strokeStyle = kl.is_ally_dead ? `rgba(244,63,94,${(1 - p) * 0.9})` : `rgba(16,185,129,${(1 - p) * 0.9})`;
          ctx.lineWidth = 2.6;
          ctx.stroke();
          ctx.restore();
        }
        ctx.save();
        ctx.beginPath();
        ctx.arc(kp.x, kp.y, isLarge ? 11 : 9, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(15, 23, 42, 0.86)';
        ctx.fill();
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = kl.is_ally_dead ? '#fb7185' : '#34d399';
        ctx.stroke();
        ctx.fillStyle = kl.is_ally_dead ? '#fda4af' : '#6ee7b7';
        ctx.font = `bold ${isLarge ? 11 : 9.5}px sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('✕', kp.x, kp.y + 0.5);
        ctx.restore();
      });

      // 5. Allied Green (#22c55e) & Enemy Red (#ef4444) Basic Auto-Attack Projectiles!
      if (this.showAttacks && this.data.attacks) {
        const flightDur = 0.34;
        for (let i = 0; i < this.data.attacks.length; i++) {
          const aa = this.data.attacks[i];
          const t0 = aa[0] - 0.05;
          if (this.t < t0 || this.t > t0 + flightDur) continue;
          const su = units[aa[1]], du = units[aa[2]];
          if (!su || !du) continue;
          const p = (this.t - t0) / flightDur;
          const isAlly = aa[3] === 1;
          const mainCol = isAlly ? '#22c55e' : '#ef4444';
          const tipCol = isAlly ? '#bbf7d0' : '#fecaca';

          const sp = toScreen(su.x, su.y);
          const dp = toScreen(du.x, du.y);
          const tailP = Math.max(0, p - 0.34);
          const tx0 = sp.x + (dp.x - sp.x) * tailP;
          const ty0 = sp.y + (dp.y - sp.y) * tailP;
          const tx1 = sp.x + (dp.x - sp.x) * p;
          const ty1 = sp.y + (dp.y - sp.y) * p;

          ctx.save();
          ctx.beginPath();
          ctx.moveTo(tx0, ty0);
          ctx.lineTo(tx1, ty1);
          ctx.strokeStyle = mainCol;
          ctx.lineWidth = isLarge ? 2.3 : 1.8;
          ctx.lineCap = 'round';
          ctx.shadowColor = mainCol;
          ctx.shadowBlur = 6;
          ctx.stroke();

          ctx.beginPath();
          ctx.arc(tx1, ty1, isLarge ? 3.1 : 2.5, 0, Math.PI * 2);
          ctx.fillStyle = tipCol;
          ctx.fill();

          if (p >= 0.82) {
            ctx.beginPath();
            ctx.arc(dp.x, dp.y, (p - 0.82) * 55 + 4, 0, Math.PI * 2);
            ctx.strokeStyle = isAlly ? 'rgba(34,197,94,0.55)' : 'rgba(239,68,68,0.55)';
            ctx.lineWidth = 1.4;
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // 6. All 10 Heroes' Skill & Key Tactical Item Laser Vectors & Floating Callouts
      const colorMap = {
        indigo: '#818cf8',
        emerald: '#34d399',
        teal: '#2dd4bf',
        rose: '#fb7185',
        orange: '#fb923c',
        amber: '#fbbf24',
        cyan: '#38bdf8',
        coral: '#fda4af'
      };
      const callouts = [];
      (this.data.beams || []).forEach(bm => {
        const dur = bm.dur || 1.2;
        if (this.t < bm.t || this.t > bm.t + dur) return;
        const srcU = units[bm.src];
        if (!srcU) return;
        const prog = (this.t - bm.t) / dur;
        const alpha = Math.max(0.14, 1.0 - Math.pow(prog, 1.45));
        const col = colorMap[bm.color] || '#818cf8';
        const sp = toScreen(srcU.x, srcU.y);
        const prio = bm.prio || 1;

        if (bm.dst != null && units[bm.dst]) {
          const dp = toScreen(units[bm.dst].x, units[bm.dst].y);
          ctx.save();
          ctx.globalAlpha = alpha;
          ctx.beginPath();
          ctx.moveTo(sp.x, sp.y);
          ctx.lineTo(dp.x, dp.y);
          ctx.strokeStyle = col;
          ctx.lineWidth = prio >= 3 ? (isLarge ? 3.5 : 2.7) : (isLarge ? 2.5 : 1.9);
          ctx.shadowColor = col;
          ctx.shadowBlur = prio >= 3 ? 11 : 6;
          ctx.stroke();

          const headT = Math.min(1.0, prog * 2.5);
          const hx = sp.x + (dp.x - sp.x) * headT;
          const hy = sp.y + (dp.y - sp.y) * headT;
          ctx.beginPath();
          ctx.arc(hx, hy, prio >= 3 ? 4.6 : 3.5, 0, Math.PI * 2);
          ctx.fillStyle = '#ffffff';
          ctx.fill();
          ctx.restore();

          if (bm.label) {
            callouts.push({
              x: (sp.x * 0.35 + dp.x * 0.65),
              y: (sp.y * 0.35 + dp.y * 0.65) - 12 - prog * 13,
              text: bm.label, col, alpha, prio
            });
          }
        } else {
          ctx.save();
          ctx.globalAlpha = alpha;
          ctx.beginPath();
          ctx.arc(sp.x, sp.y, (isLarge ? 17 : 13) + prog * (isLarge ? 34 : 24), 0, Math.PI * 2);
          ctx.strokeStyle = col;
          ctx.lineWidth = prio >= 2 ? 2.5 : 1.8;
          ctx.stroke();
          ctx.restore();
          if (bm.label) {
            callouts.push({
              x: sp.x,
              y: sp.y - (isLarge ? 29 : 23) - prog * 12,
              text: bm.label, col, alpha, prio
            });
          }
        }
      });

      // 7. Render All 10 Heroes (Allies/Enemies first, YOUR hero topmost!)
      const heroOrder = (this.data.heroes || []).slice().sort((a, b) => (a.is_me ? 1 : 0) - (b.is_me ? 1 : 0));
      const hRad = isLarge ? 18.5 : 13.8;

      heroOrder.forEach(h => {
        const u = units[h.slot];
        if (!u || !u.alive) return;
        const p = toScreen(u.x, u.y);
        if (p.x < -50 || p.x > W + 50 || p.y < -50 || p.y > H + 50) return;

        ctx.save();
        if (u.blinked) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, hRad + 9, 0, Math.PI * 2);
          ctx.strokeStyle = '#38bdf8';
          ctx.lineWidth = 2.5;
          ctx.stroke();
        }

        const activeAura = (this.data.auras || []).find(a => a.slot === h.slot && a.t0 <= this.t && this.t <= a.t1);
        if (activeAura) {
          const auraCols = { bkb: '#facc15', ghost: '#34d399', glimmer: '#c084fc', eul: '#38bdf8', stun: '#fb7185' };
          const ac = auraCols[activeAura.kind] || '#facc15';
          ctx.beginPath();
          ctx.arc(p.x, p.y, hRad + 5.5, 0, Math.PI * 2);
          ctx.strokeStyle = ac;
          ctx.lineWidth = 3.0;
          ctx.shadowColor = ac;
          ctx.shadowBlur = 9;
          ctx.stroke();
          ctx.shadowBlur = 0;
        }

        if (h.is_me) {
          ctx.beginPath();
          ctx.arc(p.x, p.y, hRad + 3.6, 0, Math.PI * 2);
          ctx.strokeStyle = '#6366f1';
          ctx.lineWidth = 2.2;
          ctx.stroke();
        }

        ctx.beginPath();
        ctx.arc(p.x, p.y, hRad, 0, Math.PI * 2);
        ctx.fillStyle = h.is_ally ? '#064e3b' : '#4c0519';
        ctx.fill();
        ctx.save();
        ctx.clip();
        const himg = h.icon ? imgCache[h.icon] : null;
        if (himg && himg.complete && himg.naturalWidth > 0) {
          ctx.drawImage(himg, p.x - hRad, p.y - hRad, hRad * 2, hRad * 2);
        } else {
          ctx.fillStyle = '#ffffff';
          ctx.font = `bold ${isLarge ? 12 : 10}px sans-serif`;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText((h.hero_cn || '?').slice(0, 1), p.x, p.y);
        }
        ctx.restore();

        ctx.beginPath();
        ctx.arc(p.x, p.y, hRad, 0, Math.PI * 2);
        ctx.strokeStyle = h.is_me ? '#facc15' : (h.is_ally ? '#10b981' : '#f43f5e');
        ctx.lineWidth = h.is_me ? 3.0 : 2.3;
        ctx.stroke();

        // Overhead HP Bar
        const bw = isLarge ? 42 : 31;
        const bh = isLarge ? 5.2 : 4.2;
        const bx = p.x - bw / 2;
        const by = p.y - hRad - bh - 4;
        ctx.fillStyle = 'rgba(2, 6, 23, 0.88)';
        ctx.fillRect(bx - 1, by - 1, bw + 2, bh + 2);
        const hpRatio = Math.max(0, Math.min(1, u.hp / 100.0));
        ctx.fillStyle = h.is_ally ? (hpRatio > 0.35 ? '#22c55e' : '#eab308') : '#fb7185';
        ctx.fillRect(bx, by, bw * hpRatio, bh);

        const labelTxt = activeAura ? `${h.is_me ? '你' : h.hero_cn.slice(0, 2)}·${activeAura.tag}` : (h.is_me ? `★你(${h.hero_cn.slice(0, 2)})` : h.hero_cn.slice(0, 3));
        ctx.font = `${h.is_me || activeAura ? '700' : '600'} ${isLarge ? 11 : 9.4}px -apple-system,"PingFang SC","Microsoft YaHei",sans-serif`;
        const tw = ctx.measureText(labelTxt).width + 7;
        const ly = p.y + hRad + (isLarge ? 11 : 9);
        ctx.fillStyle = h.is_me ? 'rgba(79, 70, 229, 0.92)' : (activeAura ? 'rgba(15, 23, 42, 0.92)' : 'rgba(15, 23, 42, 0.76)');
        ctx.beginPath();
        ctx.roundRect(p.x - tw / 2, ly - 7, tw, 14, 4);
        ctx.fill();
        ctx.fillStyle = h.is_me ? '#fef08a' : '#f8fafc';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(labelTxt, p.x, ly);
        ctx.restore();
      });

      // 8. Floating Action Callout Pills (prioritized so self/ult callouts always show cleanly)
      callouts.sort((a, b) => (a.prio - b.prio));
      const maxPills = isLarge ? 8 : 6;
      callouts.slice(-maxPills).forEach(c => {
        ctx.save();
        ctx.globalAlpha = Math.min(1, c.alpha + 0.15);
        ctx.font = `700 ${isLarge ? 11.2 : 9.6}px -apple-system,"PingFang SC","Microsoft YaHei",sans-serif`;
        const padX = 6.5;
        const tw = ctx.measureText(c.text).width + padX * 2;
        const cx = Math.max(tw / 2 + 4, Math.min(W - tw / 2 - 4, c.x));
        const cy = Math.max(14, Math.min(H - 14, c.y));
        ctx.fillStyle = 'rgba(15, 23, 42, 0.91)';
        ctx.strokeStyle = c.col;
        ctx.lineWidth = c.prio >= 3 ? 1.7 : 1.25;
        ctx.beginPath();
        ctx.roundRect(cx - tw / 2, cy - 8.5, tw, 17, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = '#f8fafc';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(c.text, cx, cy);
        ctx.restore();
      });

      ctx.restore();
    }

    tick(nowTs) {
      if (!this.playing) return;
      if (!this.lastRafTs) this.lastRafTs = nowTs;
      const dtSec = Math.min(0.08, (nowTs - this.lastRafTs) / 1000.0);
      this.lastRafTs = nowTs;
      this.t += dtSec * this.speed;
      if (this.t >= this.tEnd) {
        this.t = this.tEnd;
        this.playing = false;
        this.render();
        return;
      }
      this.render();
      requestAnimationFrame((ts) => this.tick(ts));
    }

    togglePlay() {
      if (this.playing) {
        this.playing = false;
        this.render();
      } else {
        if (this.t >= this.tEnd - 0.05) this.t = this.tStart;
        this.playing = true;
        this.lastRafTs = 0;
        requestAnimationFrame((ts) => this.tick(ts));
      }
    }

    seek(targetSec) {
      this.t = Math.max(this.tStart, Math.min(this.tEnd, Number(targetSec)));
      this.render();
    }
  }

  function getPlayer(id) {
    if (players[id]) return players[id];
    const el = document.getElementById('cr-data-' + id);
    if (!el) return null;
    try {
      const data = JSON.parse(el.textContent);
      players[id] = new CombatPlayer(id, data);
      return players[id];
    } catch (e) {
      return null;
    }
  }

  function ensureTheaterModal() {
    let modal = document.getElementById('cr-theater-modal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'cr-theater-modal';
    modal.className = 'cr-theater-backdrop';
    modal.innerHTML = `
      <div class="cr-theater-dialog" id="cr-theater-dialog" onclick="event.stopPropagation()">
        <div class="cr-th-header">
          <div class="cr-th-title">
            <h3 id="cr-th-heading">团战动态战术回放</h3>
            <span id="cr-th-sub">任意倍率按住拖拽自由平移（边缘团战不裁切）· 滚轮缩放 · 悬停防御塔查看掉塔时间</span>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <div class="cr-clock-box" style="margin-right:6px;">
              <span class="cr-live-dot"></span>
              <strong class="cr-time-readout" data-role="clock">00:00.0</strong>
              <span class="cr-time-total" id="cr-th-end">/ 00:00</span>
            </div>
            <button type="button" class="cr-tbtn active" id="cr-th-focus-btn">🎯 聚焦战场</button>
            <button type="button" class="cr-tbtn" id="cr-th-full-btn">🗺️ 全图</button>
            <button type="button" class="cr-tbtn" id="cr-th-reset-btn">↺ 重置</button>
            <button type="button" class="cr-tbtn active" id="cr-th-aa-btn">⚔️ 普攻</button>
            <button type="button" class="cr-tbtn" id="cr-th-zoom-in">➕ 放大</button>
            <button type="button" class="cr-tbtn" id="cr-th-zoom-out">➖ 缩小</button>
            <button type="button" class="cr-th-close" onclick="closeCombatTheater()">✕ 退出全屏 (ESC)</button>
          </div>
        </div>
        <div class="cr-th-body">
          <div class="cr-th-stage-col">
            <div class="cr-th-canvas-box">
              <canvas id="cr-th-canvas" class="cr-canvas" width="720" height="720"></canvas>
              <div class="cr-hover-badge" id="cr-th-hover-tip" style="display:none;"></div>
            </div>
            <div class="cr-controls">
              <button type="button" class="cr-play-btn" data-role="play-btn" id="cr-th-play">▶ 播放</button>
              <button type="button" class="cr-step-btn" id="cr-th-prev">-0.5s</button>
              <button type="button" class="cr-step-btn" id="cr-th-next">+0.5s</button>
              <div class="cr-scrubber-wrap">
                <input type="range" class="cr-range" data-role="scrubber" id="cr-th-scrub" step="0.05"/>
                <div class="cr-bm-layer" id="cr-th-bms"></div>
              </div>
              <div class="cr-speed-pills" id="cr-th-speeds">
                <button type="button" class="cr-spd-btn" data-spd="0.5">0.5x</button>
                <button type="button" class="cr-spd-btn active" data-spd="1">1x</button>
                <button type="button" class="cr-spd-btn" data-spd="2">2x</button>
              </div>
            </div>
          </div>
          <div class="cr-th-log-col">
            <div class="mc-subhead" style="margin-bottom:8px;">全员逐秒关键序列（点击任意行立刻跳至该秒画面）</div>
            <div class="ms-feed" id="cr-th-feed"></div>
          </div>
        </div>
      </div>
    `;
    modal.addEventListener('click', () => window.closeCombatTheater());
    document.body.appendChild(modal);
    return modal;
  }

  window.toggleCombatPlay = function(id) {
    const p = getPlayer(id);
    if (p) p.togglePlay();
  };
  window.seekCombatPlayer = function(id, sec, ev) {
    if (ev) ev.stopPropagation();
    const p = getPlayer(id);
    if (p) p.seek(Number(sec));
  };
  window.scrubCombatPlayer = function(id, val) {
    const p = getPlayer(id);
    if (p) { p.playing = false; p.seek(Number(val)); }
  };
  window.stepCombatPlayer = function(id, delta) {
    const p = getPlayer(id);
    if (p) { p.playing = false; p.seek(p.t + Number(delta)); }
  };
  window.setCombatSpeed = function(id, spd, btn) {
    const p = getPlayer(id);
    if (!p) return;
    p.speed = Number(spd);
    if (btn && btn.parentElement) {
      btn.parentElement.querySelectorAll('.cr-spd-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }
  };
  window.setCombatCamera = function(id, mode) {
    const p = getPlayer(id);
    if (!p) return;
    p.camMode = mode;
    p.zoom = 1.0;
    p.panX = 0;
    p.panY = 0;
    if (p.cardEl) {
      const fb = p.cardEl.querySelector('[data-role="cam-focus"]');
      const fl = p.cardEl.querySelector('[data-role="cam-full"]');
      if (fb) fb.classList.toggle('active', mode === 'focus');
      if (fl) fl.classList.toggle('active', mode === 'full');
    }
    p.render();
  };
  window.resetCombatView = function(id) {
    const p = getPlayer(id);
    if (!p) return;
    p.zoom = 1.0;
    p.panX = 0;
    p.panY = 0;
    p.render();
  };
  window.toggleCombatRangeRing = function(id, btn) {
    const p = getPlayer(id);
    if (!p) return;
    p.showRangeRing = !p.showRangeRing;
    if (btn) btn.classList.toggle('active', p.showRangeRing);
    p.render();
  };
  window.toggleCombatAttacks = function(id, btn) {
    const p = getPlayer(id);
    if (!p) return;
    p.showAttacks = !p.showAttacks;
    if (btn) btn.classList.toggle('active', p.showAttacks);
    p.render();
  };
  window.filterMicroFeed = function(btn, mode) {
    const wrap = btn.closest('.mc-feed-col');
    if (!wrap) return;
    wrap.querySelectorAll('.mf-filter-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    wrap.querySelectorAll('.ms-row').forEach(row => {
      if (mode === 'all') {
        row.style.display = '';
      } else {
        row.style.display = row.getAttribute('data-me') === '1' ? '' : 'none';
      }
    });
  };
  window.copyDotaGotoCmd = function(cmd, btn) {
    if (!cmd) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(cmd);
    }
    if (btn) {
      const old = btn.textContent;
      btn.textContent = '✅ 已复制';
      setTimeout(() => { btn.textContent = old; }, 1600);
    }
  };

  window.openCombatTheater = function(id) {
    const p = getPlayer(id);
    if (!p) return;
    const modal = ensureTheaterModal();
    activeTheaterId = id;
    document.getElementById('cr-th-heading').textContent = (p.data.title || '团战动态回放') + ' · ' + (p.data.outcome || '');
    document.getElementById('cr-th-end').textContent = '/ ' + fmtTimeTenths(p.tEnd).slice(0, 5);

    const thCanvas = document.getElementById('cr-th-canvas');
    const freshCanvas = thCanvas.cloneNode(true);
    thCanvas.parentNode.replaceChild(freshCanvas, thCanvas);
    p.theaterCanvas = freshCanvas;
    p.bindCanvasGestures(freshCanvas, document.getElementById('cr-th-hover-tip'));

    const scrub = document.getElementById('cr-th-scrub');
    scrub.min = p.tStart.toFixed(2);
    scrub.max = p.tEnd.toFixed(2);
    scrub.value = p.t.toFixed(2);
    scrub.oninput = () => window.scrubCombatPlayer(id, scrub.value);

    const inlineBms = p.cardEl ? p.cardEl.querySelector('.cr-bm-layer') : null;
    document.getElementById('cr-th-bms').innerHTML = inlineBms ? inlineBms.innerHTML : '';

    document.getElementById('cr-th-play').onclick = () => p.togglePlay();
    document.getElementById('cr-th-prev').onclick = () => window.stepCombatPlayer(id, -0.5);
    document.getElementById('cr-th-next').onclick = () => window.stepCombatPlayer(id, 0.5);
    document.getElementById('cr-th-reset-btn').onclick = () => window.resetCombatView(id);
    const aaBtn = document.getElementById('cr-th-aa-btn');
    aaBtn.classList.toggle('active', p.showAttacks);
    aaBtn.onclick = function() { window.toggleCombatAttacks(id, this); };

    document.getElementById('cr-th-focus-btn').onclick = function() {
      this.classList.add('active');
      document.getElementById('cr-th-full-btn').classList.remove('active');
      window.setCombatCamera(id, 'focus');
    };
    document.getElementById('cr-th-full-btn').onclick = function() {
      this.classList.add('active');
      document.getElementById('cr-th-focus-btn').classList.remove('active');
      window.setCombatCamera(id, 'full');
    };
    document.getElementById('cr-th-zoom-in').onclick = () => { p.zoom = Math.min(5.0, p.zoom * 1.3); p.render(); };
    document.getElementById('cr-th-zoom-out').onclick = () => {
      p.zoom = Math.max(0.85, p.zoom / 1.3);
      p.render();
    };
    document.querySelectorAll('#cr-th-speeds .cr-spd-btn').forEach(b => {
      const s = Number(b.getAttribute('data-spd'));
      b.classList.toggle('active', Math.abs(s - p.speed) < 0.05);
      b.onclick = () => window.setCombatSpeed(id, s, b);
    });

    const thFeed = document.getElementById('cr-th-feed');
    thFeed.innerHTML = p.feedContainer ? p.feedContainer.innerHTML : '';
    thFeed.querySelectorAll('.ms-row').forEach(r => { r.style.display = ''; });

    modal.classList.add('open');
    requestAnimationFrame(() => p.render());
  };

  window.closeCombatTheater = function() {
    const modal = document.getElementById('cr-theater-modal');
    if (modal) modal.classList.remove('open');
    if (activeTheaterId && players[activeTheaterId]) {
      const p = players[activeTheaterId];
      p.theaterCanvas = null;
      activeTheaterId = null;
      p.render();
    }
  };

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (activeTheaterId) window.closeCombatTheater();
      if (window.closeMapLightbox) window.closeMapLightbox();
    }
  });

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.combat-replay-card[data-player-id]').forEach(el => {
      getPlayer(el.getAttribute('data-player-id'));
    });
  });
})();
"""
