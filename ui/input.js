// Unified input: gamepad + keyboard -> logical actions with console-style key repeat.
// Actions: up down left right a b x y lb rb lt rt menu view
const Input = (() => {
  const listeners = [];
  const DIRS = new Set(['up', 'down', 'left', 'right']);
  const REPEAT_DELAY = 380, REPEAT_RATE = 95, DEADZONE = 0.5;

  let device = 'keyboard';           // 'keyboard' | 'xbox' | 'ps': which button prompts to show
  let model = 'keyboard';            // the exact kind of controller, for the icon in the top bar
  const held = {};                   // action -> { next: timestamp }
  let connected = false;
  let onDevice = () => {};
  // true while a held direction is auto-repeating: the UI skips its entrance animations then,
  // so each step shows at once instead of restarting an animation that never gets to finish
  let repeating = false;
  function setRepeating(on) {
    if (on !== repeating) { repeating = on; document.body.classList.toggle('repeating', on); }
  }

  function emit(action) {
    listeners.forEach(fn => fn(action, device));
  }

  function setDevice(d, m) {
    m = m || (d === 'keyboard' ? 'keyboard' : d === 'ps' ? 'ps5' : 'xbox');
    if (d !== device || m !== model) { device = d; model = m; onDevice(d, m); }
  }

  // ------------------------------------------------------------ keyboard
  const KEYMAP = {
    ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
    Enter: 'a', ' ': 'a', Escape: 'b', Backspace: 'b',
    x: 'x', X: 'x', y: 'y', Y: 'y', f: 'y', F: 'y',
    q: 'lb', Q: 'lb', PageUp: 'lb', e: 'rb', E: 'rb', PageDown: 'rb',
    z: 'lt', Z: 'lt', c: 'rt', C: 'rt',
    Tab: 'menu', m: 'menu', M: 'menu', F1: 'menu',
    p: 'view', P: 'view',
  };
  const TEXT_KEYS = new Set(['ArrowUp', 'ArrowDown', 'Enter', 'Escape', 'Tab']);
  window.addEventListener('keydown', ev => {
    // While typing in a text field, only navigation keys act as buttons.
    if (ev.target && ev.target.tagName === 'INPUT' && !TEXT_KEYS.has(ev.key)) return;
    const action = KEYMAP[ev.key];
    if (!action) return;
    ev.preventDefault();
    setDevice('keyboard');
    setRepeating(ev.repeat && DIRS.has(action));
    emit(action);
  });
  window.addEventListener('keyup', ev => { if (DIRS.has(KEYMAP[ev.key])) setRepeating(false); });

  // ------------------------------------------------------------ gamepad
  // What a pad is, from the id the browser reports: "Name (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)".
  // Pads that go through XInput (Xbox pads, and most others in their XInput mode, an 8BitDo in X mode
  // included) all report as an Xbox 360 controller with no vendor, so they can only show as Xbox.
  const MODELS = [
    // [model, prompts, test]
    ['ps5', 'ps', id => /dualsense|054c.*(0ce6|0df2)/i.test(id)],
    ['ps4', 'ps', id => /dualshock 4|054c.*(05c4|09cc|0ba0)|^wireless controller/i.test(id)],
    ['ps3', 'ps', id => /playstation\(r\)3|dualshock 3|054c.*0268/i.test(id)],
    ['ps5', 'ps', id => /054c|playstation|dualshock/i.test(id)],
    ['8bitdo', 'xbox', id => /8bitdo|sn30|sf30|2dc8/i.test(id)],
    ['joycon', 'xbox', id => /joy-?con|057e.*(2006|2007|200e)/i.test(id)],
    ['switch', 'xbox', id => /pro controller|057e/i.test(id)],
    ['steam', 'xbox', id => /steam|28de/i.test(id)],
    ['xbox', 'xbox', id => /xbox|xinput|045e/i.test(id)],
  ];
  const kindCache = {};
  function padKind(pad) {
    if (!kindCache[pad.id]) {
      const hit = MODELS.find(([, , test]) => test(pad.id));
      kindCache[pad.id] = hit ? { prompts: hit[1], model: hit[0] } : { prompts: 'xbox', model: 'generic' };
    }
    return kindCache[pad.id];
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
        menu: b(9), view: b(8),  // Menu/Options/+ and View/Share/Create/−
        up: b(12) || ay < -DEADZONE, down: b(13) || ay > DEADZONE,
        left: b(14) || ax < -DEADZONE, right: b(15) || ax > DEADZONE,
      };
      let active = false;
      for (const k in s) if (s[k]) { state[k] = true; active = true; }
      if (active) { const k = padKind(pad); setDevice(k.prompts, k.model); }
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
    for (const action of ['up', 'down', 'left', 'right', 'a', 'b', 'x', 'y', 'lb', 'rb', 'lt', 'rt', 'menu', 'view']) {
      if (swallow) {
        if (state[action]) held[action] = { next: Infinity }; else delete held[action];
        continue;
      }
      if (state[action]) {
        if (!held[action]) {
          held[action] = { next: now + REPEAT_DELAY };
          if (DIRS.has(action)) setRepeating(false);
          emit(action);
        } else if (DIRS.has(action) && now >= held[action].next) {
          held[action].next = now + REPEAT_RATE;
          setRepeating(true);
          emit(action);
        }
      } else {
        if (held[action] && DIRS.has(action)) setRepeating(false);
        delete held[action];
      }
    }
    swallow = false;
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);

  window.addEventListener('gamepadconnected', ev => {
    const k = padKind(ev.gamepad); setDevice(k.prompts, k.model);
    document.body.classList.add('pad-connected');
  });

  window.addEventListener('blur', () => { swallow = true; setRepeating(false); });

  return {
    on(fn) { listeners.push(fn); },
    onDeviceChange(fn) { onDevice = fn; },
    get device() { return device; },
    get model() { return model; },
    get repeating() { return repeating; },
    setDevice,
  };
})();
