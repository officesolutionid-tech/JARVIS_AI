/* JARVIS AI — computer vision di browser:
 * kamera (getUserMedia), HUD overlay, deteksi gerakan lokal (canvas), dan
 * analisis bingkai (server /api/vision/analyze atau mode mandiri).
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const SCENE_WORDS = (brightness, contrast, warmth) => {
    const words = [];
    if (brightness < 35) words.push("gelap");
    else if (brightness < 80) words.push("remang-remang");
    else if (brightness > 210) words.push("sangat terang");
    else words.push("cukup terang");
    if (contrast < 18) words.push("kontras rendah");
    else if (contrast > 70) words.push("kontras tinggi");
    if (warmth > 18) words.push("warna hangat");
    else if (warmth < -18) words.push("warna dingin");
    return words;
  };

  const Vision = {
    handlers: {},
    cfg: { enabled: true, ai_describe: false, analyze_interval_ms: 1500, motion_sensitivity: 28 },
    running: false,
    stream: null,
    sessionId: "",
    sensitivity: 28,
    intervalMs: 1500,
    analyzing: false,
    pendingSnapshot: null,
    motion: { score: 0, box: null, available: false },
    brightness: 0,
    fps: 0,
    lastLoopAt: 0,
    lastMotionAt: 0,
    lastTelemetryAt: 0,
    frames: 0,
    fpsWindowAt: 0,
    rafId: 0,
    workCanvas: null,
    workCtx: null,
    prevGray: null,
    raf: null,
    els: {},

    init(handlers) {
      this.handlers = handlers || {};
      this.els = {
        video: $("camera"),
        overlay: $("overlay"),
        wrap: $("cameraWrap"),
        empty: $("cameraEmpty"),
        res: $("camRes"),
        fps: $("camFps"),
        motion: $("camMotion"),
        bright: $("camBright"),
        status: $("camStatus"),
        result: $("visionResult"),
        btnStart: $("btnCamStart"),
        btnStop: $("btnCamStop"),
        btnSnapshot: $("btnCamSnapshot"),
        btnAnalyze: $("btnCamAnalyze"),
      };
      this.raf = window.requestAnimationFrame || ((cb) => setTimeout(() => cb(Date.now()), 33));
      this.workCanvas = document.createElement("canvas");
      this.workCanvas.width = 160;
      this.workCanvas.height = 120;
      this.workCtx = this.workCanvas.getContext("2d", { willReadFrequently: true });
      const b = this.els;
      if (b.btnStart) b.btnStart.addEventListener("click", () => this.start());
      if (b.btnStop) b.btnStop.addEventListener("click", () => this.stop());
      if (b.btnSnapshot) b.btnSnapshot.addEventListener("click", () => this.snapshot());
      if (b.btnAnalyze) b.btnAnalyze.addEventListener("click", () => this.analyze());
      window.addEventListener("resize", () => this._resizeOverlay());
      document.addEventListener("visibilitychange", () => {
        if (document.hidden && this.running) {
          // Tetap jalan; loop akan throttle sendiri oleh requestAnimationFrame.
          this.lastLoopAt = 0;
        }
      });
    },

    updateConfig(cfg) {
      const v = (cfg && cfg.vision) || {};
      this.cfg = Object.assign({}, this.cfg, v);
      this.sensitivity = Math.max(5, Math.min(80, Number(v.motion_sensitivity) || 28));
      this.intervalMs = Math.max(500, Math.min(15000, Number(v.analyze_interval_ms) || 1500));
    },

    isRunning() {
      return this.running;
    },

    _resizeOverlay() {
      const canvas = this.els.overlay;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.max(1, Math.round(rect.width * dpr));
      const h = Math.max(1, Math.round(rect.height * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
    },

    _setStatus(text) {
      if (this.els.status) this.els.status.textContent = text;
    },

    _showCameraError(message) {
      const empty = this.els.empty;
      if (!empty) return;
      empty.classList.remove("is-hidden");
      const small = empty.querySelector("small");
      if (small) small.textContent = message;
    },

    /* -------------------------------------------------------------- start */
    async start() {
      if (this.running) return true;
      if (this.cfg.enabled === false) {
        this._showCameraError("Modul kamera dinonaktifkan di Pengaturan → Kamera.");
        if (this.handlers.onError) this.handlers.onError("Modul kamera dinonaktifkan di Pengaturan.");
        return false;
      }
      const video = this.els.video;
      if (!video || !navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
        this._showCameraError("Kamera tidak didukung di lingkungan ini. Gunakan browser modern atau APK JARVIS.");
        if (this.handlers.onError) this.handlers.onError("Kamera tidak didukung di perangkat/browser ini.");
        return false;
      }
      const constraints = {
        audio: false,
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
      };
      if (this.els.btnStart) this.els.btnStart.disabled = true;
      this._showCameraError("Meminta izin kamera…");
      try {
        let stream;
        try {
          stream = await navigator.mediaDevices.getUserMedia(constraints);
        } catch (firstErr) {
          // Beberapa perangkat menolak facingMode ideal / resolusi; coba paling longgar.
          if (firstErr && (firstErr.name === "OverconstrainedError" || firstErr.name === "NotFoundError")) {
            stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
          } else {
            throw firstErr;
          }
        }
        this.stream = stream;
        video.srcObject = stream;
        video.muted = true;
        video.setAttribute("playsinline", "");
        try {
          await video.play();
        } catch (_) {
          /* autoplay mungkin butuh satu interaksi; pengguna sudah menekan tombol */
        }
        this.running = true;
        this.sessionId = "cam-" + Math.random().toString(36).slice(2, 10);
        this.prevGray = null;
        this.motion = { score: 0, box: null, available: false };
        this.lastMotionAt = 0;
        this.lastLoopAt = 0;
        this.frames = 0;
        this.fpsWindowAt = performance.now();
        this.pendingSnapshot = null;
        if (this.els.wrap) this.els.wrap.classList.add("is-active");
        if (this.els.btnStart) this.els.btnStart.disabled = false;
        this._setStatus("LIVE");
        const small = this.els.empty && this.els.empty.querySelector("small");
        if (small) small.textContent = "Klik AKTIFKAN untuk memberi izin kamera";
        this._resizeOverlay();
        this._loop(performance.now());
        if (this.handlers.onState) this.handlers.onState(this._stateInfo());
        return true;
      } catch (err) {
        if (this.els.btnStart) this.els.btnStart.disabled = false;
        const name = (err && err.name) || "";
        let message = "Kamera gagal diaktifkan.";
        if (name === "NotAllowedError" || name === "SecurityError") message = "Izin kamera ditolak. Izinkan kamera lalu coba lagi.";
        else if (name === "NotFoundError" || name === "DevicesNotFoundError") message = "Tidak ada kamera yang terdeteksi.";
        else if (name === "NotReadableError") message = "Kamera sedang dipakai aplikasi lain.";
        else if (name === "OverconstrainedError") message = "Kamera tidak mendukung mode yang diminta.";
        else if (err && err.message) message = "Kamera gagal: " + err.message;
        this._showCameraError(message);
        if (this.handlers.onError) this.handlers.onError(message);
        return false;
      }
    },

    stop() {
      this.running = false;
      if (this.rafId) {
        try { (window.cancelAnimationFrame || clearTimeout)(this.rafId); } catch (_) {}
        this.rafId = 0;
      }
      if (this.stream) {
        try { this.stream.getTracks().forEach((t) => t.stop()); } catch (_) {}
        this.stream = null;
      }
      const video = this.els.video;
      if (video) {
        try { video.pause(); } catch (_) {}
        try { video.srcObject = null; } catch (_) {}
      }
      this.prevGray = null;
      this.pendingSnapshot = null;
      if (this.els.wrap) this.els.wrap.classList.remove("is-active");
      this._setStatus("STANDBY");
      if (this.els.motion) this.els.motion.textContent = "GERAK 0%";
      this._clearOverlay();
      if (this.handlers.onState) this.handlers.onState(this._stateInfo());
    },

    _stateInfo() {
      return { running: this.running, motion: this.motion.score, session: this.sessionId };
    },

    _clearOverlay() {
      const canvas = this.els.overlay;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (ctx) ctx.clearRect(0, 0, canvas.width, canvas.height);
    },

    /* --------------------------------------------------------------- loop */
    _loop(now) {
      if (!this.running) return;
      const video = this.els.video;
      const dt = now - (this.lastLoopAt || now);
      this.lastLoopAt = now;
      if (video && video.readyState >= 2 && video.videoWidth > 0) {
        this.frames++;
        if (now - this.fpsWindowAt >= 1000) {
          this.fps = Math.round((this.frames * 1000) / Math.max(1, now - this.fpsWindowAt));
          this.frames = 0;
          this.fpsWindowAt = now;
        }
        if (now - this.lastMotionAt >= this.intervalMs) {
          this.lastMotionAt = now;
          this._sampleFrame(video);
        }
        this._drawOverlay(now, dt);
        if (now - this.lastTelemetryAt >= 200) {
          this.lastTelemetryAt = now;
          this._updateTelemetry(video);
        }
      }
      this.rafId = this.raf.call(window, (t) => this._loop(t));
    },

    _sampleFrame(video) {
      const ctx = this.workCtx;
      const w = this.workCanvas.width;
      const h = this.workCanvas.height;
      if (!ctx) return;
      try {
        ctx.drawImage(video, 0, 0, w, h);
        const pixels = ctx.getImageData(0, 0, w, h).data;
        const gray = new Uint8Array(w * h);
        let sum = 0;
        for (let i = 0, p = 0; i < pixels.length; i += 4, p++) {
          const luma = (pixels[i] * 0.299 + pixels[i + 1] * 0.587 + pixels[i + 2] * 0.114) | 0;
          gray[p] = luma;
          sum += luma;
        }
        this.brightness = Math.round((sum / (w * h) / 255) * 100);
        const prev = this.prevGray;
        this.prevGray = gray;
        if (!prev) {
          this.motion = { score: 0, box: null, available: false };
          return;
        }
        const threshold = this.sensitivity;
        let changed = 0;
        let minX = w, minY = h, maxX = -1, maxY = -1;
        for (let p = 0, y = 0, x = 0; p < gray.length; p++) {
          const diff = Math.abs(gray[p] - prev[p]);
          if (diff >= threshold) {
            changed++;
            if (x < minX) minX = x;
            if (x > maxX) maxX = x;
            if (y < minY) minY = y;
            if (y > maxY) maxY = y;
          }
          x++;
          if (x >= w) { x = 0; y++; }
        }
        const score = Math.round((changed / (w * h)) * 100 * 100) / 100;
        let box = null;
        if (changed > 0 && maxX >= minX) {
          box = {
            x: Math.round((minX / w) * 1000) / 1000,
            y: Math.round((minY / h) * 1000) / 1000,
            w: Math.round(((maxX - minX + 1) / w) * 1000) / 1000,
            h: Math.round(((maxY - minY + 1) / h) * 1000) / 1000,
          };
        }
        this.motion = { score, box, available: true };
        if (this.handlers.onMotion) this.handlers.onMotion(this.motion);
      } catch (_) {
        /* abaikan frame yang belum siap */
      }
    },

    _updateTelemetry(video) {
      const e = this.els;
      if (e.res) e.res.textContent = `${video.videoWidth}×${video.videoHeight}`;
      if (e.fps) e.fps.textContent = `${this.fps} FPS`;
      if (e.motion) e.motion.textContent = `GERAK ${this.motion.score.toFixed(1)}%`;
      if (e.bright) e.bright.textContent = `TERANG ${this.brightness}%`;
    },

    _drawOverlay(now, dt) {
      const canvas = this.els.overlay;
      const wrap = this.els.wrap;
      if (!canvas || !wrap) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) return;
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const cw = Math.max(1, Math.round(rect.width * dpr));
      const ch = Math.max(1, Math.round(rect.height * dpr));
      if (canvas.width !== cw || canvas.height !== ch) {
        canvas.width = cw;
        canvas.height = ch;
      }
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const W = rect.width;
      const H = rect.height;
      ctx.clearRect(0, 0, W, H);

      // Garis pindai bergerak.
      const p = ((now / 2600) % 1 + 1) % 1;
      const scanY = p * H;
      const grad = ctx.createLinearGradient(0, scanY - 26, 0, scanY + 3);
      grad.addColorStop(0, "rgba(63,231,255,0)");
      grad.addColorStop(1, "rgba(63,231,255,0.22)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, scanY - 26, W, 29);
      ctx.fillStyle = "rgba(140,245,255,0.55)";
      ctx.fillRect(0, scanY, W, 1);

      // Kilau sudut.
      const bracket = 22;
      ctx.strokeStyle = "rgba(63,231,255,0.5)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(14, 14 + bracket); ctx.lineTo(14, 14); ctx.lineTo(14 + bracket, 14);
      ctx.moveTo(W - 14 - bracket, 14); ctx.lineTo(W - 14, 14); ctx.lineTo(W - 14, 14 + bracket);
      ctx.moveTo(14, H - 14 - bracket); ctx.lineTo(14, H - 14); ctx.lineTo(14 + bracket, H - 14);
      ctx.moveTo(W - 14 - bracket, H - 14); ctx.lineTo(W - 14, H - 14); ctx.lineTo(W - 14, H - 14 - bracket);
      ctx.stroke();

      // Kotak gerakan.
      const motion = this.motion;
      if (motion && motion.available && motion.box && motion.score >= 0.6) {
        const b = motion.box;
        const bx = Math.max(6, Math.min(W - 20, b.x * W));
        const by = Math.max(6, Math.min(H - 20, b.y * H));
        const bw = Math.max(14, Math.min(W - bx - 4, b.w * W));
        const bh = Math.max(14, Math.min(H - by - 4, b.h * H));
        const pulse = 0.55 + 0.35 * Math.sin(now / 180);
        ctx.strokeStyle = `rgba(95,242,182,${pulse.toFixed(3)})`;
        ctx.lineWidth = 1.4;
        ctx.strokeRect(bx, by, bw, bh);
        // Reticle kecil di sudut kotak.
        ctx.fillStyle = "rgba(95,242,182,0.9)";
        ctx.fillRect(bx - 2, by - 2, 6, 2);
        ctx.fillRect(bx - 2, by - 2, 2, 6);
        ctx.fillRect(bx + bw - 4, by - 2, 6, 2);
        ctx.fillRect(bx + bw, by - 2, 2, 6);
        ctx.fillRect(bx - 2, by + bh - 4, 6, 2);
        ctx.fillRect(bx - 2, by + bh, 2, 6);
        ctx.fillRect(bx + bw - 4, by + bh - 4, 6, 2);
        ctx.fillRect(bx + bw, by + bh, 2, 6);
        ctx.font = "600 9px ui-monospace, monospace";
        ctx.fillStyle = "rgba(95,242,182,0.95)";
        ctx.fillText(`GERAK ${motion.score.toFixed(1)}%`, bx + 3, Math.max(12, by - 5));
      }

      // Kepala reticle pusat yang berdenyut pelan.
      const cx = W / 2;
      const cy = H / 2;
      ctx.strokeStyle = "rgba(63,231,255,0.32)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx, cy, 11 + 2 * Math.sin(now / 600), 0, Math.PI * 2);
      ctx.stroke();
      ctx.fillStyle = "rgba(63,231,255,0.75)";
      ctx.fillRect(cx - 1, cy - 18, 2, 6);
      ctx.fillRect(cx - 1, cy + 12, 2, 6);
      ctx.fillRect(cx - 18, cy - 1, 6, 2);
      ctx.fillRect(cx + 12, cy - 1, 6, 2);
    },

    /* ------------------------------------------------------------ capture */
    capture(maxWidth) {
      const video = this.els.video;
      if (!this.running || !video || !video.videoWidth) return null;
      const limit = maxWidth || 640;
      const scale = Math.min(1, limit / video.videoWidth);
      const w = Math.max(2, Math.round(video.videoWidth * scale));
      const h = Math.max(2, Math.round(video.videoHeight * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      try {
        ctx.drawImage(video, 0, 0, w, h);
        return canvas.toDataURL("image/jpeg", 0.82);
      } catch (_) {
        return null;
      }
    },

    snapshot() {
      if (!this.running) {
        if (this.handlers.onError) this.handlers.onError("Aktifkan kamera terlebih dahulu.");
        return null;
      }
      const data = this.capture(640);
      if (!data) {
        if (this.handlers.onError) this.handlers.onError("Gagal mengambil gambar dari kamera.");
        return null;
      }
      this.pendingSnapshot = { data, at: Date.now() };
      const now = new Date();
      const stamp = [now.getHours(), now.getMinutes(), now.getSeconds()].map((n) => String(n).padStart(2, "0")).join(":");
      this._renderResult({
        ok: true,
        snapshot_only: true,
        width: this.els.video.videoWidth,
        height: this.els.video.videoHeight,
        description: `Snapshot diambil pukul ${stamp} (${this.els.video.videoWidth}×${this.els.video.videoHeight}). Tekan Analisis untuk memprosesnya.`,
      });
      if (this.handlers.onSnapshot) this.handlers.onSnapshot({ at: now.toISOString(), width: this.els.video.videoWidth, height: this.els.video.videoHeight });
      return data;
    },

    /* ------------------------------------------------------------ analyze */
    async analyze(options) {
      const opts = options || {};
      if (opts.describe === undefined) opts.describe = !!this.cfg.ai_describe;
      if (this.analyzing) return null;
      if (!this.running) {
        const ok = await this.start();
        if (!ok) return null;
        // Beri waktu kamera menghasilkan bingkai pertama.
        await new Promise((resolve) => setTimeout(resolve, 650));
      }
      let data = null;
      let fromSnapshot = false;
      if (!opts.fresh && this.pendingSnapshot && Date.now() - this.pendingSnapshot.at < 12000) {
        data = this.pendingSnapshot.data;
        fromSnapshot = true;
      } else {
        data = this.capture(640);
      }
      this.pendingSnapshot = null;
      if (!data) {
        if (this.handlers.onError) this.handlers.onError("Gagal mengambil gambar dari kamera.");
        return null;
      }
      this.analyzing = true;
      const prevStatus = this.els.status ? this.els.status.textContent : "LIVE";
      this._setStatus("ANALISIS…");
      this._renderPending();
      try {
        let result;
        if (!window.JarvisAPI.standalone) {
          const res = await window.JarvisAPI.visionAnalyze({
            image: data,
            session: this.sessionId || "browser",
            describe: !!opts.describe,
            prompt: opts.prompt || "",
          });
          result = res.result || res;
        } else {
          result = await this._analyzeLocally(data, !!opts.describe, opts.prompt || "", fromSnapshot);
        }
        if (!result || result.ok === false) {
          const message = (result && result.error) || "Analisis gambar gagal.";
          this._renderResult({ ok: false, error: message });
          if (this.handlers.onError) this.handlers.onError(message);
          return result;
        }
        // Gerakan dari loop lokal bisa lebih halus untuk bingkai live.
        if (fromSnapshot || !result.motion || !result.motion.available) {
          if (this.motion && this.motion.available && !fromSnapshot) {
            result.motion = Object.assign({}, this.motion);
          }
        }
        this._renderResult(result);
        if (this.handlers.onAnalysis) this.handlers.onAnalysis(result);
        return result;
      } catch (err) {
        const message = (err && err.message) || "Analisis gambar gagal.";
        this._renderResult({ ok: false, error: message });
        if (this.handlers.onError) this.handlers.onError(message);
        return { ok: false, error: message };
      } finally {
        this.analyzing = false;
        this._setStatus(this.running ? "LIVE" : "STANDBY");
        if (this.els.status && this.running) this.els.status.textContent = prevStatus === "ANALISIS…" ? "LIVE" : "LIVE";
        if (this.els.btnAnalyze) this.els.btnAnalyze.disabled = false;
        if (this.els.btnCamAnalyze) this.els.btnCamAnalyze.disabled = false;
      }
    },

    async _analyzeLocally(dataUrl, describe, prompt, fromSnapshot) {
      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = () => reject(new Error("Gambar tidak dapat dibaca."));
        img.src = dataUrl;
      });
      const width = img.naturalWidth || img.width;
      const height = img.naturalHeight || img.height;
      const scale = Math.min(1, 320 / width);
      const w = Math.max(2, Math.round(width * scale));
      const h = Math.max(2, Math.round(height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(img, 0, 0, w, h);
      const pixels = ctx.getImageData(0, 0, w, h).data;
      const total = w * h;
      let sumL = 0, sumR = 0, sumG = 0, sumB = 0;
      const gray = new Float32Array(total);
      const buckets = new Map();
      for (let i = 0, p = 0; p < total; i += 4, p++) {
        const r = pixels[i], g = pixels[i + 1], b = pixels[i + 2];
        const l = r * 0.299 + g * 0.587 + b * 0.114;
        gray[p] = l;
        sumL += l; sumR += r; sumG += g; sumB += b;
        const key = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3);
        let bucket = buckets.get(key);
        if (!bucket) { bucket = { n: 0, r: 0, g: 0, b: 0 }; buckets.set(key, bucket); }
        bucket.n++; bucket.r += r; bucket.g += g; bucket.b += b;
      }
      let sharp = 0;
      for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
          const p = y * w + x;
          if (x + 1 < w) sharp += Math.abs(gray[p] - gray[p + 1]);
          if (y + 1 < h) sharp += Math.abs(gray[p] - gray[p + w]);
        }
      }
      sharp = sharp / total / 2;
      const brightness = sumL / total;
      let variance = 0;
      for (let p = 0; p < total; p++) {
        const d = gray[p] - brightness;
        variance += d * d;
      }
      const contrast = Math.sqrt(variance / total);
      const warmth = (sumR - sumB) / total;
      const colors = Array.from(buckets.values())
        .sort((a, b) => b.n - a.n)
        .slice(0, 5)
        .map((b) => {
          const r = Math.round(b.r / b.n), g = Math.round(b.g / b.n), bl = Math.round(b.b / b.n);
          const hex = "#" + [r, g, bl].map((v) => v.toString(16).padStart(2, "0")).join("");
          return { hex, ratio: Math.round((b.n / total) * 1000) / 10 };
        });
      const words = SCENE_WORDS(brightness, contrast, warmth);
      let motion = { score: 0, box: null, available: false };
      if (!fromSnapshot && this.motion && this.motion.available) {
        motion = Object.assign({}, this.motion);
      }
      let description = `Gambar ${width}×${height}. Adegan ${words.join(", ")}. Kecerahan ${brightness.toFixed(0)}/255, kontras ${contrast.toFixed(0)}, ketajaman ${sharp.toFixed(1)}.`;
      if (motion.available) {
        description += motion.score >= 1.0
          ? ` Gerakan terdeteksi sekitar ${motion.score}% bidang pandang.`
          : " Tidak ada gerakan berarti dibandingkan bingkai sebelumnya.";
      }
      const result = {
        ok: true,
        width, height,
        brightness: Math.round(brightness * 10) / 10,
        contrast: Math.round(contrast * 10) / 10,
        sharpness: Math.round(sharp * 100) / 100,
        warmth: Math.round(warmth * 10) / 10,
        colors,
        motion,
        scene: words,
        description,
        ai_description: null,
      };
      if (describe) {
        const base64 = String(dataUrl).split(",")[1] || "";
        if (window.JarvisOfflineBrain && typeof window.JarvisOfflineBrain.describeImage === "function") {
          try {
            const ai = await window.JarvisOfflineBrain.describeImage(base64, prompt || undefined);
            if (ai && ai.ok && ai.text) {
              result.ai_description = ai.text;
              result.ai_model = ai.model;
            } else if (ai && ai.error) {
              result.ai_error = ai.error;
            }
          } catch (err) {
            result.ai_error = (err && err.message) || String(err);
          }
        }
      }
      return result;
    },

    /* ------------------------------------------------------------- render */
    _renderPending() {
      const box = this.els.result;
      if (!box) return;
      box.textContent = "Menganalisis bingkai kamera…";
    },

    _renderResult(result) {
      const box = this.els.result;
      if (!box) return;
      box.textContent = "";
      if (!result || result.ok === false) {
        const b = document.createElement("b");
        b.textContent = "Gagal: ";
        box.appendChild(b);
        box.appendChild(document.createTextNode((result && result.error) || "Analisis tidak tersedia."));
        return;
      }
      const frag = document.createDocumentFragment();
      const mainText = result.ai_description || result.description || "";
      frag.appendChild(document.createTextNode(mainText));

      if (result.colors && result.colors.length) {
        frag.appendChild(document.createTextNode(" Warna dominan: "));
        const wrap = document.createElement("span");
        wrap.className = "swatches";
        result.colors.slice(0, 3).forEach((c) => {
          const sw = document.createElement("i");
          sw.style.background = c.hex;
          sw.title = `${c.hex} (${c.ratio}%)`;
          wrap.appendChild(sw);
        });
        frag.appendChild(wrap);
        const names = document.createElement("span");
        names.textContent = result.colors.slice(0, 3).map((c) => `${c.hex} (${c.ratio}%)`).join(", ") + ".";
        frag.appendChild(names);
      }

      if (result.scene && result.scene.length && result.ai_description) {
        const meta = document.createElement("div");
        meta.style.marginTop = "5px";
        meta.style.color = "#74a3b8";
        meta.textContent = `Lokal: kecerahan ${Math.round(result.brightness)}/255 · kontras ${Math.round(result.contrast)} · ketajaman ${Number(result.sharpness).toFixed(1)}`
          + (result.ai_model ? ` · model ${result.ai_model}` : "");
        frag.appendChild(meta);
      }
      if (result.ai_error) {
        const err = document.createElement("div");
        err.style.marginTop = "5px";
        err.style.color = "#ffc857";
        err.textContent = "Catatan AI: " + result.ai_error;
        frag.appendChild(err);
      }
      box.appendChild(frag);
    },
  };

  window.JarvisVisionAPI = Vision;
})();
