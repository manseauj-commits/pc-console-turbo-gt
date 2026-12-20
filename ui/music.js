// Generative menu music + boot jingles, all synthesized live with WebAudio (no audio files).
// Each theme (themes.js) supplies a "score": chords, instruments and texture layers.
const Music = (() => {
  const midi = n => 440 * Math.pow(2, (n - 69) / 12);
  const VOLUMES = { low: 0.5, medium: 0.85, high: 1.3 };
  const rand = (a, b) => a + Math.random() * (b - a);
  const pick = arr => arr[Math.floor(Math.random() * arr.length)];

  let c, out = null, bus = null, score = null, ready = false;
  let enabled = true, level = 'medium', playing = false, paused = false;
  let timers = [], voices = [], chordIdx = 0;

  function impulse(seconds, decay) {
    const len = Math.floor(c.sampleRate * seconds);
    const buf = c.createBuffer(2, len, c.sampleRate);
    for (let ch = 0; ch < 2; ch++) {
      const d = buf.getChannelData(ch);
      for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
    }
    return buf;
  }

  let noiseBuf = null;
  function noise() {
    if (!noiseBuf) {
      noiseBuf = c.createBuffer(1, c.sampleRate * 2, c.sampleRate);
      const d = noiseBuf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    const s = c.createBufferSource();
    s.buffer = noiseBuf; s.loop = true;
    return s;
  }

  // A fresh output chain (gain -> dry + reverb -> speakers) for a score.
  function chain(rv = {}) {
    const master = c.createGain();
    master.gain.value = 0;
    master.connect(c.destination);
    const conv = c.createConvolver();
    conv.buffer = impulse(rv.secs || 5, rv.decay || 2.5);
    const wet = c.createGain(); wet.gain.value = rv.wet ?? 0.8;
    const dry = c.createGain(); dry.gain.value = rv.dry ?? 0.35;
    conv.connect(wet).connect(master);
    const input = c.createGain();
    input.connect(dry).connect(master);
    input.connect(conv);
    return { master, input };
  }

  // ------------------------------------------------------------ instruments
  // Every instrument takes (t, note(s), opts, dest) and schedules itself.
  const inst = {
    pad(t, notes, o, dest, dur) {
      const g = c.createGain();
      const atk = o.attack ?? 4, rel = o.release ?? 5;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(1, t + atk);
      g.gain.setValueAtTime(1, t + dur);
      g.gain.linearRampToValueAtTime(0, t + dur + rel);
      const f = c.createBiquadFilter();
      f.type = 'lowpass'; f.frequency.value = o.cutoff ?? 800; f.Q.value = o.q ?? 0.4;
      const lfo = c.createOscillator(), la = c.createGain();
      lfo.frequency.value = rand(0.05, 0.1); la.gain.value = o.lfo ?? 300;
      lfo.connect(la).connect(f.frequency);
      f.connect(g).connect(dest);
      const oscs = [lfo];
      notes.forEach(n => (o.detune ?? [-7, 7]).forEach(dt => {
        const x = c.createOscillator(), xg = c.createGain();
        x.type = o.wave || 'sawtooth';
        x.frequency.value = midi(n + (o.octave || 0) * 12);
        x.detune.value = dt + rand(-2, 2);
        xg.gain.value = o.gain ?? 0.04;
        x.connect(xg).connect(f);
        oscs.push(x);
      }));
      if (o.sub) {
        const s = c.createOscillator(), sg = c.createGain();
        s.type = 'sine'; s.frequency.value = midi(notes[0] - 12); sg.gain.value = o.sub;
        s.connect(sg).connect(g);
        oscs.push(s);
      }
      const end = t + dur + rel + 0.2;
      oscs.forEach(x => { x.start(t); x.stop(end); });
      voices.push({ g, end });
    },
    // short plucked/struck note: bells, piano-ish, harp
    bell(t, note, o, dest) {
      const g = c.createGain(), pan = c.createStereoPanner();
      pan.pan.value = o.pan ?? rand(-0.6, 0.6);
      const peak = o.gain ?? 0.035, decay = o.decay ?? 3;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(peak, t + (o.attack ?? 0.012));
      g.gain.exponentialRampToValueAtTime(0.0001, t + decay);
      g.connect(pan).connect(dest);
      const partials = o.partials || [[1, 1], [2.01, 0.25]];
      partials.forEach(([mult, amp]) => {
        const x = c.createOscillator(), xg = c.createGain();
        x.type = o.wave || 'sine';
        x.frequency.value = midi(note) * mult;
        xg.gain.value = amp;
        x.connect(xg).connect(g);
        x.start(t); x.stop(t + decay + 0.1);
      });
    },
    // filtered noise swell: wind, air, whooshes
    air(t, dur, o, dest) {
      const s = noise(), f = c.createBiquadFilter(), g = c.createGain();
      f.type = o.type || 'bandpass'; f.Q.value = o.q ?? 0.8;
      f.frequency.setValueAtTime(o.from ?? 300, t);
      f.frequency.exponentialRampToValueAtTime(o.to ?? 1200, t + dur * 0.6);
      f.frequency.exponentialRampToValueAtTime(o.end ?? (o.from ?? 300), t + dur);
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(o.gain ?? 0.03, t + dur * (o.peak ?? 0.5));
      g.gain.linearRampToValueAtTime(0, t + dur);
      s.connect(f).connect(g).connect(dest);
      s.start(t); s.stop(t + dur + 0.1);
    },
    // low percussive thump
    thump(t, o, dest) {
      const x = c.createOscillator(), g = c.createGain();
      x.type = 'sine';
      x.frequency.setValueAtTime(o.from ?? 110, t);
      x.frequency.exponentialRampToValueAtTime(o.to ?? 40, t + (o.sweep ?? 0.35));
      g.gain.setValueAtTime(o.gain ?? 0.25, t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + (o.decay ?? 0.9));
      x.connect(g).connect(dest);
      x.start(t); x.stop(t + (o.decay ?? 0.9) + 0.1);
    },
    // rising/falling filtered saw swell (the classic start-up "whoom")
    swell(t, notes, o, dest) {
      const f = c.createBiquadFilter(), g = c.createGain();
      const dur = o.dur ?? 2.6;
      f.type = 'lowpass'; f.Q.value = o.q ?? 6;
      f.frequency.setValueAtTime(o.from ?? 120, t);
      f.frequency.exponentialRampToValueAtTime(o.to ?? 2600, t + (o.rise ?? 1.1));
      f.frequency.exponentialRampToValueAtTime(o.end ?? 400, t + dur);
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(o.gain ?? 0.09, t + (o.rise ?? 1.1) * 0.85);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      f.connect(g).connect(dest);
      notes.forEach((n, i) => {
        const x = c.createOscillator();
        x.type = o.wave || 'sawtooth';
        x.frequency.setValueAtTime(midi(n) * (o.bend ?? 0.985), t);
        x.frequency.exponentialRampToValueAtTime(midi(n), t + (o.rise ?? 1.1));
        x.detune.value = i % 2 ? 6 : -6;
        x.connect(f);
        x.start(t); x.stop(t + dur + 0.1);
      });
    },
    // sustained chord with simple envelope (resolve chords in jingles)
    chord(t, notes, o, dest) {
      notes.forEach((n, i) => {
        const x = c.createOscillator(), g = c.createGain();
        x.type = (o.waves && o.waves[i]) || o.wave || 'sine';
        x.frequency.value = midi(n);
        const peak = (o.gains && o.gains[i]) ?? o.gain ?? 0.045;
        g.gain.setValueAtTime(0, t);
        g.gain.linearRampToValueAtTime(peak, t + (o.attack ?? 0.06));
        g.gain.exponentialRampToValueAtTime(0.0001, t + (o.decay ?? 2.6));
        x.connect(g).connect(dest);
        x.start(t); x.stop(t + (o.decay ?? 2.6) + 0.1);
      });
    },
  };

  // ------------------------------------------------------------ background score
  function later(fn, ms) { const id = setTimeout(fn, ms); timers.push(id); return id; }

  function nextChord() {
    if (!playing || paused) return;
    const s = score;
    const notes = s.chords[chordIdx % s.chords.length];
    const t = c.currentTime + 0.05;
    inst.pad(t, notes, s.pad, bus, s.chordSecs);
    if (s.arp) {  // gentle broken-chord figure across the bar
      const step = s.arp.step ?? 0.5, count = Math.floor(s.chordSecs / step);
      const seq = s.arp.pattern || [0, 1, 2, 3, 2, 1];
      for (let i = 0; i < count; i++) {
        if (Math.random() > (s.arp.density ?? 0.85)) continue;
        const n = notes[seq[i % seq.length] % notes.length] + 12 * (s.arp.octave ?? 1);
        inst.bell(t + i * step, n, s.arp, bus);
      }
    }
    if (s.pulse) {  // slow heartbeat bass
      const beat = 60 / s.pulse.bpm;
      for (let b = 0; b < s.chordSecs / beat; b++) {
        inst.thump(t + b * beat, { from: midi(notes[0] - 12) * 2, to: midi(notes[0] - 12), gain: s.pulse.gain, decay: s.pulse.decay ?? 0.7, sweep: 0.12 }, bus);
      }
    }
    if (s.air) inst.air(t, s.chordSecs + 3, s.air, bus);
    chordIdx++;
    voices = voices.filter(v => v.end > c.currentTime);
    later(nextChord, s.chordSecs * 1000);
  }

  function nextChime() {
    if (!playing || paused || !score.chime) return;
    const ch = score.chime;
    if (Math.random() < (ch.prob ?? 0.8)) {
      inst.bell(c.currentTime + 0.02, pick(ch.notes), ch, bus);
      if (Math.random() < (ch.double ?? 0.3)) inst.bell(c.currentTime + rand(0.2, 0.45), pick(ch.notes), Object.assign({}, ch, { gain: (ch.gain ?? 0.035) * 0.7 }), bus);
    }
    later(nextChime, rand(ch.min ?? 1.8, ch.max ?? 6) * 1000);
  }

  function fadeTo(value, secs) {
    const t = c.currentTime;
    out.master.gain.cancelScheduledValues(t);
    out.master.gain.setValueAtTime(out.master.gain.value, t);
    out.master.gain.linearRampToValueAtTime(value, t + secs);
  }

  function silenceVoices() {
    const t = c.currentTime;
    voices.forEach(v => {
      v.g.gain.cancelScheduledValues(t);
      v.g.gain.setValueAtTime(v.g.gain.value, t);
      v.g.gain.linearRampToValueAtTime(0, t + 0.3);
    });
    voices = [];
  }

  function begin() {
    timers.forEach(clearTimeout); timers = [];
    fadeTo((score.volume ?? 0.35) * VOLUMES[level], 5);
    nextChord();
    later(nextChime, 3000);
  }

  function halt(fadeSecs) {
    timers.forEach(clearTimeout); timers = [];
    if (!out) return;
    fadeTo(0, fadeSecs);
    const old = out;
    later(() => { if (!playing || paused || out !== old) silenceVoices(); }, fadeSecs * 1000 + 100);
  }

  function build() {
    c = Sfx.ctx();
    if (out) { const o = out; setTimeout(() => o.master.disconnect(), 3000); }
    out = chain(score.reverb);
    bus = out.input;
    ready = true;
  }

  window.addEventListener('blur', () => { if (playing && !paused) { paused = true; halt(1.2); } });
  window.addEventListener('focus', () => { if (playing && paused) { paused = false; begin(); } });

  // ------------------------------------------------------------ jingles
  // fn(h, t) schedules a boot sound using the instruments above on its own chain.
  function jingle(fn, rv) {
    c = Sfx.ctx();
    const j = chain(rv || { secs: 3.5, decay: 2.2, wet: 0.6, dry: 0.75 });
    j.master.gain.value = 1;
    const h = {
      midi,
      pad: (t, n, o, d) => inst.pad(t, n, o, j.input, d),
      bell: (t, n, o = {}) => inst.bell(t, n, o, j.input),
      air: (t, d, o = {}) => inst.air(t, d, o, j.input),
      thump: (t, o = {}) => inst.thump(t, o, j.input),
      swell: (t, n, o = {}) => inst.swell(t, n, o, j.input),
      chord: (t, n, o = {}) => inst.chord(t, n, o, j.input),
    };
    try { fn(h, c.currentTime + 0.05); } catch (e) { console.warn('jingle failed', e); }
    setTimeout(() => j.master.disconnect(), 9000);
  }

  return {
    jingle,
    setScore(s) {
      const wasPlaying = playing && !paused;
      if (wasPlaying) halt(1.0);
      score = s;
      chordIdx = 0;
      if (ready || playing) {
        build();
        if (wasPlaying) later(begin, 1500);  // after the old score's voices are silenced
      }
    },
    start() {
      if (!enabled || !score) return;
      if (!ready) build();
      if (playing) return;
      playing = true;
      paused = !document.hasFocus();
      if (!paused) begin();
    },
    stop(fadeSecs = 2) {
      if (!playing) return;
      playing = false;
      halt(fadeSecs);
    },
    set enabled(v) {
      enabled = !!v;
      if (!enabled) this.stop(1.5); else this.start();
    },
    get enabled() { return enabled; },
    set level(v) {
      if (!VOLUMES[v]) return;
      level = v;
      if (ready && playing && !paused) fadeTo((score.volume ?? 0.35) * VOLUMES[v], 0.6);
    },
    get level() { return level; },
    LEVELS: Object.keys(VOLUMES),
  };
})();
