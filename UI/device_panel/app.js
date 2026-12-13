(function () {
  "use strict";

  const SAVE_KEY = "kitchen.settings";
  const DEFAULTS = { mic_id: "default", speaker_id: "default", camera_id: "default", mic_label: "", speaker_label: "", camera_label: "",
                     mic_volume: 75, speaker_volume: 75, assistant_volume: 80, voice_commands: true };
  const LISTEN_MS = 4000;
  const SILENCE = 0.01;
  const METER_BARS = 24;

  const T = {
    systemDefault: "System default",
    noSwitch: "System default (this browser can't switch speakers)",
    defaultCamera: "Default camera",
    test: "🎤 Test mic & speaker",
    allowAudio: "Allow microphone access so we can show your devices and test them.",
    allow: "Allow access",
    tryAgain: "Try again",
    blocked: "Access is blocked. Click the lock icon next to the address bar, allow the microphone, then reload this page.",
    insecure: "This browser only allows the microphone and camera on https:// or localhost. Open the app with one of those addresses.",
    unsupported: "This browser can't list audio devices. Try Chrome, Edge or Firefox.",
    starting: "Starting your microphone…",
    speakNow: (s) => `Speak now… ${s}s`,
    playing: "Playing your voice back…",
    heard: "Did you hear your voice?",
    yes: "Yes, I heard it",
    no: "No",
    ok: "✓ Microphone and speaker are working.",
    okMicOnly: "✓ Microphone works. (This browser can't record a playback, so the speaker was not tested.)",
    silent: "We couldn't hear anything. Check that the right microphone is selected, that it isn't muted and that the volume is up.",
    unheard: "We heard you, but you didn't hear the playback. Check the speaker volume, the selected speaker and that the sound isn't muted.",
    voiceHint: "Speak to control the assistant. Say “Hey cookbook” to wake it up.",
    voiceNeedsMic: "Allow microphone access above, or voice commands can't hear you.",
    camOff: "Camera is off",
    camStarting: "Starting the camera…",
    camTurnOn: "Turn camera on",
    camTurnOff: "Turn camera off",
    camIsOn: "camera is ON",
  };

  function clamp(n, lo, hi) { n = Number(n); if (!Number.isFinite(n)) n = lo; return Math.min(hi, Math.max(lo, n)); }
  const micGain = (volume) => clamp(volume, 0, 100) / 50;
  const chimeGain = (effective) => 0.4 * clamp(effective, 0, 1);
  function rmsOf(samples) {
    let sum = 0;
    for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
    return samples.length ? Math.sqrt(sum / samples.length) : 0;
  }
  function levelFromRms(rms) {
    if (!(rms > 0)) return 0;
    return clamp((20 * Math.log10(rms) + 60) / 60, 0, 1);
  }
  const cleanId = (v) => (typeof v === "string" && v.length > 0 && v.length <= 300 ? v : "default");
  function cleanSettings(raw) {
    const out = {};
    if (!raw || typeof raw !== "object") return out;
    for (const key of ["mic_id", "speaker_id", "camera_id"]) if (key in raw) out[key] = cleanId(raw[key]);
    for (const key of ["mic_label", "speaker_label", "camera_label"]) if (key in raw) out[key] = typeof raw[key] === "string" ? raw[key].slice(0, 200) : "";
    for (const key of ["mic_volume", "speaker_volume", "assistant_volume"]) if (key in raw) out[key] = Math.round(clamp(raw[key], 0, 100));
    if ("voice_commands" in raw) out.voice_commands = raw.voice_commands === true;
    return out;
  }
  function friendlyError(error, what) {
    const name = error && error.name;
    if (name === "NotAllowedError" || name === "SecurityError")
      return `Access to your ${what} is blocked. Click the lock icon next to the address bar, allow the ${what}, then try again.`;
    if (name === "NotFoundError" || name === "OverconstrainedError")
      return `We couldn't find that ${what}. Is it plugged in? Pick another one from the list.`;
    if (name === "NotReadableError" || name === "AbortError")
      return `Your ${what} is being used by another program. Close it and try again.`;
    return `Something went wrong with your ${what}.${error && error.message ? " " + error.message : ""}`;
  }
  const deviceName = (device, index, noun) => (device.label && device.label.trim()) || `${noun} ${index + 1}`;
  const constraintsFor = (id, extra) => Object.assign({}, extra, id && id !== "default" ? { deviceId: { exact: id } } : {});

  function loadSaved() {
    try { return cleanSettings(JSON.parse(window.localStorage.getItem(SAVE_KEY) || "null")); } catch (e) { return {}; }
  }
  function writeSaved(partial) {
    try { window.localStorage.setItem(SAVE_KEY, JSON.stringify(Object.assign({}, loadSaved(), cleanSettings(partial)))); } catch (e) { }
  }

  const $ = (id) => document.getElementById(id);
  function send(message) { window.parent.postMessage(Object.assign({ isStreamlitMessage: true }, message), "*"); }
  let lastSent = "";
  function emit(value) {
    const text = JSON.stringify(value);
    if (text === lastSent) return;
    lastSent = text;
    send({ type: "streamlit:setComponentValue", value: value, dataType: "json" });
  }
  function fitHeight() {
    const root = $("root");
    send({ type: "streamlit:setFrameHeight", height: Math.ceil((root ? root.getBoundingClientRect().height : 0) + 16) });
  }
  function applyTheme(theme) {
    if (!theme) return;
    const root = document.documentElement.style;
    if (theme.textColor) root.setProperty("--text", theme.textColor);
    if (theme.backgroundColor) root.setProperty("--field", theme.backgroundColor);
    if (theme.font) document.body.style.fontFamily = theme.font;
  }

  const hasDevices = () => !!(navigator.mediaDevices && navigator.mediaDevices.enumerateDevices);
  const sinkSupported = () => typeof HTMLMediaElement !== "undefined" && "setSinkId" in HTMLMediaElement.prototype;
  function fillSelect(select, items, current, defaultLabel, label) {
    select.innerHTML = "";
    const add = (value, label) => { const o = document.createElement("option"); o.value = value; o.textContent = label; select.appendChild(o); };
    add("default", defaultLabel);
    items.forEach((d) => add(d.id, d.label));
    const found = items.find((d) => d.id === current) || (label ? items.find((d) => d.label === label) : null);
    select.value = found ? found.id : "default";
    return select.value;
  }
  const chosenLabel = (select) => (select.value === "default" ? "" : select.options[select.selectedIndex].textContent);
  function setSlider(input, output, value) {
    input.value = value;
    input.style.setProperty("--fill", value + "%");
    output.textContent = value;
    input.setAttribute("aria-valuetext", value + " percent");
  }
  async function listDevices() {
    const all = await navigator.mediaDevices.enumerateDevices();
    const real = (d) => d.deviceId && d.deviceId !== "default" && d.deviceId !== "communications";
    const pick = (kind, noun) => all.filter((d) => d.kind === kind && real(d)).map((d, i) => ({ id: d.deviceId, label: deviceName(d, i, noun) }));
    return { mics: pick("audioinput", "Microphone"), speakers: pick("audiooutput", "Speaker"), cameras: pick("videoinput", "Camera"),
             labelled: all.some((d) => d.label) };
  }
  function stopStream(stream) { if (stream) stream.getTracks().forEach((t) => t.stop()); }

  function mountAudio(args) {
    const state = Object.assign({}, DEFAULTS, loadSaved(), cleanSettings(args.initial));
    let devices = { mics: [], speakers: [] };
    let permission = "prompt";
    let lastTest = null;
    let busy = false;
    let audioCtx = null;
    let emitTimer = 0;

    $("root").setAttribute("aria-label", "Microphone and speaker settings");
    $("root").innerHTML = `
      <div id="banner" class="banner" hidden><span id="bannerText"></span><button id="allow" type="button" class="pill small"></button></div>
      <div class="grid">
        <div class="col">
          <label for="mic">Microphone</label>
          <select id="mic"></select>
          <label for="micvol" class="row-gap">Volume (Microphone)</label>
          <div class="slider-row"><span class="end" aria-hidden="true">0</span><input id="micvol" type="range" min="0" max="100" step="1"><span class="end" aria-hidden="true">100</span><output id="micvolOut" for="micvol"></output></div>
          <label class="check" for="voice"><input id="voice" type="checkbox"> Enable voice commands</label>
          <p class="hint" id="voiceHint"></p>
        </div>
        <div class="col">
          <label for="spk">Speaker</label>
          <select id="spk"></select>
          <label for="spkvol" class="row-gap">Volume (Speaker)</label>
          <div class="slider-row"><span class="end" aria-hidden="true">0</span><input id="spkvol" type="range" min="0" max="100" step="1"><span class="end" aria-hidden="true">100</span><output id="spkvolOut" for="spkvol"></output></div>
          <button id="test" type="button" class="pill row-gap"></button>
          <div id="meter" class="meter" role="meter" aria-label="Microphone level" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"></div>
          <div id="status" class="status" role="status" aria-live="polite"></div>
        </div>
      </div>
      <div class="grid row-gap">
        <div class="col assistant"><label for="aivol">AI Assistant Volume</label></div>
        <div class="col"><div class="slider-row"><span class="end" aria-hidden="true">0</span><input id="aivol" type="range" min="0" max="100" step="1"><span class="end" aria-hidden="true">100</span><output id="aivolOut" for="aivol"></output><span aria-hidden="true">🔊</span></div></div>
      </div>`;

    const el = { mic: $("mic"), spk: $("spk"), micvol: $("micvol"), micvolOut: $("micvolOut"), spkvol: $("spkvol"), spkvolOut: $("spkvolOut"),
                 aivol: $("aivol"), aivolOut: $("aivolOut"), voice: $("voice"), voiceHint: $("voiceHint"), test: $("test"), meter: $("meter"),
                 status: $("status"), banner: $("banner"), bannerText: $("bannerText"), allow: $("allow") };
    el.test.textContent = T.test;
    for (let i = 0; i < METER_BARS; i++) el.meter.appendChild(document.createElement("i"));

    function showSliders() {
      setSlider(el.micvol, el.micvolOut, state.mic_volume);
      setSlider(el.spkvol, el.spkvolOut, state.speaker_volume);
      setSlider(el.aivol, el.aivolOut, state.assistant_volume);
    }
    function drawMeter(level) {
      const lit = Math.round(level * METER_BARS);
      Array.prototype.forEach.call(el.meter.children, (bar, i) => {
        bar.className = i < lit ? "on" + (i >= METER_BARS * 0.9 ? " max" : i >= METER_BARS * 0.7 ? " hot" : "") : "";
      });
      el.meter.setAttribute("aria-valuenow", String(Math.round(level * 100)));
    }
    function setStatus(text, kind, buttons) {
      el.status.className = "status" + (kind ? " " + kind : "");
      el.status.textContent = text || "";
      (buttons || []).forEach(([label, onClick]) => {
        const b = document.createElement("button");
        b.type = "button"; b.className = "pill small"; b.textContent = label; b.addEventListener("click", onClick);
        el.status.appendChild(b);
      });
      fitHeight();
    }
    function showVoiceHint() {
      el.voiceHint.textContent = state.voice_commands && permission !== "granted" ? T.voiceNeedsMic : T.voiceHint;
    }
    function showBanner() {
      const messages = { prompt: T.allowAudio, denied: T.blocked, insecure: T.insecure, unsupported: T.unsupported };
      const text = messages[permission];
      el.banner.hidden = !text;
      el.banner.classList.toggle("err", permission === "denied" || permission === "insecure" || permission === "unsupported");
      el.bannerText.textContent = text || "";
      el.allow.hidden = !(permission === "prompt" || permission === "denied");
      el.allow.textContent = permission === "denied" ? T.tryAgain : T.allow;
      showVoiceHint();
      fitHeight();
    }
    function enableTest() { el.test.disabled = busy || permission === "insecure" || permission === "unsupported"; }

    function sendNow() {
      emit({ kind: "audio", permission: permission, sink_id_supported: sinkSupported(), test: lastTest,
             settings: { mic_id: state.mic_id, speaker_id: state.speaker_id, mic_label: state.mic_label, speaker_label: state.speaker_label, mic_volume: state.mic_volume, speaker_volume: state.speaker_volume,
                         assistant_volume: state.assistant_volume, voice_commands: state.voice_commands },
             devices: { mics: devices.mics, speakers: devices.speakers } });
    }
    function changed() {
      writeSaved(state);
      clearTimeout(emitTimer);
      emitTimer = setTimeout(sendNow, 120);
    }

    async function refreshDevices() {
      if (!window.isSecureContext && location.hostname !== "localhost") { permission = "insecure"; }
      else if (!hasDevices()) { permission = "unsupported"; }
      else {
        const found = await listDevices();
        devices = { mics: found.mics, speakers: found.speakers };
        if (found.labelled) permission = "granted";
      }
      state.mic_id = fillSelect(el.mic, devices.mics, state.mic_id, T.systemDefault, state.mic_label);
      state.speaker_id = fillSelect(el.spk, sinkSupported() ? devices.speakers : [], state.speaker_id, sinkSupported() ? T.systemDefault : T.noSwitch, state.speaker_label);
      state.mic_label = chosenLabel(el.mic) || (state.mic_id === "default" ? "" : state.mic_label);
      state.speaker_label = chosenLabel(el.spk) || (state.speaker_id === "default" ? "" : state.speaker_label);
      el.spk.disabled = !sinkSupported();
      writeSaved(state);
      showBanner(); enableTest(); sendNow();
    }
    async function askPermission() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stopStream(stream);
        permission = "granted";
      } catch (error) {
        permission = error && (error.name === "NotAllowedError" || error.name === "SecurityError") ? "denied" : permission;
        setStatus(friendlyError(error, "microphone"), "err");
      }
      await refreshDevices();
    }

    function context() {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      return audioCtx;
    }
    async function toSpeaker(audio) {
      if (sinkSupported() && audio.setSinkId) { try { await audio.setSinkId(state.speaker_id === "default" ? "" : state.speaker_id); } catch (e) { } }
    }
    const effectiveVolume = () => (clamp(state.speaker_volume, 0, 100) / 100) * (clamp(state.assistant_volume, 0, 100) / 100);
    async function chime() {
      const volume = chimeGain(effectiveVolume());
      if (!volume || busy) return;
      try {
        const ctx = context(); await ctx.resume();
        const out = ctx.createMediaStreamDestination(), gain = ctx.createGain();
        gain.connect(out);
        const now = ctx.currentTime;
        [[660, 0], [880, 0.16]].forEach(([freq, at]) => {
          const osc = ctx.createOscillator(); osc.type = "sine"; osc.frequency.value = freq; osc.connect(gain);
          gain.gain.setValueAtTime(0.0001, now + at);
          gain.gain.exponentialRampToValueAtTime(volume, now + at + 0.02);
          gain.gain.exponentialRampToValueAtTime(0.0001, now + at + 0.15);
          osc.start(now + at); osc.stop(now + at + 0.16);
        });
        const audio = new Audio(); audio.srcObject = out.stream;
        await toSpeaker(audio); await audio.play();
        setTimeout(() => { audio.pause(); audio.srcObject = null; }, 600);
      } catch (e) { }
    }
    function recorderFor(stream) {
      if (typeof MediaRecorder === "undefined") return null;
      const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t));
      let recorder;
      try { recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream); } catch (e) { return null; }
      const chunks = [];
      recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
      return { start: () => recorder.start(),
               stop: () => new Promise((resolve) => {
                 recorder.onstop = () => resolve(chunks.length ? new Blob(chunks, { type: recorder.mimeType || mime || "audio/webm" }) : null);
                 if (recorder.state !== "inactive") recorder.stop(); else resolve(null);
               }) };
    }
    async function playBack(blob) {
      const url = URL.createObjectURL(blob), audio = new Audio(url);
      audio.volume = clamp(state.speaker_volume, 0, 100) / 100;
      await toSpeaker(audio);
      await new Promise((resolve) => {
        const done = () => resolve();
        audio.addEventListener("ended", done); audio.addEventListener("error", done);
        setTimeout(done, LISTEN_MS + 3000);
        audio.play().catch(done);
      });
      URL.revokeObjectURL(url);
    }
    function finish(status, text, kind) {
      lastTest = { status: status, at: Date.now() };
      busy = false; enableTest(); drawMeter(0);
      setStatus(text, kind);
      sendNow();
    }

    async function runTest() {
      if (busy) return;
      busy = true; enableTest(); lastTest = null; setStatus(T.starting);
      let stream = null;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: constraintsFor(state.mic_id, { echoCancellation: true, noiseSuppression: true, autoGainControl: false }) });
        permission = "granted";
        const ctx = context(); await ctx.resume();
        const source = ctx.createMediaStreamSource(stream), gain = ctx.createGain(), analyser = ctx.createAnalyser(), sink = ctx.createMediaStreamDestination();
        gain.gain.value = micGain(state.mic_volume);
        analyser.fftSize = 1024;
        source.connect(gain); gain.connect(analyser); gain.connect(sink);
        const samples = new Float32Array(analyser.fftSize), recorder = recorderFor(sink.stream);
        let peak = 0;
        if (recorder) recorder.start();
        const startedAt = performance.now();
        await new Promise((resolve) => {
          const timer = setInterval(() => {
            analyser.getFloatTimeDomainData(samples);
            const rms = rmsOf(samples); peak = Math.max(peak, rms); drawMeter(levelFromRms(rms));
            const left = Math.max(0, LISTEN_MS - (performance.now() - startedAt));
            setStatus(T.speakNow(Math.ceil(left / 1000)));
            if (left <= 0) { clearInterval(timer); resolve(); }
          }, 50);
        });
        const recording = recorder ? await recorder.stop() : null;
        stopStream(stream); stream = null;
        if (peak < SILENCE) return finish("mic_silent", T.silent, "warn");
        if (!recording) return finish("mic_ok", T.okMicOnly, "ok");
        drawMeter(0); setStatus(T.playing);
        await playBack(recording);
        setStatus(T.heard, "", [[T.yes, () => finish("ok", T.ok, "ok")], [T.no, () => finish("speaker_unheard", T.unheard, "warn")]]);
      } catch (error) {
        stopStream(stream);
        finish("error", friendlyError(error, "microphone"), "err");
      }
    }

    el.mic.addEventListener("change", () => { state.mic_id = el.mic.value; state.mic_label = chosenLabel(el.mic); changed(); });
    el.spk.addEventListener("change", () => { state.speaker_id = el.spk.value; state.speaker_label = chosenLabel(el.spk); changed(); chime(); });
    [["micvol", "micvolOut", "mic_volume"], ["spkvol", "spkvolOut", "speaker_volume"], ["aivol", "aivolOut", "assistant_volume"]].forEach(([id, out, key]) => {
      $(id).addEventListener("input", (e) => { state[key] = Math.round(clamp(e.target.value, 0, 100)); setSlider($(id), $(out), state[key]); changed(); });
      if (key !== "mic_volume") $(id).addEventListener("change", chime);
    });
    el.voice.addEventListener("change", () => { state.voice_commands = el.voice.checked; showVoiceHint(); changed(); });
    el.test.addEventListener("click", runTest);
    el.allow.addEventListener("click", askPermission);

    el.voice.checked = state.voice_commands;
    showSliders(); drawMeter(0); showBanner(); enableTest();
    refreshDevices().catch(() => { permission = "unsupported"; showBanner(); sendNow(); });
    if (hasDevices()) navigator.mediaDevices.addEventListener("devicechange", () => refreshDevices().catch(() => {}));
    try {
      if (navigator.permissions && navigator.permissions.query) navigator.permissions.query({ name: "microphone" }).then((p) => {
        const apply = () => { if (p.state === "denied") { permission = "denied"; } else if (p.state === "granted") { permission = "granted"; } showBanner(); enableTest(); sendNow(); };
        p.addEventListener("change", () => refreshDevices().then(apply)); if (p.state === "denied") apply();
      }).catch(() => {});
    } catch (e) { }
    window.addEventListener("pagehide", () => { if (audioCtx) audioCtx.close(); });
    sendNow();
  }

  function mountCamera(args) {
    const start0 = Object.assign({}, DEFAULTS, loadSaved(), cleanSettings(args.initial));
    const state = { camera_id: start0.camera_id, camera_label: start0.camera_label, camera_on: false };
    let cameras = [];
    let stream = null;
    let phase = "off";
    let error = "";
    let token = 0;

    $("root").setAttribute("aria-label", "Camera settings");
    $("root").innerHTML = `
      <label for="cam">Camera selection</label>
      <select id="cam"></select>
      <div id="preview" class="preview"><video id="video" autoplay playsinline muted></video><div id="overlay" class="overlay"></div></div>
      <div class="cam-actions">
        <button id="camBtn" type="button" class="pill" aria-pressed="false"></button>
        <span id="onDot" class="on-indicator" hidden role="status"><span class="dot" aria-hidden="true"></span><span class="camera-on">${T.camIsOn}</span></span>
      </div>`;
    const el = { cam: $("cam"), preview: $("preview"), video: $("video"), overlay: $("overlay"), btn: $("camBtn"), dot: $("onDot") };

    function show() {
      const on = phase === "on";
      el.preview.classList.toggle("live", on);
      el.overlay.className = "overlay" + (phase === "error" ? " err" : "");
      el.overlay.textContent = phase === "error" ? error : phase === "starting" ? T.camStarting : T.camOff;
      el.btn.textContent = on || phase === "starting" ? T.camTurnOff : T.camTurnOn;
      el.btn.classList.toggle("on", on);
      el.btn.setAttribute("aria-pressed", String(on));
      el.dot.hidden = !on;
      fitHeight();
    }
    function sendNow() {
      emit({ kind: "camera", state: phase, error: error, settings: { camera_id: state.camera_id, camera_label: state.camera_label }, camera_on: phase === "on", devices: { cameras: cameras } });
    }
    async function refreshCameras() {
      if (!hasDevices()) return;
      try { cameras = (await listDevices()).cameras; } catch (e) { cameras = []; }
      state.camera_id = fillSelect(el.cam, cameras, state.camera_id, T.defaultCamera, state.camera_label);
      state.camera_label = chosenLabel(el.cam) || (state.camera_id === "default" ? "" : state.camera_label);
      writeSaved({ camera_id: state.camera_id, camera_label: state.camera_label });
    }
    function stop(next) {
      token += 1;
      stopStream(stream); stream = null; el.video.srcObject = null;
      phase = next || "off"; show(); sendNow();
    }
    async function start() {
      const mine = ++token;
      phase = "starting"; error = ""; show(); sendNow();
      if (!hasDevices() || !navigator.mediaDevices.getUserMedia) { error = T.insecure; phase = "error"; show(); sendNow(); return; }
      try {
        const opened = await navigator.mediaDevices.getUserMedia({ video: constraintsFor(state.camera_id, {}) });
        if (mine !== token) { stopStream(opened); return; }
        stream = opened; el.video.srcObject = opened;
        opened.getVideoTracks().forEach((t) => t.addEventListener("ended", () => { if (stream === opened) { error = "The camera was disconnected."; stop("error"); } }));
        await el.video.play().catch(() => {});
        phase = "on"; show(); sendNow();
        await refreshCameras(); sendNow();
      } catch (e) {
        if (mine !== token) return;
        stream = null; error = friendlyError(e, "camera"); phase = "error"; show(); sendNow();
      }
    }

    el.btn.addEventListener("click", () => { if (phase === "on" || phase === "starting") stop(); else start(); });
    el.cam.addEventListener("change", () => {
      state.camera_id = el.cam.value; state.camera_label = chosenLabel(el.cam); writeSaved({ camera_id: state.camera_id, camera_label: state.camera_label });
      if (phase === "on" || phase === "starting") start();
      else sendNow();
    });
    if (hasDevices()) navigator.mediaDevices.addEventListener("devicechange", () => refreshCameras().then(sendNow).catch(() => {}));
    window.addEventListener("pagehide", () => stopStream(stream));
    show();
    refreshCameras().then(sendNow);
    sendNow();
  }

  let mounted = false;
  function onRender(args, theme) {
    applyTheme(theme);
    if (mounted) return;
    mounted = true;
    if (args.mode === "camera") mountCamera(args); else mountAudio(args);
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(fitHeight).observe($("root"));
    fitHeight();
  }
  window.addEventListener("message", (event) => {
    const data = event.data;
    if (data && data.type === "streamlit:render") onRender(data.args || {}, data.theme || null);
  });
  window.KitchenDevices = { clamp, micGain, chimeGain, rmsOf, levelFromRms, cleanSettings, friendlyError, deviceName, constraintsFor };
  send({ type: "streamlit:componentReady", apiVersion: 1 });
})();
