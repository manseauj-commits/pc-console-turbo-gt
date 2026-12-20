// Themes: each one sets the menu look (themes.css, keyed on body[data-theme]),
// the menu music score, the boot animation + jingle, and an animated background layer.
// They are homages to the feel of each console era: original art, sound and motion,
// no logos or recorded audio from the consoles themselves.
const Themes = (() => {
  const TITLE = 'PC CONSOLE TURBO GT';
  const TAGLINE = '© JEFF MANSEAU';
  const LOGO = '<span class="logo logo-mark"></span>';
  const CATCH = 'PCゲームを、コンソールのかたちで。';
  const FOOT = `<div class="divider"><span class="line"></span><span class="jp">${CATCH}</span><span class="line"></span></div><div class="sub">${TAGLINE}</div>`;
  const T = s => s.split('').map((ch, i) => `<span style="--i:${i}">${ch === ' ' ? '&nbsp;' : ch}</span>`).join('');

  const LIST = [
    // ------------------------------------------------------------------ default
    {
      id: 'turbo', name: 'Turbo GT', era: 'Default',
      deco: null,
      music: {
        volume: 0.38, chordSecs: 10,
        chords: [[50, 57, 61, 64, 66], [47, 54, 57, 62, 64], [43, 50, 54, 57, 61], [45, 52, 59, 61, 66]],
        pad: { wave: 'sawtooth', cutoff: 750, lfo: 320, gain: 0.045, sub: 0.12 },
        chime: { notes: [74, 76, 78, 81, 83, 86, 88, 90], gain: 0.035, decay: 3 },
        reverb: { secs: 5.5, decay: 2.6, wet: 0.85, dry: 0.3 },
      },
      jingle(h, t) {
        h.swell(t, [33, 45, 52, 57], { rise: 1.0, dur: 2.8, gain: 0.09 });
        [88, 93, 95, 100, 97, 102, 105, 100].forEach((n, i) => h.bell(t + 0.55 + i * 0.055, n, { gain: 0.022, decay: 1.4 }));
        h.chord(t + 1.0, [45, 52, 59, 61, 68, 76], { waves: ['triangle', 'triangle'], gains: [0.07, 0.07], gain: 0.045, decay: 2.6 });
      },
      boot: {
        ms: 2900,
        html: () => `<div class="stage">
          <div class="emblem">${LOGO}</div>
          <div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    // ------------------------------------------------------------------ PlayStation
    {
      id: 'ps1', name: 'PlayStation', era: '1994 · grey era',
      deco: { type: 'shapes', colors: ['224,64,58', '31,168,101', '242,190,36', '47,107,224'], count: 10, size: [12, 28], speed: 0.07, alpha: 0.15 },
      music: {
        volume: 0.36, chordSecs: 9,
        chords: [[57, 64, 67, 71, 72], [53, 60, 64, 67, 69], [48, 55, 59, 64, 67], [55, 62, 64, 67, 71]],
        pad: { wave: 'square', cutoff: 620, lfo: 160, gain: 0.022, detune: [-4, 4], sub: 0.1, attack: 3 },
        arp: { wave: 'triangle', step: 0.75, gain: 0.03, decay: 1.6, octave: 1, density: 0.6, pattern: [0, 2, 4, 3] },
        chime: { notes: [76, 79, 81, 84, 88], wave: 'triangle', gain: 0.02, decay: 2, prob: 0.5 },
        reverb: { secs: 3, decay: 2.4, wet: 0.6, dry: 0.45 },
      },
      // White screen: a low swell climbs while the orange diamond settles, glittering at the top.
      // Cut to black: one deep, wide chord with a soft thump as the 3D emblem stands up.
      jingle(h, t) {
        h.swell(t, [28, 40, 47, 52], { rise: 1.35, dur: 2.0, gain: 0.11, from: 90, to: 3600, q: 8 });
        h.air(t + 0.1, 1.5, { from: 200, to: 4000, gain: 0.03 });
        [100, 103, 98, 101, 96, 99, 94, 97].forEach((n, i) => h.bell(t + 0.7 + i * 0.06, n, { gain: 0.02, decay: 1.2 }));
        h.thump(t + 1.85, { from: 110, to: 42, gain: 0.25, decay: 1.2, sweep: 0.18 });
        h.chord(t + 1.85, [30, 37, 42, 49, 54, 58, 61], { waves: ['triangle', 'sawtooth'], gains: [0.09, 0.025], gain: 0.05, decay: 3.2 });
      },
      boot: {
        ms: 4300,
        html: () => `<div class="white">
            <div class="maker">JEFF MANSEAU</div>
            <svg class="gem" viewBox="0 0 100 100">
              <defs>
                <linearGradient id="ps1Gem" x1="0" x2="1" y1="0" y2="0">
                  <stop offset="0" stop-color="#e4301c"/><stop offset=".3" stop-color="#f4831e"/>
                  <stop offset=".5" stop-color="#ffd420"/><stop offset=".7" stop-color="#f4831e"/><stop offset="1" stop-color="#e4301c"/>
                </linearGradient>
                <linearGradient id="ps1Bolt" x1="0" x2="1" y1="0" y2="1">
                  <stop offset="0" stop-color="#d9221a"/><stop offset=".5" stop-color="#e8481c"/><stop offset="1" stop-color="#b8160f"/>
                </linearGradient>
              </defs>
              <polygon points="50,2 98,50 50,98 2,50" fill="url(#ps1Gem)"/>
              <polygon points="58,17 33,55 48,55 41,83 68,44 53,44 62,17" fill="url(#ps1Bolt)"/>
            </svg>
            <div class="maker-sub">PC CONSOLE<br>TURBO GT</div>
          </div>
          <div class="stage">
            <div class="emblem3d"><span class="g">G</span><span class="t">T</span></div>
            <div class="name">PC Console Turbo GT</div>
            <div class="lic">あなたのパソコンを、ゲーム機に。</div>
            <div class="code">${TAGLINE}</div>
          </div>`,
      },
    },
    {
      id: 'ps2', name: 'PlayStation 2', era: '2000 · black monolith',
      deco: { type: 'particles', color: '110,150,255', count: 70, size: [0.6, 2.2], speed: 0.12, dir: 'up', alpha: 0.55 },
      music: {
        volume: 0.4, chordSecs: 12,
        chords: [[38, 45, 50, 53, 57], [34, 41, 46, 50, 57], [31, 38, 43, 46, 50], [33, 40, 45, 49, 52]],
        pad: { wave: 'sawtooth', cutoff: 480, lfo: 220, gain: 0.04, attack: 6, release: 7, sub: 0.14 },
        air: { type: 'bandpass', from: 250, to: 900, gain: 0.012, q: 1.2 },
        chime: { notes: [86, 89, 93, 96, 98], partials: [[1, 1], [2.76, 0.35], [5.4, 0.12]], gain: 0.022, decay: 4, prob: 0.6, min: 3, max: 8 },
        reverb: { secs: 7, decay: 2.2, wet: 0.95, dry: 0.2 },
      },
      jingle(h, t) {
        h.air(t, 3.2, { type: 'lowpass', from: 60, to: 500, end: 80, gain: 0.08, q: 0.7 });
        h.thump(t + 0.15, { from: 70, to: 30, gain: 0.3, decay: 1.6 });
        [96, 91, 103, 98].forEach((n, i) => h.bell(t + 0.9 + i * 0.28, n, { partials: [[1, 1], [2.76, 0.4], [5.4, 0.15]], gain: 0.03, decay: 2.5 }));
        h.chord(t + 1.5, [26, 33, 38, 45, 50], { wave: 'triangle', gain: 0.06, attack: 0.4, decay: 3.6 });
      },
      boot: {
        ms: 3300,
        html: () => {
          let towers = '';
          for (let i = 0; i < 26; i++) {
            const x = (i * 37) % 100, z = (i * 53) % 100, hgt = 2 + ((i * 29) % 9);
            towers += `<i style="--x:${x};--z:${z};--h:${hgt};--d:${(i % 7) * 0.07}s"></i>`;
          }
          return `<div class="fog"></div><div class="floor">${towers}</div>
            <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`;
        },
      },
    },
    {
      id: 'ps3', name: 'PlayStation 3', era: '2006 · the wave',
      deco: { type: 'wave', color: '255,255,255', alpha: 0.35 },
      music: {
        volume: 0.36, chordSecs: 10,
        chords: [[51, 58, 62, 65, 70], [48, 55, 58, 63, 65], [44, 51, 55, 60, 63], [46, 53, 58, 60, 65]],
        pad: { wave: 'sawtooth', cutoff: 1100, lfo: 350, gain: 0.032, attack: 5, release: 6 },
        arp: { wave: 'triangle', step: 0.32, gain: 0.022, decay: 2.2, octave: 1, density: 0.5, pattern: [0, 1, 2, 3, 4, 3, 2, 1], partials: [[1, 1], [2, 0.2]] },
        reverb: { secs: 6, decay: 2.4, wet: 0.9, dry: 0.3 },
      },
      jingle(h, t) {
        h.pad(t, [51, 58, 63, 67, 70], { wave: 'sawtooth', cutoff: 1400, gain: 0.03, attack: 0.9, release: 1.8 }, 1.2);
        [63, 67, 70, 74, 75, 79, 82, 87].forEach((n, i) => h.bell(t + 0.55 + i * 0.085, n, { wave: 'triangle', gain: 0.03, decay: 2.2 }));
        h.chord(t + 1.35, [39, 51, 58, 62, 67, 74], { gain: 0.04, decay: 2.8, attack: 0.15 });
      },
      boot: {
        ms: 3100,
        html: () => `<svg class="ribbons" viewBox="0 0 1600 900" preserveAspectRatio="none">
            <path class="r1" d="M-100 520 C 300 380, 600 640, 900 500 S 1500 380, 1800 520"/>
            <path class="r2" d="M-100 560 C 300 450, 650 680, 950 540 S 1500 430, 1800 560"/>
            <path class="r3" d="M-100 600 C 350 500, 700 700, 1000 580 S 1500 480, 1800 600"/></svg>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    {
      id: 'ps4', name: 'PlayStation 4', era: '2013 · deep blue',
      deco: { type: 'particles', color: '150,200,255', count: 45, size: [1, 3.2], speed: 0.08, dir: 'drift', alpha: 0.5, glow: true },
      music: {
        volume: 0.38, chordSecs: 9,
        chords: [[53, 60, 64, 67, 69], [50, 57, 60, 64, 65], [46, 53, 57, 60, 62], [48, 55, 57, 62, 64]],
        pad: { wave: 'triangle', cutoff: 1500, lfo: 300, gain: 0.03, attack: 3.5, sub: 0.08 },
        arp: { partials: [[1, 1], [2, 0.4], [3, 0.15]], wave: 'sine', step: 0.6, gain: 0.04, decay: 2.4, octave: 1, density: 0.55, pattern: [0, 2, 4, 1, 3] },
        reverb: { secs: 5, decay: 2.5, wet: 0.75, dry: 0.4 },
      },
      jingle(h, t) {
        h.air(t, 2.2, { from: 400, to: 2500, gain: 0.02 });
        [67, 71, 74, 79].forEach((n, i) => h.bell(t + 0.3 + i * 0.2, n, { partials: [[1, 1], [2, 0.4], [3, 0.15]], gain: 0.05, decay: 2.6 }));
        h.chord(t + 1.2, [43, 55, 62, 67, 71, 74], { gain: 0.04, decay: 3, attack: 0.08 });
      },
      boot: {
        ms: 3000,
        html: () => `<div class="streaks"><i></i><i></i><i></i><i></i><i></i></div>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    {
      id: 'ps5', name: 'PlayStation 5', era: '2020 · white & black',
      deco: { type: 'particles', color: '255,255,255', count: 35, size: [0.8, 2.4], speed: 0.05, dir: 'drift', alpha: 0.4, glow: true },
      music: {
        volume: 0.36, chordSecs: 11,
        chords: [[52, 59, 63, 66, 68], [49, 56, 59, 63, 64], [45, 52, 56, 59, 63], [47, 54, 56, 59, 63]],
        pad: { wave: 'triangle', cutoff: 2000, lfo: 500, gain: 0.03, attack: 5, release: 6, sub: 0.06 },
        air: { type: 'highpass', from: 3000, to: 6000, gain: 0.006 },
        chime: { notes: [83, 87, 90, 92, 95, 99], partials: [[1, 1], [3.01, 0.2]], gain: 0.03, decay: 4, prob: 0.75 },
        reverb: { secs: 7, decay: 2.2, wet: 0.95, dry: 0.25 },
      },
      jingle(h, t) {
        h.air(t, 1.8, { type: 'highpass', from: 1500, to: 7000, end: 3000, gain: 0.05 });
        h.thump(t + 0.9, { from: 90, to: 45, gain: 0.12, decay: 1.2 });
        [91, 95, 98, 103].forEach((n, i) => h.bell(t + 0.9 + i * 0.04, n, { gain: 0.025, decay: 2.4 }));
        h.chord(t + 0.95, [40, 52, 59, 64, 68, 71, 76], { gain: 0.035, decay: 3.2, attack: 0.05 });
      },
      boot: {
        ms: 3200,
        html: () => `<div class="flash"></div><div class="motes">${'<i></i>'.repeat(18)}</div>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    // ------------------------------------------------------------------ Xbox
    {
      id: 'xbox', name: 'Xbox', era: '2001 · green core',
      deco: { type: 'goo', color: '90,210,40', alpha: 0.22 },
      music: {
        volume: 0.4, chordSecs: 8,
        chords: [[40, 47, 52, 55, 59], [36, 43, 48, 52, 54], [33, 40, 45, 48, 52], [35, 42, 47, 49, 52]],
        pad: { wave: 'sawtooth', cutoff: 460, q: 3, lfo: 220, gain: 0.04, attack: 2.5, sub: 0.12 },
        pulse: { bpm: 70, gain: 0.1, decay: 0.6 },
        chime: { notes: [76, 79, 83, 86], partials: [[1, 1], [2.4, 0.5], [3.9, 0.25]], gain: 0.02, decay: 1.6, prob: 0.55, min: 2.5, max: 6 },
        air: { type: 'lowpass', from: 80, to: 260, gain: 0.02, q: 0.5 },
        reverb: { secs: 4, decay: 2.8, wet: 0.7, dry: 0.4 },
      },
      jingle(h, t) {
        h.thump(t, { from: 90, to: 30, gain: 0.35, decay: 1.2 });
        h.thump(t + 0.42, { from: 90, to: 30, gain: 0.3, decay: 1.2 });
        h.air(t, 2.4, { type: 'lowpass', from: 60, to: 600, gain: 0.07 });
        h.swell(t + 0.3, [28, 35, 40], { rise: 0.9, dur: 2.4, gain: 0.12, from: 80, to: 1800, q: 10 });
        h.bell(t + 1.05, 76, { partials: [[1, 1], [2.4, 0.6], [3.9, 0.35], [5.1, 0.2]], gain: 0.06, decay: 2.2, pan: 0 });
        h.chord(t + 1.1, [40, 47, 52, 59, 64], { waves: ['sawtooth'], gains: [0.03], wave: 'triangle', gain: 0.04, decay: 2.4 });
      },
      boot: {
        ms: 3200,
        html: () => `<div class="core"><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="orb"></div></div>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    {
      id: 'x360', name: 'Xbox 360', era: '2005 · bright blades',
      deco: { type: 'particles', color: '120,200,60', count: 30, size: [1, 2.6], speed: 0.06, dir: 'drift', alpha: 0.35 },
      music: {
        volume: 0.34, chordSecs: 8,
        chords: [[48, 55, 59, 62, 64], [45, 52, 55, 60, 64], [41, 48, 52, 55, 57], [43, 50, 55, 57, 62]],
        pad: { wave: 'triangle', cutoff: 1800, lfo: 400, gain: 0.03, attack: 2.5, sub: 0.06 },
        arp: { wave: 'sine', partials: [[1, 1], [2, 0.3], [4, 0.08]], step: 0.25, gain: 0.025, decay: 1.2, octave: 2, density: 0.7, pattern: [0, 1, 2, 3, 4, 3, 2, 1] },
        reverb: { secs: 3.5, decay: 2.5, wet: 0.6, dry: 0.5 },
      },
      jingle(h, t) {
        h.air(t, 1.2, { from: 800, to: 5000, gain: 0.03 });
        [72, 76, 79, 84, 88, 91].forEach((n, i) => h.bell(t + 0.15 + i * 0.07, n, { partials: [[1, 1], [2, 0.3]], gain: 0.035, decay: 1.4 }));
        h.chord(t + 0.6, [48, 60, 64, 67, 72, 76], { gain: 0.04, decay: 2.4 });
      },
      boot: {
        ms: 2900,
        html: () => `<div class="ring"></div><div class="ring r2"></div>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    {
      id: 'xone', name: 'Xbox One', era: '2013 · tiles',
      deco: null,
      music: {
        volume: 0.34, chordSecs: 10,
        chords: [[50, 57, 61, 64, 66], [47, 54, 57, 62, 64], [43, 50, 54, 59, 62], [45, 52, 57, 59, 64]],
        pad: { wave: 'triangle', cutoff: 1000, lfo: 250, gain: 0.03, attack: 4, sub: 0.08 },
        chime: { notes: [74, 78, 81, 85, 86], gain: 0.03, decay: 4, prob: 0.6, min: 3, max: 7 },
        air: { type: 'bandpass', from: 500, to: 1500, gain: 0.004 },
        reverb: { secs: 6, decay: 2.3, wet: 0.8, dry: 0.35 },
      },
      jingle(h, t) {
        h.swell(t, [33, 40, 45], { rise: 1.2, dur: 2.6, gain: 0.08, from: 100, to: 1500, wave: 'triangle' });
        h.air(t + 0.2, 1.4, { from: 300, to: 2400, gain: 0.03 });
        h.chord(t + 1.2, [45, 57, 64, 69, 73, 76], { gain: 0.04, decay: 2.8, attack: 0.03 });
      },
      boot: {
        ms: 2900,
        html: () => `<div class="beam"></div>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
    {
      id: 'series', name: 'Xbox Series X|S', era: '2020 · velocity',
      deco: { type: 'particles', color: '150,240,40', count: 24, size: [0.8, 2], speed: 0.05, dir: 'up', alpha: 0.3 },
      music: {
        volume: 0.4, chordSecs: 10,
        chords: [[48, 55, 58, 62, 63], [44, 51, 55, 60, 63], [39, 46, 51, 55, 58], [46, 53, 58, 60, 65]],
        pad: { wave: 'sawtooth', cutoff: 700, lfo: 300, gain: 0.035, attack: 4, release: 6, sub: 0.15 },
        pulse: { bpm: 60, gain: 0.07, decay: 1.1 },
        chime: { notes: [75, 79, 82, 84, 87], gain: 0.025, decay: 3.5, prob: 0.6 },
        reverb: { secs: 6, decay: 2.4, wet: 0.85, dry: 0.3 },
      },
      jingle(h, t) {
        h.thump(t, { from: 70, to: 28, gain: 0.38, decay: 1.8 });
        h.air(t, 2.3, { type: 'lowpass', from: 80, to: 1600, end: 200, gain: 0.08 });
        h.swell(t + 0.2, [24, 36, 43], { rise: 1.1, dur: 2.6, gain: 0.1, from: 70, to: 2200 });
        h.chord(t + 1.3, [36, 43, 48, 55, 60, 63, 67], { gain: 0.04, decay: 2.8, attack: 0.04 });
        [84, 91].forEach((n, i) => h.bell(t + 1.32 + i * 0.06, n, { gain: 0.03, decay: 2 }));
      },
      boot: {
        ms: 3000,
        html: () => `<div class="bloom"></div><div class="rays"></div>
          <div class="stage">${LOGO}<div class="word">${TITLE}</div>${FOOT}</div>`,
      },
    },
  ];
  const BY_ID = Object.fromEntries(LIST.map(t => [t.id, t]));

  // ------------------------------------------------------------ animated background layer
  const Deco = (() => {
    const cv = document.getElementById('deco');
    const ctx = cv.getContext('2d');
    let cfg = null, parts = [], raf = null, last = 0, phase = 0, W = 0, H = 0;

    function resize() {
      W = cv.width = Math.round(innerWidth / 2);   // half resolution: soft and cheap
      H = cv.height = Math.round(innerHeight / 2);
    }
    function seed() {
      parts = [];
      if (!cfg) return;
      const n = cfg.type === 'goo' ? 5 : (cfg.count || 0);
      cfg = Object.assign({ speed: 0.1, size: [1, 2], alpha: 0.4 }, cfg);
      for (let i = 0; i < n; i++) {
        parts.push({
          x: Math.random() * W, y: Math.random() * H,
          r: cfg.type === 'goo' ? H * (0.25 + Math.random() * 0.25) : cfg.size[0] + Math.random() * (cfg.size[1] - cfg.size[0]),
          vx: (Math.random() - 0.5) * cfg.speed * (cfg.type === 'goo' ? 3 : 1),
          vy: cfg.dir === 'up' ? -(0.3 + Math.random()) * cfg.speed * 2 : (Math.random() - 0.5) * cfg.speed,
          tw: Math.random() * Math.PI * 2,
          kind: i % 4, rot: Math.random() * Math.PI * 2, spin: (Math.random() - 0.5) * 0.004,
        });
      }
    }
    function frame(ts) {
      raf = requestAnimationFrame(frame);
      if (ts - last < 33) return;  // ~30 fps is plenty for ambience
      const dt = Math.min(ts - last, 100) / 16.7;
      last = ts;
      ctx.clearRect(0, 0, W, H);
      if (!cfg) return;
      const col = cfg.color;
      if (cfg.type === 'wave') {
        phase += 0.004 * dt;
        for (let k = 0; k < 4; k++) {
          ctx.beginPath();
          for (let x = 0; x <= W; x += 8) {
            const y = H * 0.62 + Math.sin(x / W * 4 + phase * (1 + k * 0.3) + k) * H * (0.06 + k * 0.015)
              + Math.sin(x / W * 9 - phase * 1.7 + k * 2) * H * 0.012;
            x ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
          }
          ctx.strokeStyle = `rgba(${col},${cfg.alpha * (0.35 + k * 0.15)})`;
          ctx.lineWidth = 1 + k * 0.6;
          ctx.shadowColor = `rgba(${col},0.8)`; ctx.shadowBlur = 8;
          ctx.stroke();
        }
        ctx.shadowBlur = 0;
        return;
      }
      for (const p of parts) {
        p.x += p.vx * dt; p.y += p.vy * dt; p.tw += 0.03 * dt;
        if (p.y < -p.r) p.y = H + p.r; if (p.y > H + p.r) p.y = -p.r;
        if (p.x < -p.r) p.x = W + p.r; if (p.x > W + p.r) p.x = -p.r;
        if (cfg.type === 'shapes') {
          // outlined geometric shapes in the theme's colours, drifting and turning slowly
          p.rot += p.spin * dt;
          const a = cfg.alpha * (0.7 + 0.3 * Math.sin(p.tw * 0.5)), r = p.r;
          ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot);
          ctx.strokeStyle = `rgba(${cfg.colors[p.kind % cfg.colors.length]},${a})`;
          ctx.lineWidth = Math.max(2, r * 0.16); ctx.lineCap = ctx.lineJoin = 'round';
          ctx.beginPath();
          if (p.kind === 0) ctx.arc(0, 0, r, 0, Math.PI * 2);
          else if (p.kind === 1) { ctx.moveTo(0, -r); ctx.lineTo(r * 0.87, r * 0.5); ctx.lineTo(-r * 0.87, r * 0.5); ctx.closePath(); }
          else if (p.kind === 2) ctx.rect(-r * 0.78, -r * 0.78, r * 1.56, r * 1.56);
          else { ctx.moveTo(-r * 0.8, -r * 0.8); ctx.lineTo(r * 0.8, r * 0.8); ctx.moveTo(r * 0.8, -r * 0.8); ctx.lineTo(-r * 0.8, r * 0.8); }
          ctx.stroke(); ctx.restore();
        } else if (cfg.type === 'goo') {
          const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
          g.addColorStop(0, `rgba(${col},${cfg.alpha * (0.7 + 0.3 * Math.sin(p.tw))})`);
          g.addColorStop(1, `rgba(${col},0)`);
          ctx.fillStyle = g;
          ctx.fillRect(p.x - p.r, p.y - p.r, p.r * 2, p.r * 2);
        } else {
          const a = cfg.alpha * (0.55 + 0.45 * Math.sin(p.tw));
          if (cfg.glow) { ctx.shadowColor = `rgba(${col},${a})`; ctx.shadowBlur = p.r * 4; }
          ctx.fillStyle = `rgba(${col},${a})`;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.fill();
        }
      }
      ctx.shadowBlur = 0;
    }
    function run() { if (!raf && cfg && document.hasFocus()) { last = 0; raf = requestAnimationFrame(frame); } }
    function halt() { if (raf) cancelAnimationFrame(raf); raf = null; }
    // No animation while a game has focus: keep the GPU for the game.
    addEventListener('blur', halt);
    addEventListener('focus', run);
    addEventListener('resize', () => { resize(); seed(); });
    resize();
    return {
      set(c) {
        cfg = c; halt(); ctx.clearRect(0, 0, W, H); seed();
        cv.style.opacity = c ? 1 : 0;
        run();
      },
    };
  })();

  // ------------------------------------------------------------ public
  let current = 'turbo';
  function apply(id) {
    const t = BY_ID[id] || BY_ID.turbo;
    current = t.id;
    document.body.dataset.theme = t.id;
    Music.setScore(t.music);
    Deco.set(t.deco);
    return t;
  }

  // Plays the active theme's boot animation + jingle. Returns { done: Promise, skip() }.
  function boot() {
    const t = BY_ID[current];
    const el = document.getElementById('boot');
    el.className = `boot-${t.id}`;
    el.innerHTML = t.boot.html();
    el.hidden = false;
    let skip;
    const done = new Promise(resolve => {
      const timers = [];
      const finish = () => {
        timers.forEach(clearTimeout);
        skip = () => {};
        el.classList.add('dim');
        setTimeout(() => { el.classList.add('out'); resolve(); }, 350);
        setTimeout(() => { el.hidden = true; el.className = ''; el.innerHTML = ''; }, 900);
      };
      skip = finish;
      timers.push(setTimeout(() => Music.jingle(t.jingle), 120));
      timers.push(setTimeout(finish, t.boot.ms));
    });
    return { done, skip: () => skip() };
  }

  return { LIST, apply, boot, get current() { return current; }, TITLE, TAGLINE };
})();
