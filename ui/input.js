// Unified input: gamepad + keyboard -> logical actions with console-style key repeat.
// Actions: up down left right a b x y lb rb lt rt menu
const Input = (() => {
  const listeners = [];
  const DIRS = new Set(['up', 'down', 'left', 'right']);
  const REPEAT_DELAY = 380, REPEAT_RATE = 95, DEADZONE = 0.5;

  let device = 'keyboard';           // 'keyboard' | 'xbox' | 'ps'
  const held = {};                   // action -> { next: timestamp }
  let connected = false;
  let onDevice = () => {};

  function emit(action) {
    listeners.forEach(fn => fn(action, device));
  }

  function setDevice(d) {
    if (d !== device) { device = d; onDevice(d); }
  }

  // ------------------------------------------------------------ keyboard
  const KEYMAP = {
    ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
    Enter: 'a', ' ': 'a', Escape: 'b', Backspace: 'b',
    x: 'x', X: 'x', y: 'y', Y: 'y', f: 'y', F: 'y',
    q: 'lb', Q: 'lb', PageUp: 'lb', e: 'rb', E: 'rb', PageDown: 'rb',
    z: 'lt', Z: 'lt', c: 'rt', C: 'rt',
    Tab: 'menu', m: 'menu', M: 'menu', F1: 'menu',
  };
  const TEXT_KEYS = new Set(['ArrowUp', 'ArrowDown', 'Enter', 'Escape', 'Tab']);
  window.addEventListener('keydown', ev => {
    // While typing in a text field, only navigation keys act as buttons.
    if (ev.target && ev.target.tagName === 'INPUT' && !TEXT_KEYS.has(ev.key)) return;
    const action = KEYMAP[ev.key];
    if (!action) return;
    ev.preventDefault();
    setDevice('keyboard');
    emit(action);
  });

  // ------------------------------------------------------------ gamepad
  function padKind(pad) {
    return /054c|dualsense|dualshock|wireless controller|playstation/i.test(pad.id) ? 'ps' : 'xbox';
  }

  function readPads() {
    const state = {};
    let any = false;
    for (const pad of navigator.getGamepads ? navigator.getGamepads() : []) {
      if (!pad || !pad.connected) continue;
      any = true;
      const b = i => !!(pad.buttons[i] && pad.buttons[i].pressed);
      const t = i => !!(pad.buttons[i] && (pad.buttons[i].value > 0.5 || pad.buttons[i].pressed));  // analog triggers
      const ax = pad.axes[0] || 0, ay = pad.axes[1] || 0;
      const s = {
        a: b(0), b: b(1), x: b(2), y: b(3), lb: b(4), rb: b(5), lt: t(6), rt: t(7),
        menu: b(9) || b(8),
        up: b(12) || ay < -DEADZONE, down: b(13) || ay > DEADZONE,
        left: b(14) || ax < -DEADZONE, right: b(15) || ax > DEADZONE,
      };
      let active = false;
      for (const k in s) if (s[k]) { state[k] = true; active = true; }
      if (active) setDevice(padKind(pad));
    }
    if (any !== connected) { connected = any; document.body.classList.toggle('pad-connected', any); }
    return state;
  }

  let swallow = true;  // ignore buttons already down at startup / when focus returns

  function loop(now) {
    // While a game is in front, the launcher must not react to the controller.
    if (!document.hasFocus()) {
      swallow = true;
      requestAnimationFrame(loop);
      return;
    }
    const state = readPads();
    for (const action of ['up', 'down', 'left', 'right', 'a', 'b', 'x', 'y', 'lb', 'rb', 'lt', 'rt', 'menu']) {
      if (swallow) {
        if (state[action]) held[action] = { next: Infinity }; else delete held[action];
        continue;
      }
      if (state[action]) {
        if (!held[action]) {
          held[action] = { next: now + REPEAT_DELAY };
          emit(action);
        } else if (DIRS.has(action) && now >= held[action].next) {
          held[action].next = now + REPEAT_RATE;
          emit(action);
        }
      } else {
        delete held[action];
      }
    }
    swallow = false;
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);

  window.addEventListener('gamepadconnected', ev => {
    setDevice(padKind(ev.gamepad));
    document.body.classList.add('pad-connected');
  });

  window.addEventListener('blur', () => { swallow = true; });

  return {
    on(fn) { listeners.push(fn); },
    onDeviceChange(fn) { onDevice = fn; },
    get device() { return device; },
    setDevice,
  };
})();
