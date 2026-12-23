"""Pure-Python localhost web server for the 3D Animated ASCII Christmas Tree.

Serves a self-contained interactive 3D ASCII canvas + WebAudio ambient synth
at http://localhost:8863 using only Python's standard library.
"""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ASCII Christmas Tree</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: radial-gradient(circle at 50% 45%, #0b1021 0%, #05070f 65%, #020308 100%);
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      color: #f4f6ff;
      user-select: none;
    }
    canvas {
      display: block;
      width: 100%;
      height: 100%;
    }
    .gift-overlay {
      position: fixed;
      top: 26px;
      left: 50%;
      transform: translateX(-50%);
      text-align: center;
      pointer-events: none;
      z-index: 10;
      transition: opacity 0.4s ease;
      text-shadow: 0 0 18px rgba(255, 230, 180, 0.35);
    }
    .gift-overlay.hidden { opacity: 0; }
    .gift-line-1 {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: clamp(14px, 1.8vw, 20px);
      font-weight: 400;
      letter-spacing: 0.08em;
      color: rgba(255, 255, 255, 0.86);
    }
    .gift-line-2 {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: clamp(16px, 2.2vw, 25px);
      font-weight: 500;
      letter-spacing: 0.06em;
      color: #ffffff;
      margin-top: 2px;
    }
    .gift-line-2 em {
      font-family: Georgia, "Times New Roman", serif;
      font-style: italic;
      font-weight: 400;
      color: #ffe5a3;
    }
    .hud {
      position: fixed;
      bottom: 20px;
      left: 50%;
      transform: translateX(-50%);
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 8px;
      padding: 8px 14px;
      border-radius: 999px;
      background: rgba(12, 16, 32, 0.68);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.12);
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
      z-index: 20;
    }
    .hud button {
      background: rgba(255, 255, 255, 0.07);
      color: #dce4ff;
      border: 1px solid rgba(255, 255, 255, 0.14);
      border-radius: 999px;
      padding: 6px 12px;
      font-family: inherit;
      font-size: 12px;
      cursor: pointer;
      transition: all 0.2s ease;
    }
    .hud button:hover {
      background: rgba(255, 255, 255, 0.18);
      border-color: rgba(255, 255, 255, 0.35);
      transform: translateY(-1px);
    }
    .hud button.active {
      background: rgba(255, 222, 140, 0.22);
      border-color: rgba(255, 222, 140, 0.65);
      color: #ffe8a8;
    }
  </style>
