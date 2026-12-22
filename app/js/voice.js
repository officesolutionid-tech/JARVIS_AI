/* JARVIS AI — suara: pengenalan ucapan + text-to-speech.
 * Browser memakai Web Speech API; APK Android memakai jembatan native
 * (SpeechRecognizer + TextToSpeech) yang memanggil window.JarvisVoice.*.
 */
(function () {
  "use strict";

  const Native = window.JarvisNative || null;
  const hasNativeVoice = !!(Native && typeof Native.startListening === "function");

  const Voice = {
    listening: false,
    speaking: false,
    wakeMode: false,
    manualStop: false,
    recognition: null,
    restartTimer: null,
    speakTimer: null,
    handlers: { onState: null, onResult: null, onError: null, onPartial: null },
    voiceStateText: "Suara siap",

    init(handlers) {
      this.handlers = Object.assign({ onState: null, onResult: null, onError: null, onPartial: null }, handlers || {});
      window.JarvisVoice = {
        onResult: (text, final) => this._nativeResult(text, final),
        onStatus: (status) => this._nativeStatus(status),
        onError: (message) => this._emitError(message || "Pengenalan suara gagal"),
        onDoneSpeaking: () => this._doneSpeaking(),
      };
      if (this.native) this._emitState();
    },

    get native() {
      return hasNativeVoice && hasNativeHttpBridge();
    },

    get recognitionSupported() {
      return !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    },

    get speechSupported() {
      return !!(window.speechSynthesis && window.SpeechSynthesisUtterance);
    },

    _cfg() {
      return (window.JarvisOffline && window.JarvisOffline.configRaw) || window.__jarvisConfig || {
        voice: { enabled: true, auto_speak: true, rate: 1, pitch: 0.9, volume: 1, lang: "id-ID" },
        wake_word: "jarvis",
      };
    },

    _emitState(state) {
      if (typeof this.handlers.onState === "function") {
        this.handlers.onState(state || {
          listening: this.listening,
          speaking: this.speaking,
          text: this.voiceStateText,
          native: this.native,
          browserSpeech: this.recognitionSupported,
        });
      }
    },

    _emitError(message) {
      this.voiceStateText = message;
      this._emitState();
      if (typeof this.handlers.onError === "function") this.handlers.onError(message);
    },

    setVoiceStateText(text) {
      this.voiceStateText = text;
      this._emitState();
    },

    /* ------------------------------------------------------------ listening */
    startListening(options) {
      const opts = options || {};
      this.manualStop = false;
      if (this.speaking) this.stopSpeaking();
      if (this.native) {
        try {
          this.voiceStateText = "Mendengar…";
          Native.startListening();
          this._emitState();
        } catch (err) {
          this._emitError("Mikrofon native gagal dimulai: " + (err.message || err));
        }
        return true;
      }
      if (!this.recognitionSupported) {
        this._emitError("Pengenalan suara tidak didukung browser ini. Gunakan Chrome/Edge/APK JARVIS.");
        return false;
      }
      if (this.recognition) {
        try { this.recognition.abort(); } catch (_) {}
        this.recognition = null;
      }
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      const rec = new SpeechRecognition();
      const cfg = this._cfg();
      rec.lang = (cfg.voice && cfg.voice.lang) || "id-ID";
      rec.continuous = !!this.wakeMode;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      this.recognition = rec;
      this.wakeMode = !!this.wakeMode;

      rec.onstart = () => {
        this.listening = true;
        this.voiceStateText = "Mendengar…";
        this._emitState();
      };
      rec.onresult = (event) => {
        let interim = "";
        let finalText = "";
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const result = event.results[i];
          const transcript = result[0] && result[0].transcript ? result[0].transcript : "";
          if (result.isFinal) finalText += transcript;
          else interim += transcript;
        }
        if (interim && typeof this.handlers.onPartial === "function") this.handlers.onPartial(interim.trim());
        if (!finalText.trim()) return;
        this._handleTranscript(finalText.trim());
      };
      rec.onerror = (event) => {
        const code = event.error || "unknown";
        if (code === "no-speech" || code === "aborted") {
          if (this.wakeMode && !this.manualStop) this._scheduleRestart();
          return;
        }
        if (code === "not-allowed" || code === "service-not-allowed") {
          this.wakeMode = false;
          this.listening = false;
          this._emitError("Izin mikrofon ditolak atau layanan suara tidak tersedia.");
          return;
        }
        if (code === "network") {
          this._emitError("Pengenalan suara butuh koneksi/layanan browser. Di APK, pengenalan suara memakai mesin Android.");
          return;
        }
        this._emitError("Kesalahan suara: " + code);
      };
      rec.onend = () => {
        this.listening = false;
        if (this.recognition === rec) this.recognition = null;
        this.voiceStateText = this.wakeMode ? "Mode bangun aktif" : "Suara siap";
        this._emitState();
        if (this.wakeMode && !this.manualStop) this._scheduleRestart();
      };
      try {
        rec.start();
        this.voiceStateText = "Mendengar…";
        this._emitState();
        return true;
      } catch (err) {
        this._emitError("Mikrofon gagal dimulai: " + (err.message || err));
        return false;
      }
    },

    _scheduleRestart() {
      if (this.restartTimer) clearTimeout(this.restartTimer);
      this.restartTimer = setTimeout(() => {
        this.restartTimer = null;
        if (this.wakeMode && !this.manualStop && !this.listening) {
          this.startListening();
        }
      }, 450);
    },

    _handleTranscript(text) {
      let finalText = text;
      if (this.wakeMode) {
        const wake = (this._cfg().wake_word || "jarvis").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        const re = new RegExp("(?:^|\\b)(?:hey|hai|ok|oke|halo)?\\s*" + wake + "\\b[\\s,.:!-]*(.*)$", "i");
        const match = re.exec(text);
        if (!match) return;
        finalText = (match[1] || "").trim();
        if (!finalText) {
          // Hanya kata bangun yang diucapkan.
          this.voiceStateText = "Saya di sini.";
          this._emitState();
          if (typeof this.handlers.onResult === "function") {
            this.handlers.onResult("__wake__", { wake: true });
          }
          return;
        }
      }
      if (typeof this.handlers.onResult === "function") {
        this.handlers.onResult(finalText, { wake: this.wakeMode });
      }
    },

    _nativeResult(text, isFinal) {
      const value = String(text || "").trim();
      if (!value) return;
      if (!isFinal) {
        if (typeof this.handlers.onPartial === "function") this.handlers.onPartial(value);
        return;
      }
      this.listening = false;
      this.voiceStateText = this.wakeMode ? "Mode bangun aktif" : "Suara siap";
      this._emitState();
      this._handleTranscript(value);
      if (this.wakeMode && !this.manualStop) {
        if (this.restartTimer) clearTimeout(this.restartTimer);
        this.restartTimer = setTimeout(() => {
          this.restartTimer = null;
          if (this.wakeMode && !this.manualStop) this.startListening();
        }, 500);
      }
    },

    _nativeStatus(status) {
      const value = String(status || "").toLowerCase();
      if (value === "mendengar") {
        this.listening = true;
        this.voiceStateText = "Mendengar…";
      } else if (value === "berhenti" || value === "selesai") {
        this.listening = false;
        this.voiceStateText = this.wakeMode ? "Mode bangun aktif" : "Suara siap";
        if (this.wakeMode && !this.manualStop) {
          if (this.restartTimer) clearTimeout(this.restartTimer);
          this.restartTimer = setTimeout(() => {
            this.restartTimer = null;
            if (this.wakeMode && !this.manualStop) this.startListening();
          }, 600);
        }
      } else if (value === "tidak-tersedia" || value === "gagal" || value === "izin-ditolak") {
        this.listening = false;
        this.wakeMode = false;
        this._emitError(
          value === "izin-ditolak"
            ? "Izin mikrofon ditolak."
            : "Pengenalan suara Android tidak tersedia di perangkat ini (pasang layanan pengenalan suara Google/Speech Services)."
        );
        return;
      } else {
        this.listening = false;
        this.voiceStateText = "Suara siap";
      }
      this._emitState();
    },

    stopListening() {
      this.manualStop = true;
      if (this.restartTimer) {
        clearTimeout(this.restartTimer);
        this.restartTimer = null;
      }
      this.wakeMode = false;
      this.listening = false;
      if (this.native) {
        try { Native.stopListening(); } catch (_) {}
      } else if (this.recognition) {
        try { this.recognition.stop(); } catch (_) {}
        this.recognition = null;
      }
      this.voiceStateText = "Suara siap";
      this._emitState();
    },

    setWakeMode(enabled) {
      this.wakeMode = !!enabled;
      if (this.wakeMode) {
        this.manualStop = false;
        const ok = this.startListening();
        if (!ok) this.wakeMode = false;
      } else {
        this.stopListening();
      }
      return this.wakeMode;
    },

    /* ---------------------------------------------------------------- TTS */
    speak(text, options) {
      const opts = options || {};
      const clean = this._cleanText(text);
      if (!clean) return false;
      const cfg = this._cfg();
      if (opts.force !== true && cfg.voice && cfg.voice.enabled === false) return false;
      this.stopSpeaking();
      if (this.native && typeof Native.tts === "function") {
        try {
          this.speaking = true;
          this.voiceStateText = "Berbicara…";
          this._emitState();
          Native.tts(clean.slice(0, 1500));
          const expected = Math.min(60000, 1800 + clean.length * 70);
          this.speakTimer = setTimeout(() => this._doneSpeaking(), expected);
          return true;
        } catch (err) {
          this._doneSpeaking();
        }
      }
      if (!this.speechSupported) {
        this._doneSpeaking();
        return false;
      }
      try {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(clean.slice(0, 2500));
        const v = cfg.voice || {};
        utter.lang = v.lang || "id-ID";
        utter.rate = Number(v.rate) || 1;
        utter.pitch = Number(v.pitch) || 0.9;
        utter.volume = v.volume == null ? 1 : Number(v.volume);
        const voice = this._pickVoice(utter.lang);
        if (voice) utter.voice = voice;
        utter.onstart = () => {
          this.speaking = true;
          this.voiceStateText = "Berbicara…";
          this._emitState();
        };
        utter.onend = () => this._doneSpeaking();
        utter.onerror = () => this._doneSpeaking();
        this.speaking = true;
        this.voiceStateText = "Berbicara…";
        this._emitState();
        window.speechSynthesis.speak(utter);
        // Jaring pengaman bila event onend tidak terpancar (umum di beberapa WebView).
        const expected = Math.min(90000, 2500 + clean.length * 80);
        this.speakTimer = setTimeout(() => this._doneSpeaking(), expected);
        return true;
      } catch (err) {
        this._doneSpeaking();
        return false;
      }
    },

    _pickVoice(lang) {
      try {
        const voices = window.speechSynthesis.getVoices() || [];
        if (!voices.length) return null;
        const base = String(lang || "id-ID").toLowerCase();
        const exact = voices.find((v) => String(v.lang || "").toLowerCase() === base);
        if (exact) return exact;
        const prefix = base.split("-")[0];
        return voices.find((v) => String(v.lang || "").toLowerCase().startsWith(prefix)) || null;
      } catch (_) {
        return null;
      }
    },

    stopSpeaking() {
      if (this.speakTimer) {
        clearTimeout(this.speakTimer);
        this.speakTimer = null;
      }
      if (this.native && typeof Native.stopTts === "function") {
        try { Native.stopTts(); } catch (_) {}
      }
      if (this.speechSupported) {
        try { window.speechSynthesis.cancel(); } catch (_) {}
      }
      if (this.speaking) this._doneSpeaking();
    },

    _doneSpeaking() {
      if (this.speakTimer) {
        clearTimeout(this.speakTimer);
        this.speakTimer = null;
      }
      this.speaking = false;
      this.voiceStateText = this.wakeMode ? "Mode bangun aktif" : "Suara siap";
      this._emitState();
    },

    _cleanText(text) {
      return String(text || "")
        .replace(/```[\s\S]*?```/g, " kode ")
        .replace(/[*_`#>|]/g, " ")
        .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, "")
        .replace(/\s+/g, " ")
        .trim();
    },

    vibrate(ms) {
      if (this.native && typeof Native.vibrate === "function") {
        try { Native.vibrate(ms || 30); return; } catch (_) {}
      }
      if (navigator.vibrate) {
        try { navigator.vibrate(ms || 30); } catch (_) {}
      }
    },
  };

  function hasNativeHttpBridge() {
    return !!(Native && typeof Native.httpFetch === "function");
  }

  // Beberapa browser memuat daftar suara secara asinkron.
  if (window.speechSynthesis && typeof window.speechSynthesis.getVoices === "function") {
    try { window.speechSynthesis.getVoices(); } catch (_) {}
  }

  window.JarvisVoiceAPI = Voice;
})();
