/* JARVIS AI — animasi orb reaktor HUD di canvas (tanpa dependensi). */
(function () {
  "use strict";

  const COLORS = {
    idle: [63, 231, 255],
    listening: [95, 242, 182],
    thinking: [255, 200, 87],
    speaking: [150, 240, 255],
  };
  const ENERGY = { idle: 0.18, listening: 0.85, thinking: 0.92, speaking: 1.0 };

  const Hud = {
    canvas: null,
    ctx: null,
    wrap: null,
    dpr: 1,
    w: 0,
    h: 0,
    rafId: 0,
    lastTs: 0,
    time: 0,
    state: "idle",
    color: COLORS.idle.slice(),
    energy: 0.18,
    targetEnergy: 0.18,
    reducedMotion: false,
    particles: [],
    started: false,
    ro: null,

    init(options) {
      const opts = options || {};
      this.canvas = document.getElementById("orb");
      this.wrap = document.getElementById("orbStage");
      if (!this.canvas || !this.wrap) return;
      this.ctx = this.canvas.getContext("2d");
      this.reducedMotion = !!opts.reducedMotion || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      this._seedParticles();
      this._resize();
      if (window.ResizeObserver) {
        this.ro = new ResizeObserver(() => this._resize());
        this.ro.observe(this.wrap);
      } else {
        window.addEventListener("resize", () => this._resize());
      }
      this._buildWavebars();
      if (window.matchMedia) {
        try {
          const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
          if (typeof mq.addEventListener === "function") {
            mq.addEventListener("change", (ev) => this.setReducedMotion(!!ev.matches));
          }
        } catch (_) {}
      }
      this.start();
    },

    _buildWavebars() {
      const box = document.getElementById("wavebars");
      if (!box) return;
      if (box.children.length) return;
      const count = 11;
      for (let i = 0; i < count; i++) {
        const bar = document.createElement("span");
        bar.style.setProperty("--d", (i * 0.07).toFixed(2) + "s");
        // Tinggi dasar bervariasi agar terlihat seperti bentuk gelombang.
        const base = 5 + Math.round(Math.abs(Math.sin(i * 0.9)) * 9);
        bar.style.height = base + "px";
        box.appendChild(bar);
      }
      // Saat tidak aktif, bar tetap tampak sebagai equalizer rendah.
      box.style.alignItems = "center";
    },

    _seedParticles() {
      const parts = [];
      const count = 96;
      for (let i = 0; i < count; i++) {
        const layer = i % 3;
        parts.push({
          angle: Math.random() * Math.PI * 2,
          radius: layer === 0 ? 0.5 + Math.random() * 0.12 : layer === 1 ? 0.68 + Math.random() * 0.1 : 0.84 + Math.random() * 0.1,
          speed: (layer === 0 ? 0.24 : layer === 1 ? -0.16 : 0.1) * (0.6 + Math.random() * 0.8),
          size: layer === 0 ? 0.9 + Math.random() * 1.1 : 1 + Math.random() * 1.5,
          wobble: Math.random() * Math.PI * 2,
          wobbleSpeed: 0.6 + Math.random() * 1.6,
          alpha: 0.35 + Math.random() * 0.55,
          layer,
        });
      }
      this.particles = parts;
    },

    _resize() {
      if (!this.canvas || !this.wrap) return;
      const rect = this.wrap.getBoundingClientRect();
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.max(1, Math.round(rect.width * dpr));
      const h = Math.max(1, Math.round(rect.height * dpr));
      this.dpr = dpr;
      this.w = rect.width;
      this.h = rect.height;
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
      if (this.ctx) this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (this.reducedMotion) this._draw();
    },

    setState(state) {
      const next = COLORS[state] ? state : "idle";
      this.state = next;
      this.targetEnergy = ENERGY[next];
      this.targetColor = COLORS[next];
      if (this.reducedMotion) {
        this.color = this.targetColor.slice();
        this.energy = this.targetEnergy;
        this._draw();
      }
    },

    setReducedMotion(enabled) {
      this.reducedMotion = !!enabled;
      document.body.classList.toggle("reduced-motion", this.reducedMotion);
      if (this.reducedMotion) {
        if (this.rafId) {
          (window.cancelAnimationFrame || clearTimeout)(this.rafId);
          this.rafId = 0;
        }
        this.energy = this.targetEnergy;
        this.color = this.targetColor.slice();
        this._draw();
      } else {
        this.lastTs = 0;
        this.start();
      }
    },

    start() {
      if (!this.ctx) return;
      if (this.reducedMotion) {
        this._draw();
        return;
      }
      if (this.started && this.rafId) return;
      this.started = true;
      const raf = window.requestAnimationFrame || ((cb) => setTimeout(() => cb(performance.now()), 33));
      const loop = (ts) => {
        if (!this.started) return;
        this._tick(ts);
        this.rafId = raf(loop);
      };
      this.rafId = raf(loop);
    },

    _tick(ts) {
      if (!this.ctx) return;
      const dt = this.lastTs ? Math.min(0.06, (ts - this.lastTs) / 1000) : 0.016;
      this.lastTs = ts;
      this.time += dt;
      // Transisi warna dan energi halus.
      const lerp = Math.min(1, dt * 4.5);
      for (let i = 0; i < 3; i++) {
        this.color[i] += (this.targetColor[i] - this.color[i]) * lerp;
      }
      this.energy += (this.targetEnergy - this.energy) * Math.min(1, dt * 5);
      this._draw();
    },

    _rgba(alpha) {
      const c = this.color;
      return `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${alpha})`;
    },

    _draw() {
      const ctx = this.ctx;
      if (!ctx) return;
      const W = this.w;
      const H = this.h;
      if (W < 2 || H < 2) return;
      ctx.clearRect(0, 0, W, H);

      const cx = W / 2;
      const cy = H / 2;
      const R = Math.max(60, Math.min(W * 0.3, H * 0.44));
      const t = this.time;
      const energy = this.energy;
      const live = this.state !== "idle";

      // Aura pusat.
      const aura = ctx.createRadialGradient(cx, cy, R * 0.12, cx, cy, R * 1.18);
      aura.addColorStop(0, this._rgba(0.2 + energy * 0.14));
      aura.addColorStop(0.45, this._rgba(0.07 + energy * 0.06));
      aura.addColorStop(1, this._rgba(0));
      ctx.fillStyle = aura;
      ctx.beginPath();
      ctx.arc(cx, cy, R * 1.18, 0, Math.PI * 2);
      ctx.fill();

      // Cincin luar putus-putus & busur berputar.
      ctx.save();
      ctx.translate(cx, cy);
      ctx.lineCap = "round";

      for (let ring = 0; ring < 3; ring++) {
        const radius = R * (1.03 - ring * 0.055);
        const speed = (ring % 2 === 0 ? 1 : -1) * (0.18 + ring * 0.08) * (1 + energy * 1.4);
        const dir = t * speed + ring * 1.7;
        for (let seg = 0; seg < 3; seg++) {
          const start = dir + (seg * Math.PI * 2) / 3;
          const span = 0.55 + ring * 0.22 + energy * 0.28;
          ctx.beginPath();
          ctx.arc(0, 0, radius, start, start + span);
          ctx.strokeStyle = this._rgba(ring === 0 ? 0.55 : ring === 1 ? 0.34 : 0.24);
          ctx.lineWidth = ring === 0 ? 1.7 : 1.1;
          ctx.stroke();
        }
      }

      // Ticks derajat.
      const ticks = 72;
      for (let i = 0; i < ticks; i++) {
        const a = (i / ticks) * Math.PI * 2 - t * 0.06;
        const major = i % 6 === 0;
        const r1 = R * 0.9;
        const r2 = R * (major ? 0.86 : 0.882);
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
        ctx.lineTo(Math.cos(a) * r2, Math.sin(a) * r2);
        ctx.strokeStyle = this._rgba(major ? 0.5 : 0.22);
        ctx.lineWidth = major ? 1.25 : 0.8;
        ctx.stroke();
      }

      // Cincin dalam berputar balik.
      ctx.save();
      ctx.rotate(-t * (0.3 + energy * 0.9));
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.44, 0, Math.PI * 2);
      ctx.setLineDash([4, 9]);
      ctx.strokeStyle = this._rgba(0.3);
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();

      // Gelombang radial (aktif saat mendengar/berpikir/berbicara).
      const bars = 84;
      for (let i = 0; i < bars; i++) {
        const a = (i / bars) * Math.PI * 2 + t * 0.15;
        const wave = Math.sin(i * 0.55 + t * 5.1) * 0.5 + 0.5;
        const wave2 = Math.sin(i * 0.21 - t * 3.3) * 0.5 + 0.5;
        const wobble = Math.sin(i * 1.7 + t * 2.2);
        const amp = energy * (2 + wave * wave2 * 17 + wobble * 2.5) + (live ? 0 : 1.2 + wave * 1.5);
        const baseR = R * 0.56;
        const x1 = Math.cos(a) * baseR;
        const y1 = Math.sin(a) * baseR;
        const x2 = Math.cos(a) * (baseR + amp);
        const y2 = Math.sin(a) * (baseR + amp);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.strokeStyle = this._rgba(0.16 + energy * 0.5 * (0.4 + wave * 0.6));
        ctx.lineWidth = 1.35;
        ctx.stroke();
      }

      ctx.restore();

      // Partikel orbit.
      for (let i = 0; i < this.particles.length; i++) {
        const p = this.particles[i];
        const spinBoost = 1 + energy * (p.layer === 0 ? 2.6 : 1.2);
        const angle = p.angle + t * p.speed * spinBoost;
        const wob = Math.sin(t * p.wobbleSpeed + p.wobble) * (2 + energy * 5);
        const radius = R * p.radius + wob;
        const x = cx + Math.cos(angle) * radius;
        const y = cy + Math.sin(angle) * radius * 0.96;
        const flicker = 0.55 + 0.45 * Math.sin(t * (1.4 + p.wobbleSpeed) + p.wobble * 3);
        const alpha = Math.min(0.95, p.alpha * (0.45 + energy * 0.65) * flicker);
        ctx.beginPath();
        ctx.arc(x, y, p.size, 0, Math.PI * 2);
        ctx.fillStyle = p.layer === 0 ? this._rgba(alpha) : p.layer === 1 ? `rgba(214,247,255,${(alpha * 0.8).toFixed(3)})` : this._rgba(alpha * 0.75);
        ctx.fill();
        if (p.layer === 0 && p.size > 1.5) {
          ctx.beginPath();
          ctx.arc(x, y, p.size * 2.6, 0, Math.PI * 2);
          ctx.fillStyle = this._rgba(alpha * 0.12);
          ctx.fill();
        }
      }

      // Kilatan inti saat aktif.
      if (live) {
        const pulse = 0.5 + 0.5 * Math.sin(t * (this.state === "listening" ? 5.2 : 3.4));
        const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 0.48);
        glow.addColorStop(0, this._rgba(0.1 + 0.16 * pulse * energy));
        glow.addColorStop(1, this._rgba(0));
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(cx, cy, R * 0.48, 0, Math.PI * 2);
        ctx.fill();
      }

      // Debu data melayang diagonal.
      ctx.save();
      for (let i = 0; i < 14; i++) {
        const seed = i * 12.9898;
        const px = ((Math.sin(seed) * 43758.5453) % 1 + 1) % 1;
        const phase = ((t * (0.012 + (i % 4) * 0.004) + px) % 1 + 1) % 1;
        const x = W * px + Math.sin(t * 0.4 + i) * 14;
        const y = H * (1 - phase);
        const a = Math.sin(phase * Math.PI) * 0.32;
        ctx.fillStyle = this._rgba(a);
        ctx.fillRect(x, y, 1.4, 4 + (i % 3) * 3);
      }
      ctx.restore();
    },

    stop() {
      this.started = false;
      if (this.rafId) {
        (window.cancelAnimationFrame || clearTimeout)(this.rafId);
        this.rafId = 0;
      }
      if (this.ro) {
        try { this.ro.disconnect(); } catch (_) {}
        this.ro = null;
      }
    },
  };

  window.JarvisHUD = Hud;
})();