</head>
<body>
  <div id="giftOverlay" class="gift-overlay">
    <div class="gift-line-1">i asked python to</div>
    <div class="gift-line-2">code me a <em>gift</em> &#10022;</div>
  </div>

  <canvas id="scene"></canvas>

  <div class="hud">
    <button data-theme="0" class="active">1 · Aurora Pastel</button>
    <button data-theme="1">2 · Classic Festive</button>
    <button data-theme="2">3 · Cyberpunk Neon</button>
    <button data-theme="3">4 · Golden Solstice</button>
    <button id="btnReindeer">R · Reindeer</button>
    <button id="btnMusic">M · Music: OFF</button>
    <button id="btnTitle" class="active">W · Title</button>
    <button id="btnPause">Space · Pause</button>
  </div>

  <script>
    const canvas = document.getElementById("scene");
    const ctx = canvas.getContext("2d");
    const giftOverlay = document.getElementById("giftOverlay");

    let W = 0, H = 0, DPR = 1;
    function resize() {
      DPR = Math.min(window.devicePixelRatio || 1, 2);
      W = window.innerWidth;
      H = window.innerHeight;
      canvas.width = Math.floor(W * DPR);
      canvas.height = Math.floor(H * DPR);
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    }
    window.addEventListener("resize", resize);
    resize();

    // -----------------------------------------------------------------------
    // Themes & Color Helpers
    // -----------------------------------------------------------------------
    const THEMES = [
      { name: "Aurora Pastel",    waveStrength: 0.80, baseHue: 0.38, hueSpan: 0.85, sat: 0.72 },
      { name: "Classic Festive",  waveStrength: 0.34, baseHue: 0.36, hueSpan: 0.16, sat: 0.86 },
      { name: "Cyberpunk Neon",   waveStrength: 0.92, baseHue: 0.80, hueSpan: 0.50, sat: 0.95 },
      { name: "Golden Solstice",  waveStrength: 0.72, baseHue: 0.10, hueSpan: 0.12, sat: 0.78 },
    ];
    let themeIdx = 0;
    let paused = false;
    let showTitle = true;

    function hsvToRgb(h, s, v) {
      h = ((h % 1) + 1) % 1;
      const i = Math.floor(h * 6);
      const f = h * 6 - i;
      const p = v * (1 - s);
      const q = v * (1 - f * s);
      const t = v * (1 - (1 - f) * s);
      let r, g, b;
      switch (i % 6) {
        case 0: r = v; g = t; b = p; break;
        case 1: r = q; g = v; b = p; break;
        case 2: r = p; g = v; b = t; break;
        case 3: r = p; g = q; b = v; break;
        case 4: r = t; g = p; b = v; break;
        case 5: r = v; g = p; b = q; break;
      }
      return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
    }

    function lerpRgb(a, b, t) {
      t = Math.max(0, Math.min(1, t));
      return [
        Math.round(a[0] + (b[0] - a[0]) * t),
        Math.round(a[1] + (b[1] - a[1]) * t),
        Math.round(a[2] + (b[2] - a[2]) * t),
      ];
    }

    // -----------------------------------------------------------------------
    // Deterministic RNG & 3D Tree Geometry
    // -----------------------------------------------------------------------
    function mulberry32(seed) {
      return function() {
        let t = (seed += 0x6d2b79f5);
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
      };
    }

    const rng = mulberry32(42);
    const points = [];
    const SHADE_CHARS = ".,:-=+*#%@";
    const RUNE_GLYPHS = "◈✦☉☽✧⊹❖✧";
    const ORNAMENT_COLORS = [
      [255, 68, 92],
      [255, 212, 82],
      [110, 235, 255],
      [255, 130, 225],
      [255, 248, 235],
    ];

    // 1. Layered pine boughs (6 tiers)
    const tiers = 6, yBottom = -0.88, yTop = 1.32, totalH = yTop - yBottom;
    for (let tier = 0; tier < tiers; tier++) {
      const t0 = tier / tiers;
      const t1 = (tier + 1) / tiers;
      const tierY0 = yBottom + t0 * totalH;
      const tierY1 = yBottom + Math.min(1.0, t1 + 0.05) * totalH;
      const baseR = (1.0 - t0 * 0.82) * 0.92;
      const topR = (1.0 - t1 * 0.88) * 0.62;
      const numRings = 10;

      for (let rIdx = 0; rIdx < numRings; rIdx++) {
        const frac = rIdx / (numRings - 1);
        const y = tierY0 + frac * (tierY1 - tierY0);
        const radius = baseR * (1 - frac) + topR * frac;
        const count = Math.max(12, Math.floor(radius * 54));

        for (let i = 0; i < count; i++) {
          const angle = (Math.PI * 2 * i) / count + (rng() - 0.5) * 0.14;
          const scallop = 1.0 + 0.13 * Math.cos(7.0 * angle + tier * 0.9);
          const r = radius * scallop * (0.88 + rng() * 0.15);
          const px = r * Math.cos(angle);
          const pz = r * Math.sin(angle);
          const py = y + (rng() - 0.5) * 0.05;

          if ((rIdx === 1 || rIdx === 3 || rIdx === 5) && rng() < 0.095) {
            points.push({
              x: px * 1.04, y: py, z: pz * 1.04,
              kind: "ornament",
              phase: rng() * Math.PI * 2,
              char: ["●", "◈", "o", "✦"][Math.floor(rng() * 4)],
              colorIdx: Math.floor(rng() * ORNAMENT_COLORS.length),
            });
          } else {
            points.push({
              x: px, y: py, z: pz,
              kind: "leaf",
              phase: py * 2.2 + angle,
            });
          }
        }
      }
    }

    // 2. Trunk
    for (let ys = 0; ys < 8; ys++) {
      const y = -1.22 + (ys / 7) * 0.36;
      for (let i = 0; i < 14; i++) {
        const ang = (Math.PI * 2 * i) / 14;
        points.push({
          x: 0.14 * Math.cos(ang), y, z: 0.14 * Math.sin(ang),
          kind: "trunk",
          char: ["|", "#", "‖"][Math.floor(rng() * 3)],
        });
      }
    }

    // 3. Golden Celestial Rune Dial Base
    const baseY = -1.25;
    for (let i = 0; i < 96; i++) {
      const ang = (Math.PI * 2 * i) / 96;
      const ch = i % 4 === 0 ? RUNE_GLYPHS[i % RUNE_GLYPHS.length] : (i % 2 === 0 ? "─" : "·");
      points.push({ x: 1.28 * Math.cos(ang), y: baseY, z: 1.28 * Math.sin(ang), kind: "rune_outer", phase: ang, char: ch });
    }
    for (let i = 0; i < 64; i++) {
      const ang = (Math.PI * 2 * i) / 64;
      const ch = i % 8 === 0 ? "✦" : (i % 2 === 0 ? "∘" : "·");
      points.push({ x: 0.88 * Math.cos(ang), y: baseY + 0.01, z: 0.88 * Math.sin(ang), kind: "rune_inner", phase: ang, char: ch });
    }
    for (let spoke = 0; spoke < 8; spoke++) {
      const ang = (Math.PI * 2 * spoke) / 8;
      for (let s = 0; s < 4; s++) {
        const r = 0.42 + s * 0.14;
        points.push({ x: r * Math.cos(ang), y: baseY, z: r * Math.sin(ang), kind: "rune_inner", phase: ang, char: "·" });
      }
    }

    // 4. Topper Star
    const starY = 1.44;
    points.push({ x: 0, y: starY, z: 0, kind: "star", char: "★", phase: 0 });
    for (let i = 0; i < 12; i++) {
      const ang = (Math.PI * 2 * i) / 12;
      const r = i % 2 === 0 ? 0.13 : 0.065;
      points.push({
        x: r * Math.cos(ang), y: starY + r * Math.sin(ang) * 0.78, z: 0,
        kind: "star", char: i % 2 === 0 ? "✦" : "·", phase: i * 0.5,
      });
    }

    // Backdrop stars & snow
    const stars = Array.from({ length: 130 }, () => ({
      x: rng(), y: rng(), speed: 0.6 + rng() * 2.2, phase: rng() * Math.PI * 2,
    }));
    const snow = Array.from({ length: 55 }, () => ({
      x: rng(), y: rng(), vy: 0.04 + rng() * 0.10, vx: (rng() - 0.5) * 0.03, big: rng() > 0.65,
    }));

    // Reindeer sprite & stardust
    const REINDEER_SPRITE = [
      "          _,,_          ",
      "         /o  o\\   *     ",
      "    ____/ \\__/ \\        ",
      "   /  __        \\___    ",
      "  /__/  \\  ____   _ \\   ",
      "        / /    \\ \\ \\_\\  ",
      "       /_/      \\_\\     ",
    ];
    let reindeerActive = false;
    let reindeerT = 0;
    let nextReindeerAt = 4.5;
    let stardust = [];

    function triggerReindeer() {
      reindeerActive = true;
      reindeerT = 0;
    }

    // -----------------------------------------------------------------------
    // Procedural WebAudio Ambient Celesta Synth (Zero external audio files)
    // -----------------------------------------------------------------------
    let audioCtx = null;
    let musicOn = false;
    let musicTimer = null;
    const CHORDS = [
      [220.00, 261.63, 329.63, 392.00, 493.88],
      [174.61, 220.00, 261.63, 329.63, 392.00],
      [196.00, 246.94, 293.66, 349.23, 440.00],
      [164.81, 196.00, 246.94, 293.66, 392.00],
    ];
    let chordStep = 0;

    function playNote(freq, startTime, duration, gainPeak, type = "sine") {
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, startTime);
      gain.gain.setValueAtTime(0.0001, startTime);
      gain.gain.exponentialRampToValueAtTime(gainPeak, startTime + 0.04);
      gain.gain.exponentialRampToValueAtTime(0.0001, startTime + duration);
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start(startTime);
      osc.stop(startTime + duration + 0.05);
    }

    function scheduleChord() {
      if (!musicOn || !audioCtx) return;
      const now = audioCtx.currentTime;
      const chord = CHORDS[chordStep % CHORDS.length];
      chordStep++;
      playNote(chord[0] * 0.5, now, 2.3, 0.08, "triangle");
      chord.slice(0, 3).forEach((f) => playNote(f, now, 2.2, 0.035, "sine"));
      for (let i = 0; i < 6; i++) {
        const nf = chord[i % chord.length] * (i >= 4 ? 2 : 1);
        playNote(nf, now + i * 0.38, 1.3, 0.045, "sine");
      }
    }

    function toggleMusic() {
      if (!audioCtx) {
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      }
      if (audioCtx.state === "suspended") audioCtx.resume();
      musicOn = !musicOn;
      const btn = document.getElementById("btnMusic");
      btn.textContent = `M · Music: ${musicOn ? "ON" : "OFF"}`;
      btn.classList.toggle("active", musicOn);
      if (musicOn) {
        scheduleChord();
        musicTimer = setInterval(scheduleChord, 2350);
      } else if (musicTimer) {
        clearInterval(musicTimer);
        musicTimer = null;
      }
    }

    // -----------------------------------------------------------------------
    // UI & Keyboard Controls
    // -----------------------------------------------------------------------
    const themeBtns = document.querySelectorAll("button[data-theme]");
    function setTheme(idx) {
      themeIdx = idx;
      themeBtns.forEach((b, i) => b.classList.toggle("active", i === idx));
    }
    themeBtns.forEach((btn) => btn.addEventListener("click", () => setTheme(Number(btn.dataset.theme))));
    document.getElementById("btnReindeer").addEventListener("click", triggerReindeer);
    document.getElementById("btnMusic").addEventListener("click", toggleMusic);
    document.getElementById("btnTitle").addEventListener("click", () => {
      showTitle = !showTitle;
      giftOverlay.classList.toggle("hidden", !showTitle);
      document.getElementById("btnTitle").classList.toggle("active", showTitle);
    });
    document.getElementById("btnPause").addEventListener("click", () => {
      paused = !paused;
      document.getElementById("btnPause").classList.toggle("active", paused);
    });

    window.addEventListener("keydown", (e) => {
      const k = e.key.toLowerCase();
      if (k === "1" || k === "2" || k === "3" || k === "4") setTheme(Number(k) - 1);
      else if (k === "r") triggerReindeer();
      else if (k === "m") toggleMusic();
      else if (k === "w") document.getElementById("btnTitle").click();
      else if (k === " ") { e.preventDefault(); document.getElementById("btnPause").click(); }
    });

    // -----------------------------------------------------------------------
    // Animation Loop
    // -----------------------------------------------------------------------
    let lastTime = performance.now();
    let elapsed = 0;
    let angle = 0;

    function frame(now) {
      const dt = Math.min(0.1, (now - lastTime) / 1000);
      lastTime = now;

      if (!paused) {
        elapsed += dt;
        angle += dt * 0.68;
        if (reindeerActive) {
          reindeerT += dt;
          if (reindeerT >= 3.6) reindeerActive = false;
        } else if (elapsed >= nextReindeerAt) {
          triggerReindeer();
          nextReindeerAt = elapsed + 11.5;
        }
      }

      ctx.clearRect(0, 0, W, H);
      const theme = THEMES[themeIdx];
      const baseFont = Math.max(12, Math.min(18, Math.floor(Math.min(W, H) * 0.021)));
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      // 1. Twinkling stars
      ctx.font = `${baseFont - 2}px monospace`;
      for (const s of stars) {
        const tw = 0.5 + 0.5 * Math.sin(elapsed * s.speed + s.phase);
        if (tw > 0.25) {
          const ch = tw > 0.9 ? "✦" : (tw < 0.6 ? "·" : "*");
          ctx.fillStyle = `rgba(210, 225, 255, ${(0.25 + 0.75 * tw).toFixed(2)})`;
          ctx.fillText(ch, s.x * W, s.y * H);
        }
      }

      // 2. Drifting snow
      for (const f of snow) {
        if (!paused) {
          f.y = (f.y + f.vy * dt) % 1;
          f.x = (f.x + (f.vx + 0.008 * Math.sin(elapsed + f.y * 6)) * dt + 1) % 1;
        }
        ctx.fillStyle = "rgba(185, 215, 245, 0.58)";
        ctx.fillText(f.big ? "❄" : ".", f.x * W, f.y * H);
      }

      // 3. Project 3D scene & depth-sort back-to-front
      const cosA = Math.cos(angle), sinA = Math.sin(angle);
      const cosOut = Math.cos(angle * 0.65), sinOut = Math.sin(angle * 0.65);
      const cosIn = Math.cos(-angle * 1.15), sinIn = Math.sin(-angle * 1.15);
      const pitch = 0.22, cosP = Math.cos(pitch), sinP = Math.sin(pitch);
      const camDist = 4.2;
      const scale = Math.min(W, H) * 0.30;
      const cx = W * 0.5;
      const cy = H * 0.54;

      const drawList = [];

      function push3D(wx, wy, wz, ch, rgb, sizeBoost = 0, glow = false) {
        const ry = wy * cosP - wz * sinP;
        const rz = wy * sinP + wz * cosP;
        const depth = camDist + rz;
        if (depth <= 0.4) return;
        const inv = camDist / depth;
        const sx = cx + wx * scale * inv * 0.85;
        const sy = cy - ry * scale * inv * 0.85;
        drawList.push({ depth, sx, sy, ch, rgb, inv, sizeBoost, glow });
      }

      for (const pt of points) {
        if (pt.kind === "rune_outer") {
          const rx = pt.x * cosOut - pt.z * sinOut;
          const rz = pt.x * sinOut + pt.z * cosOut;
          const g = 0.65 + 0.35 * Math.sin(elapsed * 2.4 + pt.phase * 3.0);
          push3D(rx, pt.y, rz, pt.char, [255 * g, 198 * g, 78 * g], 0, true);
        } else if (pt.kind === "rune_inner") {
          const rx = pt.x * cosIn - pt.z * sinIn;
          const rz = pt.x * sinIn + pt.z * cosIn;
          const g = 0.55 + 0.45 * Math.cos(elapsed * 3.0 - pt.phase * 2.0);
          push3D(rx, pt.y, rz, pt.char, [240 * g, 175 * g, 65 * g], -1, false);
        } else if (pt.kind === "star") {
          const rx = pt.x * cosA - pt.z * sinA;
          const rz = pt.x * sinA + pt.z * cosA;
          const pulse = 0.78 + 0.22 * Math.sin(elapsed * 4.5 + pt.phase);
          push3D(rx, pt.y, rz, pt.char, [255, 235 * pulse, 125 * pulse], 5, true);
        } else {
          const rx = pt.x * cosA - pt.z * sinA;
          const rz = pt.x * sinA + pt.z * cosA;
          if (pt.kind === "trunk") {
            push3D(rx, pt.y, rz, pt.char, [130, 82, 52], 0, false);
          } else if (pt.kind === "ornament") {
            const tw = 0.58 + 0.42 * Math.sin(elapsed * 4.0 + pt.phase);
            const bc = ORNAMENT_COLORS[pt.colorIdx];
            push3D(rx, pt.y, rz, pt.char, [bc[0] * tw, bc[1] * tw, bc[2] * tw], 2, true);
          } else {
            const nlen = Math.hypot(rx, rz) + 1e-6;
            const light = Math.max(0.20, Math.min(1.0, 0.48 + 0.52 * Math.max(-0.4, (rx / nlen) * -0.45 + (-rz / nlen) * 0.85)));
            const pine = [28 * light, 178 * light, 90 * light];
            const wavePos = (pt.y * 0.42 - elapsed * 0.35 + Math.atan2(rz, rx) * 0.12);
            const waveRgb = hsvToRgb(theme.baseHue + wavePos * theme.hueSpan, theme.sat, 0.96 * light);
            const blend = theme.waveStrength * (0.5 + 0.5 * Math.sin(pt.y * 3.8 - elapsed * 2.6 + pt.phase * 0.3));
            const finalRgb = lerpRgb(pine, waveRgb, blend);
            const ch = SHADE_CHARS[Math.min(SHADE_CHARS.length - 1, Math.floor(light * (SHADE_CHARS.length - 1)))];
            push3D(rx, pt.y, rz, ch, finalRgb, 0, false);
          }
        }
      }

      // 4. Orbiting Upper Halo Ring
      const haloY = 0.52 + 0.12 * Math.sin(elapsed * 1.4);
      const haloR = 0.72;
      for (let i = 0; i < 44; i++) {
        const ang = (Math.PI * 2 * i) / 44 + elapsed * 1.8;
        const hx = haloR * Math.cos(ang);
        const hz = haloR * Math.sin(ang);
        const hy = haloY + 0.08 * Math.sin(ang * 2.0 + elapsed * 2.0);
        const shimmer = 0.5 + 0.5 * Math.sin(ang * 3.0 - elapsed * 4.0);
        const rgb = lerpRgb([150, 220, 255], [255, 190, 245], shimmer);
        push3D(hx, hy, hz, i % 4 === 0 ? "✧" : "·", rgb, 1, true);
      }

      // Painter's algorithm sort (farthest first)
      drawList.sort((a, b) => b.depth - a.depth);

      for (const item of drawList) {
        const sz = Math.max(9, Math.round((baseFont + item.sizeBoost) * item.inv));
        ctx.font = `${sz}px monospace`;
        const cStr = `rgb(${Math.round(item.rgb[0])}, ${Math.round(item.rgb[1])}, ${Math.round(item.rgb[2])})`;
        ctx.fillStyle = cStr;
        if (item.glow) {
          ctx.shadowColor = cStr;
          ctx.shadowBlur = 10;
        } else {
          ctx.shadowBlur = 0;
        }
        ctx.fillText(item.ch, item.sx, item.sy);
      }
      ctx.shadowBlur = 0;

      // 5. Leaping Starlight Reindeer & Stardust Trail
      if (reindeerActive) {
        const prog = reindeerT / 3.6;
        const rxC = (0.14 + 0.72 * prog) * W;
        const arc = Math.sin(Math.PI * prog);
        const ryC = (0.60 - 0.34 * arc) * H;
        const lineH = baseFont * 1.05;
        const charW = baseFont * 0.62;

        if (!paused && Math.random() < 0.8) {
          stardust.push({ x: rxC - 40, y: ryC + 10, age: 0, maxAge: 0.7 + Math.random() * 0.6 });
        }

        ctx.font = `bold ${baseFont}px monospace`;
        ctx.shadowColor = "rgba(180, 235, 255, 0.9)";
        ctx.shadowBlur = 12;
        REINDEER_SPRITE.forEach((line, rIdx) => {
          for (let cIdx = 0; cIdx < line.length; cIdx++) {
            const ch = line[cIdx];
            if (ch === " ") continue;
            const glow = 0.78 + 0.22 * Math.sin(elapsed * 8 + cIdx * 0.4);
            ctx.fillStyle = `rgb(${Math.round(240 * glow)}, ${Math.round(248 * glow)}, 255)`;
            ctx.fillText(ch, rxC + (cIdx - line.length / 2) * charW, ryC + (rIdx - 3) * lineH);
          }
        });
        ctx.shadowBlur = 0;
      }

      stardust = stardust.filter((d) => {
        if (!paused) d.age += dt;
        if (d.age >= d.maxAge) return false;
        const fade = 1 - d.age / d.maxAge;
        ctx.fillStyle = `rgba(255, 225, 150, ${fade.toFixed(2)})`;
        ctx.fillText(fade > 0.5 ? "✦" : "·", d.x, d.y + d.age * 24);
        return true;
      });

      requestAnimationFrame(frame);
    }

    requestAnimationFrame(frame);
  </script>
</body>
</html>
"""


class TreeHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 3D ASCII Christmas Tree on localhost")
    parser.add_argument("--port", type=int, default=8863, help="Port to listen on (default: 8863)")
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), TreeHandler)
    print(f"ASCII Christmas Tree running at http://localhost:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
