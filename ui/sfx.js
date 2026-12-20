// Tiny synthesized UI sounds: no audio files needed.
const Sfx = (() => {
  let ctx = null;
  let enabled = true;

  function ac() {
    if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (ctx.state === 'suspended') ctx.resume();
    return ctx;
  }

  function tone(freq, { at = 0, dur = 0.06, type = 'sine', gain = 0.05, slide = 0 } = {}) {
    const c = ac();
    const t = c.currentTime + at;
    const o = c.createOscillator();
    const g = c.createGain();
    o.type = type;
    o.frequency.setValueAtTime(freq, t);
    if (slide) o.frequency.exponentialRampToValueAtTime(freq * slide, t + dur);
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(gain, t + 0.006);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(c.destination);
    o.start(t);
    o.stop(t + dur + 0.02);
  }

  const sounds = {
    move:   () => tone(1320, { dur: 0.035, gain: 0.025, type: 'triangle' }),
    tab:    () => { tone(660, { dur: 0.05, gain: 0.03 }); tone(990, { at: 0.04, dur: 0.06, gain: 0.03 }); },
    select: () => { tone(880, { dur: 0.06, gain: 0.045 }); tone(1320, { at: 0.05, dur: 0.09, gain: 0.04 }); },
    back:   () => tone(700, { dur: 0.09, gain: 0.04, slide: 0.6 }),
    open:   () => tone(520, { dur: 0.12, gain: 0.04, slide: 1.6 }),
    error:  () => { tone(220, { dur: 0.12, gain: 0.05, type: 'square' }); tone(180, { at: 0.1, dur: 0.16, gain: 0.04, type: 'square' }); },
    launch: () => {
      [523.25, 659.25, 783.99, 1046.5].forEach((f, i) => tone(f, { at: i * 0.07, dur: 0.5, gain: 0.035 }));
      tone(130.8, { dur: 0.9, gain: 0.05, type: 'triangle' });
    },
  };

  return {
    ctx: ac,
    play(name) {
      if (!enabled || !sounds[name]) return;
      try { sounds[name](); } catch (e) { /* audio not available */ }
    },
    set enabled(v) { enabled = !!v; },
    get enabled() { return enabled; },
  };
})();
