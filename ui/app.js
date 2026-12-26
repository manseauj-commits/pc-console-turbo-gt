// PC Console Turbo GT UI
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const SOURCES = { steam: 'Steam', epic: 'Epic', gog: 'GOG', xbox: 'Xbox', custom: 'PC', local: 'Installer' };

const S = {
  games: [],
  byId: {},
  settings: { sounds: true },
  view: 'home',
  home: { index: 0, items: [], zone: 'row', genre: 'all', genres: [] },
  lib: { zone: 'grid', index: 0, filterIndex: 0, f: {}, items: [], buttons: [] },
  own: { state: 'idle', games: [], items: [], store: 'all', zone: 'list', index: 0, installing: 0 },
  det: { game: null, index: 0, info: null, moving: null, progress: null },  // a game's details page
  sizes: {},  // size on disk by game id, as measured this session
  modal: null,          // { items, index, onBack }
  launching: null,      // { id, at }
};

// ================================================================= API bridge
let api = null;
function whenApi() {
  return new Promise(resolve => {
    if (window.pywebview && window.pywebview.api) return resolve(window.pywebview.api);
    window.addEventListener('pywebviewready', () => resolve(window.pywebview.api), { once: true });
    // Opened in a normal browser for UI work: fall back to demo data.
    setTimeout(() => { if (!window.pywebview) resolve(DemoApi); }, 1500);
  });
}

const DemoApi = {
  async get_library() {
    const names = ['Starfall Odyssey', 'Neon Drift', 'Hollow Keep', 'Tiny Garden', 'Rogue Tide', 'Iron Valley', 'Skyline Rally', 'Mossy Caverns', 'Last Light', 'Paper Planes'];
    const src = ['steam', 'epic', 'gog', 'custom'];
    return { settings: { sounds: true }, games: names.map((n, i) => ({ id: 'demo:' + i, name: n, source: src[i % 4], art: {}, last_played: i < 3 ? Date.now() / 1000 - i * 90000 : 0, playtime: i * 4000, favorite: i === 2 })) };
  },
  async launch() { return { ok: true }; },
  async set_favorite() { return true; }, async game_details() { return null; }, async open_game_folder() { return true; }, async move_open_store() { return true; }, async move_pick() { return null; }, async move_start() { return { ok: false, error: 'Demo' }; }, async sgdb_status() { return { has_key: false }; }, async set_sgdb_key() { return { ok: false, error: 'Demo' }; }, async open_sgdb() { return true; }, async steam_account() { return { linked: true, name: 'Player', avatar: '', has_key: false }; }, async steam_friends() { return { ok: true, live: false, friends: [] }; }, async steam_open() { return true; }, async set_steam_key() { return { ok: false, error: 'Demo' }; }, async steam_share_list() { return { games: [] }; }, async set_steam_share() { return { ok: true, shared: [] }; }, async fix_search() { return { current: null, results: [] }; }, async fix_game() { return true; }, async hide_game() { return true; }, async unhide_all() { return true; },
  async set_setting() { return true; }, async power(a) { toast(`(demo) ${a}`); return true; },
  async list_displays() { return [{ device: 'd1', name: 'Demo display', width: 1920, height: 1080, primary: true, current: true }]; },
  async move_to_display() { return true; },
  async find_games() { return [{ name: 'Demo Game', exe: 'C:\\Games\\Demo\\demo.exe', rel: 'Demo\\demo.exe' }]; },
  async scan_folder() { return null; }, async browse_game() { return null; },
  async add_games(e) { return e.length; }, async remove_custom() { return true; }, async set_difficulty() { return true; }, async set_elevated() { return { ok: true }; },
  async get_owned() { return { ok: true, games: ['Cloud Harbor', 'Glass Moon', 'Rust Orchard'].map((n, i) => ({ id: 'own:' + i, name: n, portrait: null, wide: null, stores: [{ source: ['steam', 'epic', 'gog'][i], install: '' }] })) }; },
  async install_owned() { return true; },
  async get_stores() { return [{ id: 'steam', name: 'Steam', installed: true, on: true, scanned: true, owned: true, games: 6 }, { id: 'battlenet', name: 'Battle.net', installed: true, on: true, scanned: false, owned: false, games: 0 }, { id: 'ea', name: 'EA app', installed: false, on: true, scanned: false, owned: false, games: 0 }]; },
  async set_store() { return true; }, async switcher_info() { return { available: false }; }, async open_store() { return true; }, async set_launch_args(id, t) { return { ok: true, args: t.trim() }; },
  async get_drives() { return [{ letter: 'C', label: 'System', kind: 'nvme', total: 1e12, free: 1.9e11 }, { letter: 'E', label: 'Games', kind: 'hdd', total: 4e12, free: 2.9e12 }]; }, async get_installer_folders() { return []; }, async uninstall_info() { return null; }, async uninstall_game() { return true; }, async is_installed() { return true; }, async open_settings_apps() { return true; }, async add_installer_folder() { return null; }, async remove_installer_folder() { return true; },
};

// Python pushes events here: art downloads, game start/exit.
window.launcherEvent = (type, data) => {
  if (type === 'art') {
    const g = S.byId[data.id];
    if (!g) return;
    g.art = data.art;
    document.querySelectorAll(`.tile[data-id="${CSS.escape(g.id)}"]`).forEach(el => paintTile(el, g));
    if (currentGame() === g) showGame(g, true);
  } else if (type === 'game-size') {
    S.sizes[data.id] = data.size;  // kept, in case it lands before the details do
    if (S.det.info && S.det.info.id === data.id) { S.det.info.size = data.size; paintDetailsPanel(); }
  } else if (type === 'move-progress') {
    S.det.progress = data;
    if (S.modal && S.modal.moving === data.id) $('#modal-text').textContent = moveProgressText(data);
  } else if (type === 'move-done') {
    moveDone(data);
  } else if (type === 'fix-done') {
    const g = S.byId[data.id];
    if (!g) return;
    g.art = data.art; g.meta = data.meta;
    document.querySelectorAll(`.tile[data-id="${CSS.escape(g.id)}"]`).forEach(el => paintTile(el, g));
    if (currentGame() === g) showGame(g, true);
    const got = [data.art.portrait && 'box art', data.meta.description && 'details'].filter(Boolean);
    toast(got.length ? `${g.name}: ${got.join(' and ')} updated` : `Nothing found for ${g.name}. Try another match.`);
  } else if (type === 'meta') {
    const g = S.byId[data.id];
    if (!g) return;
    g.meta = data.meta;
    if (currentGame() === g) showGame(g, true);
  } else if (type === 'owned-meta') {
    const g = S.own.games.find(x => x.id === data.id);
    if (!g) return;
    g.meta = data.meta;
    if (data.portrait) g.portrait = data.portrait;
    const row = document.querySelector(`.own-row[data-id="${CSS.escape(g.id)}"]`);
    if (row) paintOwnRow(row, g);
  } else if (type === 'game-started') {
    setTimeout(() => refreshSteam(true), 20000);  // Steam takes a few seconds to report it
    if (S.launching && S.launching.id === data.id) launchState('playing');
  } else if (type === 'game-status') {
    if (S.launching && S.launching.id === data.id) launchState(data.status);
  } else if (type === 'game-failed') {
    const g = S.byId[data.id];
    if (S.launching && S.launching.id === data.id) hideLaunching();
    toast(`${g ? g.name : 'The game'} didn't open`);
  } else if (type === 'switcher-done') {
    if (S.onSwitched) S.onSwitched(data);  // starting up: the launcher is waiting for it
    else switchResult(data);
  } else if (type === 'game-exited') {
    setTimeout(() => refreshSteam(true), 3000);
    Object.assign(S.byId[data.id] || {}, data.game);
    const g = S.byId[data.id];
    const done = () => {
      hideLaunching(true);
      const session = g ? data.game.playtime - (g._ptBefore || 0) : 0;
      if (session > 60) toast(`${g.name}: played ${fmtDuration(session)}`);
    };
    if (S.launching && S.launching.id === data.id) {
      // long enough to read, however quickly the game went away; Home is drawn underneath meanwhile
      const current = S.launching;
      if (current.state !== 'returning') launchState('returning');
      setTimeout(() => { if (S.launching === current) done(); }, Math.max(0, current.since + 1500 - Date.now()));
    } else if (!S.launching) done();
    S.home.index = 0;
    renderHome();
    if (S.view === 'library') renderLibrary(true);
  }
};

// ================================================================= formatting
function fmtDuration(sec) {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
  if (h) return m ? `${h}h ${m}m` : `${h}h`;
  return `${Math.max(m, 1)}m`;
}
function fmtBytes(n) {
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  while (n >= 995 && i < u.length - 1) { n /= 1000; i++; }
  return `${n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1).replace(/\.0$/, '')} ${u[i]}`;
}
function fmtAgo(ts) {
  if (!ts) return '';
  const d = new Date(ts * 1000), now = new Date();
  const days = Math.floor((new Date(now.toDateString()) - new Date(d.toDateString())) / 86400000);
  if (days <= 0) return 'Played today';
  if (days === 1) return 'Played yesterday';
  if (days < 7) return `Played ${days} days ago`;
  return 'Played ' + d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: d.getFullYear() === now.getFullYear() ? undefined : 'numeric' });
}
function hue(name) {
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
  return h;
}

// ================================================================= glyphs & hints
const GLYPHS = {
  xbox: { a: ['A', 'xa'], b: ['B', 'xb'], x: ['X', 'xx'], y: ['Y', 'xy'], lb: ['LB', 'pill'], rb: ['RB', 'pill'], lt: ['LT', 'pill'], rt: ['RT', 'pill'], menu: ['☰', ''], view: ['⧉', 'pill'] },
  ps: { a: ['✕', 'ps pa'], b: ['○', 'ps pb'], x: ['□', 'ps px'], y: ['△', 'ps py'], lb: ['L1', 'pill'], rb: ['R1', 'pill'], lt: ['L2', 'pill'], rt: ['R2', 'pill'], menu: ['☰', 'ps'], view: ['Share', 'pill'] },
  keyboard: { a: ['Enter', 'key'], b: ['Esc', 'key'], x: ['X', 'key'], y: ['F', 'key'], lb: ['Q', 'key'], rb: ['E', 'key'], lt: ['Z', 'key'], rt: ['C', 'key'], menu: ['Tab', 'key'], view: ['P', 'key'] },
};
function glyph(action) {
  let [label, cls] = GLYPHS[Input.device][action];
  if (action === 'view') {  // the same button is printed differently on each pad
    if (Input.model === 'ps5') label = 'Create';
    else if (['switch', 'joycon', '8bitdo'].includes(Input.model)) label = '−';
  }
  return `<span class="glyph ${cls}">${label}</span>`;
}
function renderHints() {
  let list;
  if (S.modal) list = [['a', 'Select'], ['b', 'Back']];
  else if (S.view === 'manage') list = [...(S.own.items.length ? [['a', S.own.items[0].storeLink ? 'Open' : 'Install']] : []), ['y', 'Refresh'], ['b', 'Home'], ['menu', 'Menu']];
  else if (S.view === 'library' && S.lib.zone === 'filters') list = [['a', 'Change'], ...(LIB_FILTERS.some(filterActive) ? [['x', 'Clear filters']] : []), ['b', 'Home'], ['menu', 'Menu']];
  else if (S.view === 'home' && S.home.zone === 'genres') list = [['a', 'Show games'], ['menu', 'Menu']];
  else if (S.view === 'details' && S.det.game) {
    const act = detailActions()[S.det.index];
    list = [['a', act ? act.label : 'Select'], ['x', 'Options'], ['y', S.det.game.favorite ? 'Unfavorite' : 'Favorite'], ['b', 'Back'], ['menu', 'Menu']];
  }
  else {
    const g = currentGame();
    if (!g) list = [['a', 'Open'], ['menu', 'Menu']];
    else list = [['a', S.view === 'library' ? 'Details' : 'Play'], ['x', 'Options'], ['y', g.favorite ? 'Unfavorite' : 'Favorite'], ['menu', 'Menu']];
    if (S.view === 'library') list.splice(1, 0, ['b', 'Home']);
  }
  renderLaunchHints();
  $('#hints').innerHTML = list.map(([a, t]) => `<span class="hint">${glyph(a)}${t}</span>`).join('');
  document.querySelectorAll('.bumper, .trig').forEach(el => { el.innerHTML = glyph(el.dataset.act); });
}
// The input in use, top right: line drawings of each kind of controller (stroked in the text colour).
const PAD_BODY = 'M14 6h20c5 0 8 3 9.5 8l2.5 10c1 4-2 7-5 7-2 0-3.5-1-5-3l-3-4H15l-3 4c-1.5 2-3 3-5 3-3 0-6-3-5-7l2.5-10C6 9 9 6 14 6Z';
const PS_BODY = 'M12 7h24c4 0 6.5 2 8 6l3 11c1 4-1.5 7-4.5 7-2.2 0-3.6-1.4-4.8-3.4L34 22H14l-3.7 5.6C9.1 29.6 7.7 31 5.5 31 2.5 31 0 28 1 24l3-11c1.5-4 4-6 8-6Z';
const dpad = (x, y) => `<path d="M${x - 1} ${y - 3.2}h2v2.2h2.2v2H${x + 1}v2.2h-2v-2.2h-2.2v-2H${x - 1}Z" class="f"/>`;
const face = (x, y) => [[0, -2.6], [2.6, 0], [0, 2.6], [-2.6, 0]].map(([a, b]) => `<circle cx="${x + a}" cy="${y + b}" r="1.1" class="f"/>`).join('');
const PAD_ICONS = {
  keyboard: ['Keyboard and mouse', '<rect x="1.5" y="10" width="31" height="16" rx="2.5"/>' +
    [13.5, 17.5].map(y => [6, 10, 14, 18, 22, 26].map(x => `<rect x="${x - .9}" y="${y - .9}" width="1.8" height="1.8" rx=".4" class="f"/>`).join('')).join('') +
    '<path d="M10 22h14"/><rect x="36" y="9" width="11" height="18" rx="5.5"/><path d="M41.5 9v6"/>'],
  xbox: ['Xbox controller', `<path d="${PAD_BODY}"/><circle cx="14" cy="13" r="3"/><circle cx="30" cy="20" r="2.6"/>${dpad(19, 20)}${face(35, 12.5)}<circle cx="24" cy="10.5" r="1.7"/>`],
  ps5: ['PlayStation 5 controller', `<path d="${PS_BODY}"/><rect x="17" y="9" width="14" height="7" rx="1.6"/><circle cx="18.5" cy="21" r="2.6"/><circle cx="29.5" cy="21" r="2.6"/>${dpad(10, 15)}${face(38, 15)}`],
  ps4: ['PlayStation 4 controller', `<path d="${PS_BODY}"/><rect x="18" y="9" width="12" height="6.5" rx="1"/><path d="M19.5 7v-1.5h9V7"/><circle cx="18.5" cy="21" r="2.6"/><circle cx="29.5" cy="21" r="2.6"/>${dpad(10, 15)}${face(38, 15)}`],
  ps3: ['PlayStation 3 controller', `<path d="${PS_BODY}"/><circle cx="18.5" cy="20" r="2.6"/><circle cx="29.5" cy="20" r="2.6"/><path d="M20 12h2.5M25.5 12H28"/><circle cx="24" cy="15" r="1.3" class="f"/>${dpad(10, 15)}${face(38, 15)}`],
  switch: ['Switch Pro controller', `<path d="${PAD_BODY}"/><circle cx="14" cy="13" r="3"/><circle cx="30" cy="20" r="2.6"/>${dpad(19, 20)}${face(35, 12.5)}<path d="M20 10h2M27 10h-2M26 9v2"/>`],
  joycon: ['Joy-Con', '<rect x="9" y="2" width="12" height="28" rx="6"/><rect x="27" y="2" width="12" height="28" rx="6"/><circle cx="15" cy="10" r="2.4"/><circle cx="33" cy="20" r="2.4"/>' + dpad(15, 20) + face(33, 10)],
  '8bitdo': ['8BitDo controller', `<rect x="2" y="5" width="44" height="21" rx="10.5"/>${dpad(11, 13.5)}${face(37, 13.5)}<circle cx="18.5" cy="20.5" r="2.4"/><circle cx="29.5" cy="20.5" r="2.4"/><path d="M20.5 12.5l2-1.5M25.5 12.5l2-1.5"/>`],
  steam: ['Steam controller', `<path d="${PAD_BODY}"/><circle cx="14" cy="14" r="4"/><circle cx="34" cy="14" r="4"/><circle cx="19.5" cy="22" r="2.2"/>${face(29, 22)}`],
  generic: ['Controller', `<path d="${PAD_BODY}"/><circle cx="14" cy="13" r="3"/><circle cx="30" cy="20" r="2.6"/>${dpad(19, 20)}${face(35, 12.5)}`],
};
function paintPad() {
  const [label, svg] = PAD_ICONS[Input.model] || PAD_ICONS.generic, el = $('#pad-indicator');
  if (el.dataset.model === Input.model) return;
  el.dataset.model = Input.model;
  el.title = label;
  el.innerHTML = `<svg viewBox="0 0 48 32">${svg}</svg>`;
}
paintPad();
Input.onDeviceChange(() => {
  paintPad();
  renderHints();
  if (S.view === 'home' && S.games.length) showGame(currentGame(), true);
});

// ================================================================= background
let bgFront = 0, bgUrl = null, bgTimer = null;
// While a direction is held, the background keeps up at a steady pace (a quicker cross-fade every
// 300 ms) rather than waiting for the input to settle, which it never does until the key is let go.
let bgWant = null;
function setBackground(g) {
  bgWant = g;
  if (Input.repeating) { if (!bgTimer) bgTimer = setTimeout(paintBackground, 300); return; }
  clearTimeout(bgTimer);
  bgTimer = setTimeout(paintBackground, 140);
}
function paintBackground() {
  bgTimer = null;
  const g = bgWant;
  const art = (g && g.art) || {};
  const url = art.hero || art.header || art.portrait || null;
  const soft = !art.hero && !!url;
  if (url === bgUrl) return;
  const apply = () => {
    if (bgWant !== g) return;  // moved on while it loaded: the newer one paints instead
    bgUrl = url;
    $('#bg').classList.toggle('quick', Input.repeating);
    const layers = document.querySelectorAll('.bg-layer');
    const next = layers[1 - bgFront], prev = layers[bgFront];
    next.style.backgroundImage = url ? `url("${url}")` : '';
    next.style.backgroundColor = url ? '' : `hsl(${g ? hue(g.name) : 220} 35% 14%)`;
    next.classList.toggle('soft', soft);
    next.classList.add('on');
    prev.classList.remove('on');
    bgFront = 1 - bgFront;
  };
  if (!url) return apply();
  const img = new Image();
  img.onload = img.onerror = apply;
  img.src = url;
}

// ================================================================= tiles
function paintTile(el, g) {
  const art = g.art || {};
  const img = art.portrait;
  el.innerHTML =
    (img ? `<div class="art" style="background-image:url('${img}')"></div>`
         : `<div class="fallback" style="background:linear-gradient(160deg,hsl(${hue(g.name)} 45% 32%),hsl(${(hue(g.name) + 40) % 360} 50% 14%))">${esc(g.name)}</div>`) +
    (g.favorite ? '<span class="star">★</span>' : '') +
    `<span class="label">${esc(g.name)}</span>` +
    (el.classList.contains('last-played') ? '<span class="caption">Last played</span>' : '');
}
function makeTile(g, onFocus, onActivate) {
  const el = document.createElement('button');
  el.className = 'tile';
  el.dataset.id = g.id;
  paintTile(el, g);
  bindPointer(el, onFocus, onActivate);
  return el;
}
// Only a real mouse movement may move focus: the cursor resting over a tile while
// the page scrolls, re-renders or regains window focus must not steal it.
let lastMouse = null, mouseMoved = false;
window.addEventListener('mousemove', ev => {
  mouseMoved = !!lastMouse && (ev.screenX !== lastMouse.x || ev.screenY !== lastMouse.y);
  lastMouse = { x: ev.screenX, y: ev.screenY };
}, true);
function bindPointer(el, onFocus, onActivate) {
  el.addEventListener('mousemove', () => {
    if (mouseMoved && !el.classList.contains('focused')) onFocus();
  });
  el.addEventListener('click', () => { onFocus(); onActivate(); });
}
// Bring the focused element into view with a scroll that follows the focus rather than restarting:
// each frame covers a share of the distance left to wherever the focus is now. A held direction
// just keeps moving the target, so the row glides along with it instead of lagging and snapping.
const glides = new WeakMap();  // scroll container -> { x, y, tx, ty, raf }
function scrollIntoViewIfNeeded(el) {
  for (const axis of ['x', 'y']) {
    const box = scrollParent(el, axis);
    if (box) glideTo(box, axis, el);
  }
}
function scrollParent(el, axis) {
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const cs = getComputedStyle(p), o = axis === 'x' ? cs.overflowX : cs.overflowY;
    const room = axis === 'x' ? p.scrollWidth > p.clientWidth : p.scrollHeight > p.clientHeight;
    if (room && (o === 'auto' || o === 'scroll')) return p;
  }
  return null;
}
function glideTo(box, axis, el) {
  const X = axis === 'x', g = glides.get(box) || {};
  const now = X ? box.scrollLeft : box.scrollTop;
  const moving = g.raf && g['t' + axis] != null;
  if (!moving) g[axis] = now;                      // not gliding on this axis: start from where it is
  const target = moving ? g['t' + axis] : now;
  const b = box.getBoundingClientRect(), r = el.getBoundingClientRect();
  const size = X ? box.clientWidth : box.clientHeight, max = (X ? box.scrollWidth : box.scrollHeight) - size;
  const start = (X ? r.left - b.left : r.top - b.top) + now, end = start + (X ? r.width : r.height);
  // held: look one item ahead, so the scroll leads the focus and the focused item never trails off the edge
  const pad = (parseFloat(getComputedStyle(box)[X ? 'scrollPaddingLeft' : 'scrollPaddingTop']) || 0) +
    (Input.repeating ? Math.min(end - start, size / 4) : 0);
  let t = target;
  if (start - pad < t) t = start - pad;
  else if (end + pad > t + size) t = end + pad - size;
  t = Math.max(0, Math.min(max, t));
  g['t' + axis] = t;
  glides.set(box, g);
  if (g.raf) return;
  let last = performance.now();
  const step = time => {
    const dt = Math.min(64, time - last); last = time;
    let busy = false;
    for (const a of ['x', 'y']) {
      if (g['t' + a] == null) continue;
      const cur = a === 'x' ? box.scrollLeft : box.scrollTop;
      if (Math.abs(cur - g[a]) > 2) { g['t' + a] = null; continue; }  // something else scrolled it: let go
      const left = g['t' + a] - g[a];
      g[a] = Math.abs(left) < .5 ? g['t' + a] : g[a] + left * (1 - Math.exp(-dt / 50));
      if (a === 'x') box.scrollLeft = g[a]; else box.scrollTop = g[a];
      if (g[a] === g['t' + a]) g['t' + a] = null; else busy = true;
    }
    g.raf = busy ? requestAnimationFrame(step) : 0;
  };
  g.raf = requestAnimationFrame(step);
}

// ================================================================= game data helpers
// Store genre names vary ("Role-playing (RPG)" vs "RPG"); fold them into one vocabulary.
const GENRE_ALIASES = {
  'role-playing (rpg)': 'RPG', 'role-playing': 'RPG', 'simulator': 'Simulation', 'massively multiplayer': 'MMO',
  "hack and slash/beat 'em up": 'Hack and slash', 'shooter': 'Shooter', 'platform': 'Platformer',
  'real time strategy (rts)': 'Strategy', 'turn-based strategy (tbs)': 'Strategy', 'tactical': 'Strategy',
  'early access': null, 'free to play': null, 'free-to-play': null, 'utilities': null,
};
function genresOf(g) {
  return [...new Set(((g.meta || {}).genres || [])
    .map(x => { const k = x.toLowerCase(); return k in GENRE_ALIASES ? GENRE_ALIASES[k] : x; })
    .filter(Boolean))];
}
function genreCounts(games) {
  const c = {};
  games.forEach(g => genresOf(g).forEach(x => { c[x] = (c[x] || 0) + 1; }));
  return Object.entries(c).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}
const feats = g => new Set((g.meta || {}).features || []);
const DIFFICULTIES = [['easy', 'Easy'], ['normal', 'Normal'], ['hard', 'Hard'], ['brutal', 'Brutal']];

// ================================================================= HOME
function homeOrder() {
  const genre = S.home.genre;
  return S.games
    .filter(g => genre === 'all' || genresOf(g).includes(genre))
    .sort((a, b) => (b.last_played - a.last_played) || (b.favorite - a.favorite) || a.name.localeCompare(b.name));
}
function renderHomeGenres() {
  const genres = [['all', 'All games'], ...genreCounts(S.games).slice(0, 10).map(([g]) => [g, g])];
  if (!genres.some(([k]) => k === S.home.genre)) S.home.genre = 'all';
  S.home.genres = genres;
  // the triggers (LT / RT) step through the genres; their glyphs sit at each end of the bar
  const bar = $('#home-genres');
  bar.innerHTML = `<span class="trig" data-act="lt">${glyph('lt')}</span><div class="chips"></div><span class="trig" data-act="rt">${glyph('rt')}</span>`;
  const chips = bar.querySelector('.chips');
  let sel = null;
  genres.forEach(([key, label], i) => {
    const c = document.createElement('button');
    c.className = 'chip' + (key === S.home.genre ? ' selected' : '');
    c.innerHTML = `<span class="t">${esc(label)}</span>`;
    bindPointer(c, () => setHomeGenre(i), () => setHomeGenre(i));
    chips.appendChild(c);
    if (key === S.home.genre) sel = c;
  });
  // keep the selected genre in view when the list is wider than the bar
  if (sel) chips.scrollLeft = Math.max(0, sel.offsetLeft + sel.offsetWidth / 2 - chips.clientWidth / 2);
}
function setHomeGenre(i) {
  i = Math.max(0, Math.min(i, S.home.genres.length - 1));
  const key = S.home.genres[i][0];
  if (key === S.home.genre) return;
  S.home.genre = key;
  S.home.index = 0;
  Sfx.play('tab');
  renderHome();
}
function renderHome() {
  renderHomeGenres();
  const row = $('#home-row');
  row.innerHTML = '';
  S.home.items = homeOrder();
  S.home.items.forEach((g, i) => row.appendChild(makeTile(g, () => { S.home.zone = 'row'; renderHomeGenres(); focusHome(i); }, () => activate())));
  // The most recently played game leads the row: set it apart with a divider and a caption.
  const first = row.firstElementChild;
  if (first && S.home.items[0].last_played) {
    first.classList.add('last-played');
    paintTile(first, S.home.items[0]);
  }
  row.scrollLeft = 0;
  focusHome(Math.min(S.home.index, S.home.items.length - 1), true);
}
function focusHome(i, silent) {
  const tiles = $('#home-row').children;
  if (!tiles.length) { showGame(null); renderHints(); return; }
  i = Math.max(0, Math.min(i, tiles.length - 1));
  if (i !== S.home.index && !silent) Sfx.play('move');
  S.home.index = i;
  [...tiles].forEach((t, j) => t.classList.toggle('focused', S.home.zone === 'row' && j === i));
  scrollIntoViewIfNeeded(tiles[i]);
  showGame(S.home.items[i] || null);
  renderHints();
}
const TAG_ICONS = {
  controller: '<svg viewBox="0 0 24 24"><path d="M7.5 7h9a5 5 0 0 1 4.9 6l-.8 3.9a2.5 2.5 0 0 1-4.3 1.2L14 16h-4l-2.3 2.1a2.5 2.5 0 0 1-4.3-1.2L2.6 13a5 5 0 0 1 4.9-6Zm.5 3v1.5H6.5v1H8V14h1v-1.5h1.5v-1H9V10H8Zm8 .2a.9.9 0 1 0 0 1.8.9.9 0 0 0 0-1.8Z"/></svg>',
  people: '<svg viewBox="0 0 24 24"><path d="M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm7.5 0a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4ZM9 13c-3.3 0-7 1.7-7 4.2V20h14v-2.8C16 14.7 12.3 13 9 13Zm7.5 0c-.5 0-1 0-1.5.1 1.2.9 2 2.2 2 4.1V20h5v-2.5c0-2.4-3-4.5-5.5-4.5Z"/></svg>',
  person: '<svg viewBox="0 0 24 24"><path d="M12 12a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9Zm0 2c-3.8 0-8 2-8 4.8V21h16v-2.2C20 16 15.8 14 12 14Z"/></svg>',
  screen: '<svg viewBox="0 0 24 24"><path d="M3 5h18v12H3zm2 2v8h6V7zm8 0v8h6V7zM8 19h8v2H8z"/></svg>',
  dial: '<svg viewBox="0 0 24 24"><path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 2a7 7 0 0 1 6.9 6h-2.1a5 5 0 0 0-3.8-3.9V5.1Zm-1 0v2.1A5 5 0 0 0 7.2 11H5.1A7 7 0 0 1 11 5Zm1 4.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5Z"/></svg>',
};
function tagIcon(f) {
  if (/controller/i.test(f)) return TAG_ICONS.controller;
  if (/split/i.test(f)) return TAG_ICONS.screen;
  if (/difficulty/i.test(f)) return TAG_ICONS.dial;
  if (/single/i.test(f)) return TAG_ICONS.person;
  return TAG_ICONS.people;
}

let heroId = null;
function showGame(g, force) {
  if (S.view !== 'home' && S.view !== 'details') { setBackground(g); return; }
  const id = g ? g.id : '__all';
  if (id === heroId && !force) return;
  const changed = id !== heroId;
  heroId = id;
  const box = $('#hero-box'), source = $('#hero-source'), title = $('#hero-title'), desc = $('#hero-desc');
  const facts = $('#hero-facts'), tags = $('#hero-tags'), actions = $('#hero-actions');

  if (!g) {
    box.className = 'all';
    box.style.backgroundImage = '';
    box.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"/></svg>';
    source.innerHTML = '';
    title.textContent = 'Your library';
    const stores = [...new Set(S.games.map(x => SOURCES[x.source]))].join(', ');
    desc.textContent = `Everything installed on this PC from ${stores}.`;
    const total = S.games.reduce((s, x) => s + (x.playtime || 0), 0);
    facts.innerHTML = fact('Games', S.games.length) + fact('Favorites', S.games.filter(x => x.favorite).length) +
      (total > 60 ? fact('Total time played', fmtDuration(total)) : '');
    tags.innerHTML = '';
    actions.innerHTML = `<span class="btn">${glyph('a')}Browse all</span>`;
  } else {
    const art = g.art || {}, m = g.meta || {};
    box.className = '';
    box.style.backgroundImage = art.portrait ? `url("${art.portrait}")` : '';
    box.innerHTML = art.portrait ? '' :
      `<div class="fallback" style="background:linear-gradient(160deg,hsl(${hue(g.name)} 45% 32%),hsl(${(hue(g.name) + 40) % 360} 50% 14%))">${esc(g.name)}</div>`;
    const diff = DIFFICULTIES.find(([k]) => k === g.difficulty);
    source.innerHTML = genresOf(g).slice(0, 3).map(x => `<span class="pill">${esc(x)}</span>`).join('') +
      (diff ? `<span class="pill diff">${diff[1]}</span>` : '') +
      (g.favorite ? '<span class="fav">★ Favorite</span>' : '');
    title.textContent = g.name.replace(/[™®]/g, '');
    desc.textContent = m.description || '';
    let f = '';
    if (m.genres && m.genres.length) f += fact('Genre', m.genres.slice(0, 2).join(' · '));
    if (m.developer) f += fact('Developer', m.developer);
    if (m.year) f += fact('Released', m.year);
    if (m.metacritic) f += fact('Metacritic', `<span class="score ${m.metacritic >= 75 ? '' : m.metacritic >= 50 ? 'mid' : 'low'}">${m.metacritic}</span>`, true);
    f += fact('Time played', g.playtime > 60 ? fmtDuration(g.playtime) : 'Not yet');
    if (g.last_played) f += fact('Last played', fmtAgo(g.last_played).replace(/^Played /, ''));
    facts.innerHTML = f;
    tags.innerHTML = (m.features || []).map(x => `<span class="tag">${tagIcon(x)}${esc(x)}</span>`).join('');
    if (S.view === 'details') paintDetailActions();
    else actions.innerHTML = `<span class="btn">${glyph('a')}Play</span><span class="btn ghost">${glyph('x')}Options</span>`;
  }
  const hero = $('#hero');
  if (changed && Input.repeating) hero.classList.remove('swap');  // held: show each game at once
  else if (changed) { hero.classList.remove('swap'); void hero.offsetWidth; hero.classList.add('swap'); }
  setBackground(g);
  fitHero();
}
// Long titles: shrink the heading until it sits on two lines and the whole details column fits
// the space beside the box art, rather than letting it wrap further and spill off the screen.
function fitHero() {
  const info = $('#hero-info'), title = $('#hero-title');
  info.classList.remove('tight', 'tighter');
  title.style.fontSize = '';
  const base = parseFloat(getComputedStyle(title).fontSize);
  const lines = () => Math.round(title.offsetHeight / parseFloat(getComputedStyle(title).lineHeight));
  const kids = [...info.children].filter(k => k.offsetHeight);
  const overflows = () => kids[kids.length - 1].getBoundingClientRect().bottom - kids[0].getBoundingClientRect().top > info.clientHeight + 1;
  let size = base;
  while ((lines() > 2 || overflows()) && size > base * 0.55) {
    size -= base * 0.05;
    title.style.fontSize = size + 'px';
  }
  if (overflows()) info.classList.add('tight');
  if (overflows()) info.classList.add('tighter');
}
addEventListener('resize', () => { clearTimeout(fitHero.t); fitHero.t = setTimeout(fitHero, 150); });
function fact(label, value, html) {
  return `<div><dt>${label}</dt><dd>${html ? value : esc(value)}</dd></div>`;
}

// ================================================================= GAME DETAILS
// Game Management (the library grid) opens a game's page: the same details as Home, plus where it's
// installed, how big it is, which drive it's on, and actions to play, move or uninstall it.
function openDetails(g) {
  S.det.game = g; S.det.index = 0; S.det.info = null;
  heroId = null;
  const at = S.lib.items.indexOf(g);  // coming back lands on the same tile
  if (at >= 0) S.lib.index = at;
  if (S.view === 'details') { renderDetails(); renderHints(); } else setView('details');
}
function detailActions() {
  const g = S.det.game, info = S.det.info;
  if (!g) return [];
  const acts = [{ id: 'play', label: 'Play' }, { id: 'options', label: 'Options' }];
  if (info && info.args_how) acts.push({ id: 'args', label: 'Launch options' });
  if (!info || info.exists) acts.push({ id: 'folder', label: 'Open folder' });
  if (!info || info.move.how) acts.push({ id: 'move', label: 'Move' });
  acts.push({ id: 'uninstall', label: 'Uninstall' });
  return acts;
}
async function renderDetails() {
  const g = S.det.game;
  if (!g) return;
  showGame(g, true);
  paintDetailActions();
  paintDetailsPanel();
  const info = await api.game_details(g.id);
  if (S.det.game !== g) return;
  if (info && info.size == null && S.sizes[g.id] != null) info.size = S.sizes[g.id];
  S.det.info = info;
  S.det.index = Math.min(S.det.index, detailActions().length - 1);
  paintDetailActions();
  paintDetailsPanel();
  renderHints();
}
function paintDetailActions() {
  const acts = detailActions();
  $('#hero-actions').innerHTML = acts.map((a, i) => {
    const on = i === S.det.index;
    return `<span class="btn det-btn${on ? ' focused' : ' ghost'}${a.id === 'uninstall' ? ' danger' : ''}" data-i="${i}">${on ? glyph('a') : ''}${esc(a.label)}</span>`;
  }).join('');
  $('#hero-actions').querySelectorAll('.det-btn').forEach(b => bindPointer(b,
    () => { S.det.index = +b.dataset.i; paintDetailActions(); renderHints(); }, () => runDetailAction()));
}
function paintDetailsPanel() {
  const el = $('#details-panel'), info = S.det.info, g = S.det.game;
  if (!g) { el.innerHTML = ''; return; }
  if (!info) { el.innerHTML = '<div class="det-card loading">Looking at the install…</div>'; return; }
  const cell = (label, value, cls = '') => `<div class="det-cell ${cls}"><dt>${label}</dt><dd>${value}</dd></div>`;
  const launchWith = /Battle\.net\.exe" --exec="launch /.test(info.launch) ? 'Battle.net, straight into the game'
    : info.launch_type === 'cmd'
    ? esc((info.launch.match(/^"([^"]+)"/) || [null, info.launch])[1].split('\\').pop())
    : esc(info.launch.replace(/^(\w[\w.+-]*):\/*/, '$1: ').slice(0, 60));
  const extras = [g.elevated && 'Always runs as admin', g.steam_share && 'Shown in Steam when played'].filter(Boolean);
  el.innerHTML = `<div class="det-card">
    <div class="det-drive">${info.drive ? driveHtml(info.drive) : '<div class="drive-name">Drive unknown</div>'}</div>
    <dl class="det-grid">
      ${cell('Installed in', info.exists ? `<span class="path">${esc(info.folder)}</span>` : `<span class="missing">${esc(info.folder || 'Unknown')} · not found</span>`, 'wide')}
      ${cell('Size on disk', info.exists ? (info.size == null ? '<span class="measuring">Measuring…</span>' : fmtBytes(info.size)) : '–')}
      ${cell('Store', esc(info.store_name) + (info.store_ref ? `<small>${esc(info.store_ref)}</small>` : ''))}
      ${cell('Installed on', info.installed ? new Date(info.installed * 1000).toLocaleDateString([], { year: 'numeric', month: 'long', day: 'numeric' }) : '–')}
      ${cell('Starts with', launchWith || '–')}
      ${cell('Launch options', info.args ? `<span class="path">${esc(info.args)}</span>`
        : info.args_how ? '<span class="measuring">None</span>' : `<span class="measuring">Set in ${esc(info.store_name)}</span>`)}
      ${extras.length ? cell('Settings', esc(extras.join(' · '))) : ''}
    </dl></div>`;
}
function detailsInput(action) {
  const acts = detailActions(), g = S.det.game;
  if (action === 'b') { Sfx.play('back'); setView('library'); return; }
  if (action === 'left' || action === 'right') {
    const i = S.det.index + (action === 'right' ? 1 : -1);
    if (i >= 0 && i < acts.length) { S.det.index = i; Sfx.play('move'); paintDetailActions(); renderHints(); }
    return;
  }
  if (action === 'a') runDetailAction();
  else if (action === 'x' && g) gameOptions(g);
  else if (action === 'y' && g) toggleFavorite(g);
}
function runDetailAction() {
  const g = S.det.game, act = detailActions()[S.det.index];
  if (!g || !act) return;
  if (act.id === 'play') launch(g);
  else if (act.id === 'options') gameOptions(g);
  else if (act.id === 'args') editLaunchArgs(g);
  else if (act.id === 'folder') api.open_game_folder(g.id).then(ok => { if (!ok) toast("Couldn't open the folder"); });
  else if (act.id === 'move') moveGame(g);
  else if (act.id === 'uninstall') confirmUninstall(g);
}

// Launch options: extra command-line parameters, such as -dx11. Games started from their own .exe
// get them added to the command; Steam games get them through Steam (steam.exe -applaunch).
function editLaunchArgs(g) {
  const info = S.det.info;
  const field = { input: true, label: 'Launch options', value: info.args || '', placeholder: 'For example -dx11' };
  const how = (info.args_how === 'steam'
    ? "Passed to the game through Steam when it's started from here. Options set in Steam's own Properties apply too."
    : 'Added to the command that starts the game.') +
    (g.elevated ? ' This game always runs as admin, so Windows asks once to update that when you save.' : '');
  const save = async text => {
    const r = await api.set_launch_args(g.id, text);
    if (!r.ok) { toast(r.error || "Couldn't save the launch options"); return; }
    info.args = r.args;
    paintDetailsPanel();
    toast(r.args ? `Launch options saved: ${r.args}` : 'Launch options cleared');
    if (r.note) setTimeout(() => toast(r.note), 2600);
  };
  const items = [field, { label: 'Save', primary: true, action: () => save(field.value) }];
  if (info.args) items.push({ label: 'Clear', action: () => save('') });
  items.push({ label: 'Back', action: () => {} });
  openModal(`Launch options for ${g.name}`, `${how} Separate them with spaces, as on a command line.`, items, { back: () => {} });
}

// Moving: stores with their own Move do it themselves; games added by hand the launcher moves.
async function moveGame(g) {
  const info = S.det.info || await api.game_details(g.id);
  const plan = info.move, back = () => {};
  const storeName = info.store_name;
  if (plan.how === 'store' || plan.how === 'launcher') {
    openModal(`Move ${g.name}`, plan.label, [
      { label: `Open ${plan.store === 'xbox' ? 'Installed apps' : storeName}`, primary: true, action: async () => { if (!await api.move_open_store(g.id)) toast(`Couldn't open ${storeName}`); } },
      { label: 'Back', action: back },
    ], { back });
    return;
  }
  if (plan.how !== 'self') { openModal(`Move ${g.name}`, plan.label, [{ label: 'Back', action: back }], { back }); return; }
  const warn = info.uninstall && info.uninstall.how === 'registry' ? ' Its Windows uninstaller will still look in the old folder, so to uninstall it later, use Uninstall here (it opens the folder) or delete the folder.' : '';
  openModal(`Move ${g.name}`, `Now in ${info.folder}${info.size ? ` (${fmtBytes(info.size)})` : ''}. ${plan.label}${warn}`, [
    { label: 'Choose a new location…', primary: true, action: () => pickMove(g) },
    { label: 'Back', action: back },
  ], { back });
}
async function pickMove(g) {
  const r = await api.move_pick(g.id);
  if (!r) { moveGame(g); return; }
  if (!r.ok) { Sfx.play('error'); openModal("Can't move it there", r.error, [{ label: 'Choose another location…', action: () => pickMove(g) }, { label: 'Back', action: () => moveGame(g) }]); return; }
  openModal(`Move ${g.name}?`, `To ${r.dest}. ` + (r.same_drive ? 'Same drive, so it takes a moment.' : `${fmtBytes(r.size)} to copy to the other drive. This can take a while; the old folder is removed once the copy is checked.`), [
    { label: 'Move', primary: true, action: () => startMove(g, r.parent) },
    { label: 'Cancel', action: () => moveGame(g) },
  ]);
}
async function startMove(g, parent) {
  const r = await api.move_start(g.id, parent);
  if (!r.ok) { Sfx.play('error'); toast(r.error); return; }
  S.det.moving = g.id;
  S.det.progress = { id: g.id, done: 0, total: r.size };
  showMoveProgress(g);
}
function moveProgressText(p) {
  const pct = p.total ? Math.min(100, Math.floor(p.done / p.total * 100)) : 0;
  return `${pct}% · ${fmtBytes(p.done)} of ${fmtBytes(p.total)} copied. You can hide this; the move carries on.`;
}
function showMoveProgress(g) {
  openModal(`Moving ${g.name}…`, moveProgressText(S.det.progress), [{ label: 'Hide', action: () => {} }]);
  S.modal.moving = g.id;
}
async function moveDone(data) {
  const g = S.byId[data.id];
  S.det.moving = null;
  if (S.modal && S.modal.moving === data.id) closeModal();
  if (!data.ok) {
    Sfx.play('error');
    openModal(`Couldn't move ${g ? g.name : 'the game'}`, `${data.error} The game is still where it was.`, [{ label: 'OK', action: () => {} }]);
    return;
  }
  await loadLibrary();
  const fresh = S.byId[data.id];
  if (S.view === 'details' && S.det.game && S.det.game.id === data.id && fresh) { S.det.game = fresh; S.det.info = null; renderDetails(); }
  if (data.notes && data.notes.length) openModal(`${fresh ? fresh.name : 'Game'} moved`, `Now in ${data.path}. ` + data.notes.join(' '), [{ label: 'OK', action: () => {} }]);
  else toast(`${fresh ? fresh.name : 'Game'} moved to ${data.path}`);
}

// ================================================================= LIBRARY
// Each filter: options() -> [[value, label]], test(game, value). The first option means "no filter".
const decade = g => { const y = parseInt((g.meta || {}).year, 10); return y ? Math.floor(y / 10) * 10 : null; };
const LIB_FILTERS = [
  { id: 'show', label: 'Show',
    options: () => [['all', 'All games'], ['fav', 'Favorites'], ['recent', 'Played'], ['unplayed', 'Never played']],
    test: (g, v) => v === 'fav' ? g.favorite : v === 'recent' ? g.last_played > 0 : !g.last_played },
  { id: 'genre', label: 'Genre',
    options: () => [['any', 'Any genre'], ...genreCounts(S.games).map(([x]) => [x, x])],
    test: (g, v) => genresOf(g).includes(v) },
  { id: 'players', label: 'Players',
    options: () => [['any', 'Any'], ['single', 'Single-player'], ['multi', 'Multiplayer'], ['coop', 'Co-op (any)'], ['couch', 'Local co-op / split screen']],
    test: (g, v) => {
      const f = feats(g);
      if (v === 'single') return f.has('Single-player');
      if (v === 'multi') return f.has('Multiplayer');
      if (v === 'coop') return [...f].some(x => /co-op/i.test(x));
      return f.has('Local co-op') || f.has('Split screen');
    } },
  { id: 'difficulty', label: 'Difficulty',
    options: () => [['any', 'Any'], ['adjustable', 'Adjustable difficulty'], ...DIFFICULTIES.map(([k, l]) => [k, `${l} (your rating)`])],
    test: (g, v) => v === 'adjustable' ? feats(g).has('Adjustable difficulty') : g.difficulty === v },
  { id: 'rating', label: 'Rating',
    options: () => [['any', 'Any'], ['90', 'Metacritic 90+'], ['80', 'Metacritic 80+'], ['70', 'Metacritic 70+'], ['unrated', 'No score']],
    test: (g, v) => { const m = (g.meta || {}).metacritic; return v === 'unrated' ? !m : m >= +v; } },
  { id: 'controller', label: 'Controller',
    options: () => [['any', 'Any'], ['full', 'Full support'], ['some', 'Full or partial']],
    test: (g, v) => { const f = feats(g); return f.has('Full controller support') || (v === 'some' && f.has('Partial controller support')); } },
  { id: 'era', label: 'Released',
    options: () => [['any', 'Any year'], ...[...new Set(S.games.map(decade).filter(Boolean))].sort((a, b) => b - a).map(d => [String(d), `${d}s`])],
    test: (g, v) => String(decade(g)) === v },
  { id: 'sort', label: 'Sort', sort: true,
    options: () => [['az', 'A–Z'], ['recent', 'Recently played'], ['playtime', 'Most played'], ['rating', 'Highest rated'], ['newest', 'Newest'], ['oldest', 'Oldest']] },
];
const SORTS = {
  az: (a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
  recent: (a, b) => (b.last_played - a.last_played) || SORTS.az(a, b),
  playtime: (a, b) => (b.playtime - a.playtime) || SORTS.az(a, b),
  rating: (a, b) => (((b.meta || {}).metacritic || 0) - ((a.meta || {}).metacritic || 0)) || SORTS.az(a, b),
  newest: (a, b) => ((+(b.meta || {}).year || 0) - (+(a.meta || {}).year || 0)) || SORTS.az(a, b),
  oldest: (a, b) => ((+(a.meta || {}).year || 9999) - (+(b.meta || {}).year || 9999)) || SORTS.az(a, b),
};
const filterDefault = f => f.options()[0][0];
const filterValue = f => S.lib.f[f.id] ?? filterDefault(f);
const filterActive = f => !f.sort && filterValue(f) !== filterDefault(f);

function libItems(except) {
  const active = LIB_FILTERS.filter(f => f !== except && filterActive(f));
  const list = S.games.filter(g => active.every(f => f.test(g, filterValue(f))));
  return list.sort(SORTS[S.lib.f.sort || 'az']);
}
function renderLibrary(keepFocus) {
  const fwrap = $('#filters');
  fwrap.innerHTML = '';
  const anyActive = LIB_FILTERS.some(filterActive);
  S.lib.buttons = [...LIB_FILTERS.map(f => ({ filter: f })), ...(anyActive ? [{ clear: true }] : [])];
  S.lib.buttons.forEach((b, i) => {
    const c = document.createElement('button');
    if (b.clear) {
      c.className = 'chip clear';
      c.textContent = 'Clear filters';
    } else {
      const f = b.filter, v = filterValue(f);
      const label = (f.options().find(([k]) => k === v) || [, v])[1];
      c.className = 'chip fbtn' + (filterActive(b.filter) ? ' selected' : '');
      c.innerHTML = `<span class="k">${f.label}</span>${filterActive(f) || f.sort ? `<span class="v">${esc(label)}</span>` : ''}<span class="caret">▾</span>`;
    }
    bindPointer(c, () => focusLib('filters', i), () => openFilter(i));
    fwrap.appendChild(c);
  });
  const prevId = keepFocus && S.lib.items[S.lib.index] && S.lib.items[S.lib.index].id;
  S.lib.items = libItems();
  $('#lib-count').textContent = S.lib.items.length;
  const grid = $('#grid');
  grid.innerHTML = '';
  S.lib.items.forEach((g, i) => grid.appendChild(makeTile(g, () => focusLib('grid', i), () => activate())));
  if (!S.lib.items.length) grid.innerHTML = '<p class="nomatch">No games match these filters.</p>';
  const idx = prevId ? S.lib.items.findIndex(g => g.id === prevId) : 0;
  focusLib(S.lib.zone, S.lib.zone === 'filters' ? S.lib.filterIndex : Math.max(idx, 0), true);
}
function openFilter(i) {
  const b = S.lib.buttons[i];
  if (!b) return;
  if (b.clear) { clearFilters(); return; }
  const f = b.filter, current = filterValue(f);
  const pool = f.sort ? null : libItems(f);  // counts reflect the other active filters
  const items = f.options().map(([value, label], j) => ({
    label, sub: (value === current ? '● ' : '') + (pool && j > 0 ? String(pool.filter(g => f.test(g, value)).length) : ''),
    action: () => {
      S.lib.f[f.id] = value;
      S.lib.index = 0;
      renderLibrary();
      $('#grid-wrap').scrollTop = 0;
    },
  }));
  openModal(f.label, f.id === 'difficulty' ? 'No store publishes difficulty ratings. Rate games yourself from their Options (X) menu.' : '', items, { wide: items.length > 8 });
  S.modal.index = Math.max(0, f.options().findIndex(([k]) => k === current));
  renderModal();
}
function clearFilters() {
  const sort = S.lib.f.sort;
  S.lib.f = sort ? { sort } : {};
  S.lib.filterIndex = 0;
  Sfx.play('back');
  renderLibrary();
}
function focusLib(zone, i, silent) {
  const chips = $('#filters').children, tiles = $('#grid').querySelectorAll('.tile');
  if (zone === 'grid' && !tiles.length) zone = 'filters';
  const list = zone === 'filters' ? chips : tiles;
  i = Math.max(0, Math.min(i, list.length - 1));
  const changed = zone !== S.lib.zone || i !== (zone === 'filters' ? S.lib.filterIndex : S.lib.index);
  if (changed && !silent) Sfx.play('move');
  S.lib.zone = zone;
  if (zone === 'filters') S.lib.filterIndex = i; else S.lib.index = i;
  [...chips].forEach((c, j) => c.classList.toggle('focused', zone === 'filters' && j === i));
  [...tiles].forEach((t, j) => t.classList.toggle('focused', zone === 'grid' && j === i));
  if (zone === 'grid') scrollIntoViewIfNeeded(tiles[i]);
  setBackground(currentGame() || S.lib.items[0]);
  renderHints();
}
function gridColumns() {
  const tiles = $('#grid').querySelectorAll('.tile');
  if (!tiles.length) return 1;
  const top = tiles[0].offsetTop;
  let n = 0;
  while (n < tiles.length && tiles[n].offsetTop === top) n++;
  return n;
}

// ================================================================= game management: owned, not installed
const STORE_ORDER = ['steam', 'epic', 'gog', 'local'];
// short names for the store filter chips
const STORE_SHORT = { xbox: 'Xbox', battlenet: 'Battle.net', ea: 'EA', ubisoft: 'Ubisoft', rockstar: 'Rockstar' };
async function openManage(refresh) {
  const O = S.own;
  if (O.state === 'loading') return;
  if (O.state === 'ready' && !refresh) { renderManage(true); renderDrives(); return; }
  O.state = 'loading';
  renderManage();
  renderDrives();
  const [res, stores] = await Promise.all([api.get_owned(), api.get_stores()]);
  O.games = (res && res.games) || [];
  O.storeInfo = (stores || []).filter(st => st.installed && st.on);
  O.state = res && res.ok ? 'ready' : 'error';
  O.zone = 'list';  // while loading there were no rows, so focus sat on the store chips
  O.error = res && res.error;
  renderManage(true);
  if (refresh) toast(`Found ${O.games.length} games you own but haven't installed`);
}
// local drives, bottom left of Install Game: a ring showing how full each one is,
// with the kind of storage drawn in the middle
const DRIVE_ICONS = {
  hdd: '<rect x="4" y="2.5" width="16" height="19" rx="2"/><circle cx="12" cy="10.5" r="5"/><circle cx="12" cy="10.5" r="1" fill="currentColor"/><path d="M12 10.5l4.5 7.5"/>',
  ssd: '<rect x="3" y="4" width="18" height="16" rx="2"/><rect x="6.5" y="7.5" width="5" height="5" rx=".6"/><rect x="13" y="7.5" width="4.5" height="5" rx=".6"/><path d="M6.5 16.5h11"/>',
  nvme: '<path d="M1.5 7h18a1 1 0 0 1 1 1v2.5h2v3h-2V16a1 1 0 0 1-1 1h-18z"/><rect x="5.5" y="9.5" width="4" height="5" rx=".5"/><rect x="11.5" y="9.5" width="4.5" height="5" rx=".5"/><path d="M3.5 7v10"/>',
  usb: '<path d="M9 2.5h6v5H9z"/><rect x="7" y="7.5" width="10" height="14" rx="2"/><path d="M10.5 4.5h0M13.5 4.5h0"/>',
  sd: '<path d="M6 2.5h8.5L19 7v13a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 20V3.5a1 1 0 0 1 1-1z"/><path d="M8.5 2.5v4M11 2.5v4M13.5 2.5v4"/>',
  disk: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 14h.01M17 14h-6"/>',
};
const DRIVE_KINDS = { hdd: 'Hard drive', ssd: 'SSD', nvme: 'NVMe SSD', usb: 'USB drive', sd: 'SD card', disk: 'Drive' };
// the same list sits bottom left of both Game Management and Install Game
async function renderDrives() {
  const list = await api.get_drives().catch(() => []);
  const html = (list || []).map(driveHtml).join('');
  document.querySelectorAll('.drives').forEach(el => { if (el.innerHTML !== html) el.innerHTML = html; });
}
function driveHtml(d) {
  const R = 15, C = 2 * Math.PI * R;
  {
    const used = d.total ? 1 - d.free / d.total : 0, kind = DRIVE_ICONS[d.kind] ? d.kind : 'disk';
    return `<div class="drive${used > .9 ? ' full' : ''}" title="${esc(DRIVE_KINDS[kind])}">
      <div class="ring"><svg viewBox="0 0 36 36"><circle class="track" cx="18" cy="18" r="${R}"/>
        <circle class="fill" cx="18" cy="18" r="${R}" stroke-dasharray="${(used * C).toFixed(2)} ${C.toFixed(2)}"/></svg>
        <svg class="kind" viewBox="0 0 24 24">${DRIVE_ICONS[kind]}</svg></div>
      <div class="drive-text"><div class="drive-name">${esc(d.label || 'Local Disk')} <span>${d.letter}:</span></div>
        <div class="drive-free">${fmtBytes(d.free)} free of ${fmtBytes(d.total)}</div></div></div>`;
  }
}
function renderManage(keepFocus) {
  const O = S.own;
  const counts = {};
  O.games.forEach(g => g.stores.forEach(st => { counts[st.source] = (counts[st.source] || 0) + 1; }));
  // Steam, Epic and GOG list what you own; every other store you have gets a chip too,
  // which offers to open that store's own library (their owned lists stay online)
  const info = O.storeInfo || [];
  const extra = info.filter(st => !st.owned).map(st => [st.id, STORE_SHORT[st.id] || st.name, null]);
  O.stores = [['all', 'All stores', O.games.length],
    ...STORE_ORDER.filter(k => counts[k] || info.some(st => st.id === k)).map(k => [k, k === 'local' ? 'Installers' : SOURCES[k], counts[k] || 0]), ...extra];
  if (!O.stores.some(([k]) => k === O.store)) O.store = 'all';
  const bar = $('#own-stores');
  bar.innerHTML = `<span class="trig" data-act="lt">${glyph('lt')}</span><div class="chips"></div><span class="trig" data-act="rt">${glyph('rt')}</span>`;
  const chips = bar.querySelector('.chips');
  let sel = null;
  O.stores.forEach(([k, label, n], i) => {
    const c = document.createElement('button');
    c.className = 'chip' + (k === O.store ? ' selected' : '');
    c.innerHTML = `<span class="t">${esc(label)}${n === null ? '' : ` <span class="n">${n}</span>`}</span>`;
    bindPointer(c, () => setOwnStore(i), () => setOwnStore(i));
    chips.appendChild(c);
    if (k === O.store) sel = c;
  });
  if (sel) chips.scrollLeft = Math.max(0, sel.offsetLeft + sel.offsetWidth / 2 - chips.clientWidth / 2);
  const prevId = keepFocus && O.items[O.index] && O.items[O.index].id;
  const online = extra.find(([k]) => k === O.store);
  O.items = online ? [{ id: 'store:' + online[0], storeLink: info.find(st => st.id === online[0]) }]
    : O.games.filter(g => O.store === 'all' || g.stores.some(st => st.source === O.store));
  $('#own-count').textContent = O.state === 'ready' && !online ? O.items.length : '';
  const list = $('#own-list');
  list.innerHTML = '';
  if (O.state === 'loading') list.innerHTML = '<p class="own-note">Looking through your Steam, Epic and GOG libraries…</p>';
  else if (O.state === 'error') list.innerHTML = `<p class="own-note">Couldn't read your store libraries${O.error ? ': ' + esc(O.error) : ''}.</p>`;
  else if (!O.items.length) list.innerHTML = '<p class="own-note">Everything you own is already installed.</p>';
  O.items.forEach((g, i) => {
    const row = document.createElement('div');
    row.className = 'own-row';
    row.dataset.id = g.id;
    if (g.storeLink) paintStoreRow(row, g.storeLink); else paintOwnRow(row, g);
    bindPointer(row, () => focusManage('list', i), () => installOwned(g));
    list.appendChild(row);
  });
  if (O.state === 'ready' && !online) {
    const note = document.createElement('p');
    note.className = 'own-note small';
    note.textContent = extra.length
      ? `${extra.map(([k]) => info.find(st => st.id === k).name).join(', ').replace(/, ([^,]*)$/, ' and $1')} keep${extra.length === 1 ? 's' : ''} the list of games you own online, so ${extra.length === 1 ? 'it has' : 'each has'} a filter above that opens the store instead.`
      : 'Only Steam, Epic and GOG share the list of games you own with other apps.';
    list.appendChild(note);
  }
  const idx = prevId ? O.items.findIndex(g => g.id === prevId) : -1;
  focusManage('list', Math.max(idx, keepFocus ? Math.min(O.index, O.items.length - 1) : 0), true);
}
// A store that keeps your owned games online: one row that opens its library.
function paintStoreRow(row, st) {
  row.classList.add('store-link');
  row.innerHTML =
    `<div class="own-art store-art"><span>${esc(st.name.replace(/ (app|Connect|Launcher)$/, '').slice(0, 2).toUpperCase())}</span></div>` +
    `<div class="own-info"><div class="own-name">Open ${esc(st.name)}</div>` +
    `<div class="own-desc">${esc(st.name)} keeps the list of games you own online and doesn't share it with other apps. Open it to browse and install them.</div>` +
    (st.games ? `<div class="own-facts"><span class="pill">${st.games} installed game${st.games === 1 ? '' : 's'} in your library</span></div>` : '') + `</div>` +
    `<div class="own-go">${glyph('a')}Open</div>`;
}
function paintOwnRow(row, g) {
  const m = g.meta || {};
  const fallback = `background:linear-gradient(160deg,hsl(${hue(g.name)} 45% 32%),hsl(${(hue(g.name) + 40) % 360} 50% 14%))`;
  const portrait = g.portrait || (m.steam_appid ? `https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/${m.steam_appid}/library_600x900.jpg` : null);
  // one line of facts: store, genres, year, critic score, how you play it
  const facts = [];
  const genres = genresOf(g).slice(0, 2);
  if (genres.length) facts.push(esc(genres.join(' · ')));
  if (m.year) facts.push(esc(m.year));
  if (m.metacritic) facts.push(`<span class="feat">Metacritic <span class="score ${m.metacritic >= 75 ? '' : m.metacritic >= 50 ? 'mid' : 'low'}">${m.metacritic}</span></span>`);
  (m.features || []).forEach(f => facts.push(`<span class="feat">${tagIcon(f)}${esc(f)}</span>`));
  row.innerHTML =
    `<div class="own-art" style="${fallback}">${portrait ? `<img src="${esc(portrait)}" loading="lazy" onerror="this.remove()">` : ''}</div>` +
    `<div class="own-info"><div class="own-name">${esc(g.name)}</div>` +
    (m.description ? `<div class="own-desc">${esc(m.description)}</div>` : '') +
    `<div class="own-facts">${g.stores.map(st => `<span class="pill src-${st.source}">${SOURCES[st.source]}</span>`).join('')}` +
    facts.map(f => `<span class="dot">·</span>${f}`).join('') + `</div></div>` +
    `<div class="own-go">${glyph('a')}Install</div>`;
}
function focusManage(zone, i, silent) {
  // the store filter is driven by the triggers, so focus only ever moves through the rows
  const O = S.own, rows = $('#own-list').querySelectorAll('.own-row');
  i = Math.max(0, Math.min(i, rows.length - 1));
  if (i !== O.index && !silent) Sfx.play('move');
  O.zone = 'list';
  O.index = i;
  [...rows].forEach((r, j) => r.classList.toggle('focused', j === i));
  if (rows[i]) scrollIntoViewIfNeeded(rows[i]);
  const g = O.items[i] && !O.items[i].storeLink ? O.items[i] : null;
  setBackground(g ? { name: g.name, art: { hero: g.wide || undefined, portrait: g.portrait || undefined } } : null);
  renderHints();
}
function setOwnStore(i) {
  const O = S.own, st = O.stores[i];
  if (!st || st[0] === O.store) return;
  O.store = st[0];
  O.index = 0;
  Sfx.play('tab');
  renderManage();
  $('#own-wrap').scrollTop = 0;
}
function installOwned(g) {
  if (g.storeLink) {
    const st = g.storeLink;
    Sfx.play('select');
    toast(`Opening ${st.name}…`);
    api.open_store(st.id).then(ok => { if (!ok) { Sfx.play('error'); toast(`Couldn't open ${st.name}`); } });
    return;
  }
  if (g.stores.length === 1) return startInstall(g, g.stores[0]);
  openModal(`Install ${g.name}`, 'You own this game in more than one store. Install it from:',
    g.stores.map(st => ({ label: SOURCES[st.source], action: () => startInstall(g, st) })));
}
async function startInstall(g, st) {
  Sfx.play('select');
  const local = st.source === 'local';
  toast(local ? `Starting the installer for ${g.name}…` : `Opening ${SOURCES[st.source]} to install ${g.name}…`);
  const ok = await api.install_owned(st.install);
  if (!ok) { Sfx.play('error'); toast(local ? `Couldn't start the installer for ${g.name}` : `Couldn't open ${SOURCES[st.source]}. Is it installed?`); return; }
  S.own.installing = Date.now();
  S.own.installingLocal = local ? g.name : null;
}
// Back from the store app: pick up anything that finished installing.
window.addEventListener('focus', async () => {
  if (!S.own.installing || Date.now() - S.own.installing < 5000) return;
  const localName = S.own.installingLocal;
  S.own.installing = 0;
  S.own.installingLocal = null;
  await loadLibrary();
  if (S.view === 'manage') openManage(true);
  else S.own.state = 'idle';
  // A game installed from a local installer belongs to no store, so nothing reports it:
  // look for it on this PC and offer to add it.
  if (localName) {
    const found = await api.find_games() || [];
    const key = localName.toLowerCase().replace(/[^a-z0-9]/g, '');
    const match = found.filter(c => {
      const n = c.name.toLowerCase().replace(/[^a-z0-9]/g, '');
      return n && (n === key || n.includes(key) || key.includes(n));
    });
    if (match.length) showPickList(match, '');
  }
});
function manageInput(action) {
  const O = S.own;
  if (action === 'b') { Sfx.play('back'); setView('home'); return; }
  if (action === 'y') { Sfx.play('select'); openManage(true); return; }
  if (action === 'lt' || action === 'rt') { setOwnStore(O.stores.findIndex(([k]) => k === O.store) + (action === 'rt' ? 1 : -1)); return; }
  if (action === 'up') focusManage('list', O.index - 1);
  else if (action === 'down') focusManage('list', O.index + 1);
  else if (action === 'a' && O.items[O.index]) installOwned(O.items[O.index]);
}

// ================================================================= views
function setView(v) {
  if (v === S.view) return;
  S.view = v;
  document.body.dataset.view = v;
  const tab = v === 'details' ? 'library' : v;  // a game's details page belongs to Game Management
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.view === tab));
  $('#view-home').classList.toggle('active', v === 'home' || v === 'details');
  $('#view-library').classList.toggle('active', v === 'library');
  $('#view-manage').classList.toggle('active', v === 'manage');
  if (v === 'library') { S.lib.zone = 'grid'; renderLibrary(true); renderDrives(); }
  else if (v === 'manage') openManage();
  else if (v === 'details') renderDetails();
  else { heroId = null; focusHome(S.home.index, true); }
  renderHints();
}
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => { Sfx.play('tab'); setView(t.dataset.view); }));

function currentGame() {
  if (S.view === 'home') return S.home.items[S.home.index] || null;
  if (S.view === 'details') return S.det.game;
  if (S.view === 'manage') return null;
  if (S.lib.zone === 'grid') return S.lib.items[S.lib.index] || null;
  return null;
}

// ================================================================= actions
function activate() {
  if (S.view === 'library' && S.lib.zone === 'filters') { openFilter(S.lib.filterIndex); return; }
  if (S.view === 'home' && S.home.zone === 'genres') { S.home.zone = 'row'; renderHomeGenres(); focusHome(S.home.index); return; }
  if (S.view === 'details') { runDetailAction(); return; }
  const g = currentGame();
  if (!g) return;
  if (S.view === 'library') { Sfx.play('select'); openDetails(g); return; }  // Game Management: the game's page first
  launch(g);
}

async function launch(g) {
  if (S.det.moving === g.id) { Sfx.play('error'); toast(`${g.name} is being moved`); return; }
  Sfx.play('launch');
  Music.stop(1.2);
  showLaunching(g);
  g._ptBefore = g.playtime;
  const res = await api.launch(g.id);
  if (!res || !res.ok) {
    hideLaunching();
    Sfx.play('error');
    toast(`Couldn't start ${g.name}${res && res.error ? ': ' + res.error : ''}`);
    return;
  }
  g.last_played = Date.now() / 1000;
}

function showLaunching(g) {
  S.launching = { id: g.id, at: Date.now() };
  const art = g.art || {};
  const el = $('#launching');
  el.classList.remove('leaving');
  el.querySelector('.launch-bg').style.backgroundImage = art.hero || art.header || art.portrait ? `url("${art.hero || art.header || art.portrait}")` : '';
  const brand = $('#launch-brand');
  el.classList.remove('dark-logo');
  brand.innerHTML = art.logo ? `<img src="${art.logo}">` : `<h1>${esc(g.name)}</h1>`;
  const img = brand.querySelector('img');
  if (img) {
    const check = () => el.classList.toggle('dark-logo', logoIsDark(img));  // light glow under logo and text
    if (img.complete && img.naturalWidth) check(); else img.onload = check;
  }
  launchState('starting');
  el.hidden = false;
}
// The launch screen stays up from Play until the launcher is back: over everything while the game
// starts, behind the game while it runs, and over everything again from the moment it closes.
function launchState(state) {
  S.launching.state = state;
  S.launching.since = Date.now();
  const g = S.byId[S.launching.id], name = g ? g.name : 'The game';
  $('#launching').dataset.state = state;
  $('#launch-status').textContent = {
    starting: `Starting ${name}`,
    store: 'Continue in the store app: it may need you to sign in or update',
    playing: `${name} is running`,
    returning: 'Returning home',
  }[state];
  renderLaunchHints();
}
// only seen when the user comes back here with the game (or the store app) still open
function renderLaunchHints() {
  const state = S.launching && S.launching.state;
  const list = state === 'playing' ? [['a', 'Back to the game'], ['b', 'Go to the launcher']]
    : state === 'store' ? [['a', 'Open the store app'], ['b', 'Go to the launcher']] : [];
  $('#launch-hints').innerHTML = list.map(([a, t]) => `<span class="hint">${glyph(a)}${t}</span>`).join('');
}
// Is a logo hard to read on dark art? Judged by its outline (where it meets the background) and how
// much of it is bright: Assetto Corsa (outline 95% dark, 0% bright), Portal (63%, 32%) and Forza Horizon 6
// (71%, 40%) are; Diablo IV (41% dark outline, dark shading inside bright letters) and logos with a
// dark stroke around a bright fill (Red Dead Redemption 2: 100%, 48%) aren't.
function logoIsDark(img) {
  try {
    const w = 128, h = Math.max(1, Math.round(w * img.naturalHeight / img.naturalWidth));
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(img, 0, 0, w, h);
    const d = ctx.getImageData(0, 0, w, h).data;
    const opaque = (x, y) => x >= 0 && y >= 0 && x < w && y < h && d[(y * w + x) * 4 + 3] >= 128;
    let n = 0, bright = 0, edge = 0, darkEdge = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (!opaque(x, y)) continue;
      const i = (y * w + x) * 4, lum = 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
      n++;
      if (lum > 110) bright++;
      if (!opaque(x + 1, y) || !opaque(x - 1, y) || !opaque(x, y + 1) || !opaque(x, y - 1)) {
        edge++;
        if (lum < 70) darkEdge++;
      }
    }
    return n > 0 && edge > 0 && darkEdge / edge >= 0.6 && bright / n < 0.45;
  } catch (e) { return false; }  // art from another site can't be read: leave it as it is
}
function hideLaunching(fade) {
  const el = $('#launching');
  S.launching = null;
  if (fade && !el.hidden) {
    el.classList.add('leaving');
    setTimeout(() => { if (!S.launching) el.hidden = true; }, 450);
  } else el.hidden = true;
  if (S.settings.music) Music.start();
}

async function toggleFavorite(g) {
  g.favorite = !g.favorite;
  Sfx.play('select');
  await api.set_favorite(g.id, g.favorite);
  document.querySelectorAll(`.tile[data-id="${CSS.escape(g.id)}"]`).forEach(el => paintTile(el, g));
  if (S.view === 'home') showGame(g, true);
  else if (filterActive(LIB_FILTERS[0])) renderLibrary(true);
  toast(g.favorite ? `Added ${g.name} to favorites` : `Removed ${g.name} from favorites`);
  renderHints();
}

function dropGame(g) {
  S.games = S.games.filter(x => x !== g);
  delete S.byId[g.id];
  renderHome();
  if (S.view === 'library') renderLibrary(true);
}
function gameOptions(g) {
  const items = [
    { label: 'Play', action: () => launch(g) },
    { label: g.favorite ? 'Remove from favorites' : 'Add to favorites', action: () => toggleFavorite(g) },
    { label: 'Difficulty', sub: ((DIFFICULTIES.find(([k]) => k === g.difficulty) || [])[1] || 'Not rated') + '  ›', action: () => difficultyMenu(g) },
  ];
  if (g.can_elevate) {
    items.push({ label: 'Always allow admin rights', sub: g.elevated ? 'On' : 'Off', action: () => toggleElevated(g) });
  }
  if (g.source !== 'steam' && STEAM.account && STEAM.account.linked) {
    items.push({ label: 'Show in Steam when playing', sub: g.steam_share ? 'On' : 'Off', action: () => {
      const ids = S.games.filter(x => x.steam_share && x.id !== g.id).map(x => x.id);
      if (!g.steam_share) ids.push(g.id);
      applyShare(ids, () => gameOptions(g));
    } });
  }
  items.push({ label: 'Fix artwork & details', sub: '›', action: () => fixGame(g) });
  items.push({ label: 'Uninstall', sub: '›', action: () => confirmUninstall(g) });
  if (g.source === 'custom') {
    items.push({ label: 'Remove from launcher', sub: 'Added by you', action: async () => {
      await api.remove_custom(g.id);
      dropGame(g);
      toast(`${g.name} removed`);
    } });
  } else {
    items.push({ label: 'Hide from launcher', sub: 'Undo from the menu', action: async () => {
      await api.hide_game(g.id);
      dropGame(g);
      toast(`${g.name} hidden`);
    } });
  }
  openModal(g.name, '', items);
}

// Wrong or missing box art, description or details: pick the right game from Steam's matches
// (or search another name), and everything is downloaded again from it.
async function fixGame(g, query) {
  const back = () => gameOptions(g);
  openModal(`Fix ${g.name}`, 'Searching Steam…', [{ label: 'Back', action: back }], { back });
  const [res, sg] = await Promise.all([api.fix_search(g.id, query || g.name), api.sgdb_status()]);
  if (!S.modal || $('#modal-title').textContent !== `Fix ${g.name}`) return;  // closed while searching
  const search = { input: true, label: 'Search', value: query || g.name, placeholder: 'Game name' };
  const items = [search,
    { label: 'Search again', sub: '›', action: () => fixGame(g, (search.value || '').trim() || g.name) },
    ...res.results.map(r => ({ label: r.name, detail: `Steam · app ${r.appid}`, sub: r.appid === res.current ? 'Current' : '',
      action: () => runFix(g, r.appid) })),
    { label: 'Download again as it is', detail: res.current ? 'Keeps the current match' : 'Looks the game up by its name', action: () => runFix(g, null) },
    { label: 'Artwork from SteamGridDB', detail: sg.has_key ? 'On: fills in logos and art the stores don\'t have' : 'Off: add a free key for logos and art the stores don\'t have',
      sub: '›', action: () => sgdbMenu(() => fixGame(g, query)) },
  ];
  const text = res.results.length
    ? 'Pick the game that matches. Its box art, description and details are downloaded again, and the launcher remembers your pick.'
    : 'No matches on Steam. Change the name and search again.';
  openModal(`Fix ${g.name}`, text, items, { back, wide: true });
  S.modal.index = res.results.length ? 2 : 0;
  renderModal();
}
async function runFix(g, appid) {
  if (!await api.fix_game(g.id, appid)) { Sfx.play('error'); toast(`Couldn't update ${g.name}`); return; }
  toast(`Downloading artwork and details for ${g.name}…`);
}

// Uninstalling goes through the game's store or its own uninstaller, which asks the user to confirm.
async function confirmUninstall(g) {
  const back = () => gameOptions(g);
  const plan = await api.uninstall_info(g.id);
  if (!plan) {
    openModal(`Uninstall ${g.name}`, "The launcher can't find an uninstaller for this game, or the folder it's in. Uninstall it from Windows Settings > Installed apps.",
      [{ label: 'Open Installed apps', action: () => api.open_settings_apps() }, { label: 'Back', action: back }], { back });
    return;
  }
  openModal(`Uninstall ${g.name}?`, plan.label, [
    { label: plan.how === 'folder' ? 'Open its folder' : plan.how === 'epic' ? 'Open Epic' : plan.how === 'xbox' ? 'Open Installed apps' : 'Uninstall',
      danger: plan.how !== 'folder', action: async () => {
        Sfx.play('select');
        if (!await api.uninstall_game(g.id)) { Sfx.play('error'); toast(`Couldn't start uninstalling ${g.name}`); return; }
        S.uninstalling = { game: g, at: Date.now() };
      } },
    { label: 'Cancel', action: back },
  ], { back });
  S.modal.index = 1;  // start on Cancel, so a double press of A can't uninstall
  renderModal();
}
// Back from an uninstaller: refresh, and for a game added by hand whose folder is gone, offer to remove it.
window.addEventListener('focus', async () => {
  const u = S.uninstalling;
  if (!u || Date.now() - u.at < 4000) return;
  S.uninstalling = null;
  await loadLibrary();
  S.own.state = 'idle';
  if (u.game.source === 'custom' && !await api.is_installed(u.game.id)) {
    openModal(`${u.game.name} was uninstalled`, 'It was added to the launcher by hand. Remove it from the launcher too?', [
      { label: 'Remove from launcher', primary: true, action: async () => { await api.remove_custom(u.game.id); dropGame(u.game); toast(`${u.game.name} removed`); } },
      { label: 'Keep it', action: () => {} },
    ]);
  }
});

// Games that ask "Do you want to allow this app to make changes?" on every start. Windows won't let
// anything answer that prompt for the user, but it does allow a one-time approval (see launcher/elevate.py).
function toggleElevated(g) {
  const on = !g.elevated;
  openModal(on ? 'Always allow admin rights?' : 'Stop allowing admin rights?',
    on ? `${g.name} will start with admin rights, without the Windows "make changes" prompt. Windows asks you one last time to approve this. Use a mouse, or press Alt+Y on a keyboard.`
       : `${g.name} will start normally again, and Windows may show its prompt when the game asks for admin rights.`,
    [
      { label: on ? 'Turn on' : 'Turn off', primary: true, action: async () => {
        toast('Waiting for the Windows prompt…');
        const res = await api.set_elevated(g.id, on);
        if (res && res.ok) {
          g.elevated = on;
          Sfx.play('select');
          toast(on ? `${g.name} will start without the prompt` : `${g.name} will start normally`);
        } else {
          Sfx.play('error');
          toast(`Not changed${res && res.error ? ': ' + res.error : ''}`);
        }
      } },
      { label: 'Cancel', action: () => {} },
    ]);
}

function difficultyMenu(g) {
  const choices = [...DIFFICULTIES, ['', 'Not rated']];
  openModal(`How hard is ${g.name}?`, 'Your own rating. Use it to filter Game Management.', choices.map(([k, label]) => ({
    label, sub: (g.difficulty || '') === k ? '●' : '',
    action: async () => {
      g.difficulty = k || null;
      await api.set_difficulty(g.id, k || null);
      showGame(g, true);
      if (S.view === 'library') renderLibrary(true);
    },
  })));
  S.modal.index = Math.max(0, choices.findIndex(([k]) => k === (g.difficulty || '')));
  renderModal();
}

// ================================================================= adding games
function addGamesMenu(back) {
  openModal('Add games', 'Store games (Steam, Epic, GOG, Xbox app) show up on their own. Use these for everything else.', [
    { label: 'Find games on this PC', detail: 'Looks in Games, Blizzard, Rockstar, EA and similar folders on every drive', action: findGames },
    { label: 'Scan a folder…', detail: 'Pick a folder that holds your games', action: scanFolder },
    { label: 'Browse for a game…', detail: 'Pick a program (.exe) or shortcut', action: browseGame },
  ], { wide: true, back });
}

async function findGames() {
  toast('Searching for games…');
  showPickList(await api.find_games(), 'on this PC');
}
async function scanFolder() {
  const found = await api.scan_folder();
  if (found === null) return;  // dialog cancelled
  showPickList(found, 'in that folder');
}

function showPickList(found, where) {
  if (!found || !found.length) {
    Sfx.play('error');
    toast(`No new games found ${where}`);
    return;
  }
  const addItem = { label: '', primary: true, action: async () => {
    const chosen = items.filter(it => it.check && it.checked).map(it => it.entry);
    if (!chosen.length) return;
    await addAndReload(chosen);
  } };
  const items = [addItem, ...found.map(c => ({ label: c.name, detail: c.rel || c.exe, check: true, checked: true, entry: c }))];
  const updateCount = () => {
    const n = items.filter(it => it.check && it.checked).length;
    addItem.label = n ? `Add ${n} game${n === 1 ? '' : 's'}` : 'Nothing selected';
  };
  updateCount();
  openModal(`Found ${found.length} game${found.length === 1 ? '' : 's'}`,
    'Untick anything that isn\'t a game, then add the rest.', items, { wide: true });
  S.modal.onChange = updateCount;
}

async function browseGame() {
  const entry = await api.browse_game();
  if (!entry) return;
  const nameItem = { input: true, label: 'Name', value: entry.name, placeholder: 'Game name' };
  openModal('Add a game', entry.exe || entry.uri, [
    nameItem,
    { label: 'Add to library', primary: true, action: async () => {
        const name = (nameItem.value || '').trim();
        if (!name) { Sfx.play('error'); toast('Give the game a name first'); return; }
        await addAndReload([Object.assign({}, entry, { name })]);
      } },
    { label: 'Cancel', action: () => {} },
  ], { wide: true });
  S.modal.index = 1;
  renderModal();
}

async function addAndReload(entries) {
  const added = await api.add_games(entries);
  await loadLibrary();
  Sfx.play('select');
  toast(added ? `Added ${added} game${added === 1 ? '' : 's'}. Fetching artwork…` : 'Those games are already in your library');
}

const onOff = v => (v ? 'On' : 'Off');
function toggleSetting(key, apply) {
  return item => {
    S.settings[key] = !S.settings[key];
    api.set_setting(key, S.settings[key]);
    item.sub = onOff(S.settings[key]);
    if (apply) apply(S.settings[key]);
    Sfx.play('select');
  };
}
// Main menu: a few sections, each opening its own page. B steps back to the menu, Menu closes it all.
const MAIN = ['games', 'stores', 'theme', 'display', 'audio', 'tv', 'exit', 'power'];
function mainMenu(from) {
  const back = id => () => mainMenu(id);
  const theme = (Themes.LIST.find(t => t.id === Themes.current) || {}).name;
  openModal('Menu', '', [
    { label: 'Game management', detail: 'Add games, refresh, hidden games', sub: '›', action: () => gamesMenu(back('games')) },
    { label: 'Stores', detail: 'Steam account and friends, Epic, Battle.net and the rest', sub: '›', action: () => storesMenu(back('stores')) },
    { label: 'Theme', detail: 'Look, music and boot screen', sub: theme + '  ›', action: () => themeMenu(back('theme')) },
    { label: 'Display', detail: 'Which screen the launcher uses', sub: '›', action: () => displayMenu(back('display')) },
    { label: 'Audio', detail: 'Music and sound effects', sub: '›', action: () => audioMenu(back('audio')) },
    { label: 'TV setup', detail: 'Switch display profiles with Setup Switcher', sub: '›', action: () => tvMenu(back('tv')) },
    { label: 'Exit to desktop', sep: true, action: () => exitToDesktop(back('exit')) },
    { label: 'PC power', detail: 'Sleep, restart or shut down', sub: '›', action: () => powerMenu(back('power')) },
  ], { wide: true });
  S.modal.index = Math.max(0, MAIN.indexOf(from));
  renderModal();
}
async function storesMenu(back, focusId) {
  const list = await api.get_stores();
  const self = id => () => storesMenu(back, id);
  const items = list.map(st => ({
    id: st.id,
    label: st.name,
    detail: !st.installed ? 'Not installed on this PC'
      : `${st.games} game${st.games === 1 ? '' : 's'} · ${st.scanned ? 'found automatically' : 'added from this PC'}`,
    sub: st.installed ? (st.on ? 'On' : 'Off') + '  ›' : '',
    action: () => storeMenu(st, self(st.id)),
  }));
  // the Steam account (friends, sharing what you play) sits right under Steam
  const at = list.findIndex(st => st.id === 'steam');
  items.splice(at + 1, 0, { id: 'steam-account', label: 'Steam account & friends',
    detail: STEAM.account && STEAM.account.linked ? `${STEAM.account.name} · ${friendsSummary()}` : 'Link your Steam account',
    sub: '›', action: () => steamMenu(self('steam-account')) });
  const folders = await api.get_installer_folders();
  const n = folders.reduce((t, f) => t + f.count, 0);
  items.push({ id: 'installers', label: 'Game installers',
    detail: folders.length ? `${folders.length} folder${folders.length === 1 ? '' : 's'} · ${n} installer${n === 1 ? '' : 's'}` : 'Folders of installers for games that aren\'t from a store',
    sub: '›', action: () => installerFolders(self('installers')) });
  openModal('Stores', 'Stores found on this PC. Steam, Epic, GOG and the Xbox app list their games on their own; the others need a search of this PC.', items, { wide: true, back });
  S.modal.index = Math.max(0, items.findIndex(it => it.id === focusId));
  renderModal();
}
// Folders of game installers: their games are listed on the Install Game page under Installers.
async function installerFolders(back, focusPath) {
  const folders = await api.get_installer_folders();
  const self = path => () => installerFolders(back, path);
  const items = folders.map(f => ({
    label: f.path.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || f.path,
    detail: (f.found ? `${f.count} installer${f.count === 1 ? '' : 's'}` : "Can't find this folder (is the drive connected?)") + ` · ${f.path}`,
    sub: 'Remove',
    action: () => openModal('Remove this folder?', `Installers in ${f.path} stop showing on the Install Game page. Nothing is deleted.`, [
      { label: 'Remove', action: async () => { await api.remove_installer_folder(f.path); S.own.state = 'idle'; toast('Folder removed'); installerFolders(back); } },
      { label: 'Cancel', action: self(f.path) },
    ], { back: self(f.path) }),
  }));
  items.push({ label: 'Add a folder…', detail: 'Each subfolder, or each installer file in it, counts as one game', primary: !folders.length,
    action: async () => {
      const f = await api.add_installer_folder();
      if (!f) return installerFolders(back);
      S.own.state = 'idle';
      toast(`${f.count} installer${f.count === 1 ? '' : 's'} found. They're on the Install Game page.`);
      installerFolders(back, f.path);
    } });
  openModal('Game installers',
    "Folders where you keep installers for games that don't come from a store (GOG offline installers, discs, other downloads). Games not yet installed are listed on the Install Game page, where A runs the installer.",
    items, { wide: true, back });
  S.modal.index = Math.max(0, folders.findIndex(f => f.path === focusPath));
  renderModal();
}
function storeMenu(st, back) {
  if (!st.installed) {
    openModal(st.name, `${st.name} isn't installed on this PC. Install it from its website, then come back here.`,
      [{ label: 'Back', action: back }], { back });
    return;
  }
  const text = st.scanned
    ? `Games you install with ${st.name} show up on their own.` + (st.owned ? " Games you own but haven't installed are listed on the Install Game page." : '')
    : `${st.name} doesn't share its list of games, so the launcher finds them by searching this PC's game folders.`;
  const items = [
    { label: 'Show its games', detail: 'Off hides them everywhere in the launcher. Nothing is uninstalled.',
      sub: onOff(st.on), keepOpen: true, action: async item => {
        st.on = !st.on;
        item.sub = onOff(st.on);
        Sfx.play('select');
        await api.set_store(st.id, st.on);
        S.own.state = 'idle';  // the Install Game list changes too
        await loadLibrary();
        toast(st.on ? `${st.name} games are back` : `${st.name} games are hidden`);
      } },
    { label: `Open ${st.name}`, detail: 'Sign in, install or update games', action: async () => {
        toast(`Opening ${st.name}…`);
        if (!await api.open_store(st.id)) { Sfx.play('error'); toast(`Couldn't open ${st.name}`); }
      } },
  ];
  if (!st.scanned) items.push({ label: 'Find its games on this PC', detail: 'Searches the usual game folders on every drive', action: findGames });
  openModal(st.name, text, items, { wide: true, back });
}
// First launch: say what was found, and point at the stores that need a search.
async function showWelcome() {
  api.set_setting('welcomed', true);
  S.settings.welcomed = true;
  const list = (await api.get_stores()).filter(st => st.installed);
  const names = a => a.length > 1 ? a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1] : a.join('');
  const auto = list.filter(st => st.scanned && st.games).map(st => st.name);
  const manual = list.filter(st => !st.scanned).map(st => st.name);
  let text = S.games.length ? `Found ${S.games.length} game${S.games.length === 1 ? '' : 's'}${auto.length ? ' from ' + names(auto) : ''}.` : 'No games found yet.';
  if (manual.length) text += ` ${names(manual)} ${manual.length === 1 ? "doesn't" : "don't"} share ${manual.length === 1 ? 'its' : 'their'} game lists, so search this PC to add those games.`;
  const items = [
    { label: 'Search this PC for games', detail: 'Battle.net, EA, Ubisoft, Rockstar and other games in the usual folders', action: findGames },
    { label: 'Review stores', detail: 'See which stores were found and turn them on or off', action: () => storesMenu(showWelcome2) },
    { label: 'Start playing', action: () => {} },
  ];
  if (!manual.length) items.shift();
  openModal('Welcome to PC Console Turbo GT', text, items, { wide: true });
  function showWelcome2() { openModal('Welcome to PC Console Turbo GT', text, items, { wide: true }); }
}
function gamesMenu(back) {
  const self = () => gamesMenu(back);
  openModal('Game management', '', [
    { label: 'Add games', detail: 'Find games on this PC, scan a folder or pick a program', sub: '›', action: () => addGamesMenu(self) },
    { label: 'Refresh library', detail: 'Look for newly installed or removed games', action: () => loadLibrary(true) },
    { label: 'Show hidden games', detail: 'Bring back every game you hid', action: async () => { await api.unhide_all(); loadLibrary(); toast('Hidden games are back'); } },
  ], { wide: true, back });
}
// SteamGridDB fills in the logos, box art and backgrounds no store provides, with the user's own free key.
async function sgdbMenu(back) {
  const st = await api.sgdb_status();
  const self = () => sgdbMenu(back);
  const key = { input: true, label: 'SteamGridDB API key', value: '', placeholder: st.has_key ? 'Saved. Paste a new key to replace it' : 'Paste your key here' };
  const items = [
    key,
    { label: 'Save key', action: async () => {
      if (!key.value.trim()) { toast('Paste a key first'); self(); return; }
      toast('Checking the key with SteamGridDB…');
      const r = await api.set_sgdb_key(key.value);
      if (!r.ok) { Sfx.play('error'); openModal('Key not saved', r.error, [{ label: 'Back', action: self }], { back: self }); return; }
      toast(r.looking ? `Key saved. Looking up art for ${r.looking} game${r.looking === 1 ? '' : 's'}…` : 'Key saved');
      self();
    } },
    { label: 'Get a key', detail: 'Opens steamgriddb.com in your browser: sign in, then Preferences > API', action: () => api.open_sgdb() },
  ];
  if (st.has_key) items.push({ label: 'Remove key', action: async () => { await api.set_sgdb_key(''); toast('Key removed'); self(); } });
  openModal('Artwork from SteamGridDB', 'SteamGridDB is a community art site with logos, box art and backgrounds for nearly every game. ' +
    (st.has_key ? 'Your key is saved: games missing art get it from there.' : 'With a free API key from your account there, the launcher fills in whatever the stores don\'t provide. The key stays on this PC.'),
    items, { back, wide: true });
}
function audioMenu(back) {
  const cap = s => s[0].toUpperCase() + s.slice(1);
  openModal('Audio', '', [
    { label: 'Music', sub: onOff(S.settings.music), keepOpen: true, action: toggleSetting('music', v => { Music.enabled = v; }) },
    { label: 'Music volume', sub: cap(S.settings.music_level), keepOpen: true, action: item => {
        const L = Music.LEVELS;
        S.settings.music_level = L[(L.indexOf(S.settings.music_level) + 1) % L.length];
        Music.level = S.settings.music_level;
        api.set_setting('music_level', S.settings.music_level);
        item.sub = cap(S.settings.music_level);
        Sfx.play('select');
      } },
    { label: 'Sound effects', sub: onOff(S.settings.sounds), keepOpen: true, action: toggleSetting('sounds', v => { Sfx.enabled = v; }) },
  ], { back });
}
// ================================================================= Setup Switcher (TV / desk profiles)
// The separate Setup Switcher tool keeps display and audio profiles (TV, NoTV). The launcher offers
// the TV one when it opens and the desk one when exiting to the desktop, and can switch on request.
function switchTo(name) {
  toast(`Switching to ${name}… the screens may go dark for a moment`);
  Sfx.play('select');
  api.switcher_apply(name);
}
// Asked before the boot screen, on a plain screen. Resolves once the launcher can go on: straight
// away if there's nothing to ask, else when it's answered and any switch has finished.
async function offerTvSetup(info) {
  const sw = await info;
  if (!sw || !sw.available || sw.error || !sw.ask_start || !sw.tv || sw.current === sw.tv) return;
  let yes = false;
  await new Promise(resolve => {
  openModal(`Switch to ${sw.tv}?`, `Setup Switcher's ${sw.tv} profile isn't on${sw.current ? ` (${sw.current} is)` : ''}. Switch before starting? The screens go dark for a few seconds, then the launcher opens on the main display.`, [
    { label: `Switch to ${sw.tv}`, primary: true, action: () => { yes = true; } },
    { label: 'Not now', action: () => {} },
    { label: "Don't ask when opening", detail: 'You can turn it back on in Menu > TV setup', action: () => api.set_switcher('ask_start', false) },
  ], { onClose: () => queueMicrotask(resolve) });  // however it's closed; the choice's action runs first
  });
  if (!yes) return;
  $('#curtain-text').textContent = `Switching to ${sw.tv}…`;
  const res = await new Promise(resolve => {
    S.onSwitched = resolve;
    setTimeout(() => resolve({ ok: false, name: sw.tv, warnings: ['Setup Switcher took too long'] }), 110000);  // never stay stuck here
    api.switcher_apply(sw.tv).then(ok => { if (!ok) resolve({ ok: false, name: sw.tv, warnings: ["Setup Switcher wasn't found"] }); },
      e => resolve({ ok: false, name: sw.tv, warnings: [String(e)] }));
  });
  S.onSwitched = null;
  $('#curtain-text').textContent = '';
  return res;
}
function switchResult(data) {
  if (data.ok) { toast(`${data.name} is on`); return; }
  Sfx.play('error');
  toast(`${data.name} didn't fully apply${data.warnings && data.warnings.length ? ': ' + data.warnings[data.warnings.length - 1] : ''}`);
}
async function exitToDesktop(back) {
  const sw = await api.switcher_info().catch(() => null);
  if (!sw || !sw.available || sw.error || !sw.ask_exit || !sw.desk || sw.current === sw.desk) { api.power('exit'); return; }
  openModal('Exit to desktop', `Switch back to ${sw.desk} as well?`, [
    { label: `Exit and switch to ${sw.desk}`, primary: true, action: () => api.power('exit', sw.desk) },
    { label: 'Just exit', action: () => api.power('exit') },
    { label: 'Cancel', action: () => back && back() },
  ], { back });
}
async function tvMenu(back) {
  const sw = await api.switcher_info();
  const self = () => tvMenu(back);
  if (!sw.available) {
    openModal('TV setup', "Setup Switcher wasn't found. It's expected in a setup-switcher folder next to this launcher's folder, with its cli.py.", [{ label: 'Back', action: back }], { back });
    return;
  }
  if (sw.error) {
    openModal('TV setup', `Setup Switcher didn't answer: ${sw.error}`, [{ label: 'Back', action: back }], { back });
    return;
  }
  const pick = (key, title) => () => openModal(title, '', sw.profiles.map(n => ({
    label: n, sub: n === sw[key] ? '●' : '', action: async () => { await api.set_switcher(key, n); self(); },
  })), { back: self });
  const toggle = key => item => { sw[key] = !sw[key]; item.sub = onOff(sw[key]); api.set_switcher(key, sw[key]); Sfx.play('select'); };
  openModal('TV setup', `Profiles from Setup Switcher. On now: ${sw.current || 'none of them (the layout matches no profile)'}.`, [
    ...sw.profiles.map(n => ({ label: `Switch to ${n}`, sub: n === sw.current ? 'On now' : '', action: () => { if (n !== sw.current) switchTo(n); } })),
    { label: `Offer ${sw.tv || 'the TV profile'} when opening`, sub: onOff(sw.ask_start), keepOpen: true, sep: true, action: toggle('ask_start') },
    { label: `Offer ${sw.desk || 'the desk profile'} when exiting to desktop`, sub: onOff(sw.ask_exit), keepOpen: true, action: toggle('ask_exit') },
    { label: 'TV profile', sub: (sw.tv || '–') + '  ›', action: pick('tv', 'Which profile is the TV one?') },
    { label: 'Desk profile', sub: (sw.desk || '–') + '  ›', action: pick('desk', 'Which profile is the desk one?') },
  ], { back });
}

function powerMenu(back) {
  const self = () => powerMenu(back);
  openModal('PC power', '', [
    { label: 'Sleep', action: () => confirmPower('sleep', 'Put the PC to sleep?', self) },
    { label: 'Restart', danger: true, action: () => confirmPower('restart', 'Restart the PC?', self) },
    { label: 'Shut down', danger: true, action: () => confirmPower('shutdown', 'Shut down the PC?', self) },
  ], { back });
}
async function displayMenu(back) {
  const displays = await api.list_displays();
  if (!displays.length) { toast('No displays found'); return; }
  const main = {
    label: 'Always open on the main display', detail: 'The one set as main in Windows display settings',
    sub: onOff(S.settings.display_main), keepOpen: true,
    action: item => { toggleSetting('display_main')(item); refreshText(); },
  };
  const refreshText = () => {
    $('#modal-text').textContent = S.settings.display_main
      ? 'Choose where the launcher appears now. It always opens on the main display.'
      : 'Choose where the launcher appears. It will open there next time too.';
  };
  const items = displays.map((d, i) => ({
    label: d.name + (d.primary ? ' (main)' : ''),
    sub: (d.current ? '● ' : '') + `${d.width}×${d.height}`,
    action: async () => {
      if (d.current) return;
      toast(`Moving to ${d.name}…`);
      const ok = await api.move_to_display(d.device);
      if (!ok) { Sfx.play('error'); toast(`Couldn't move to ${d.name}`); }
    },
  }));
  items.push({ ...main, sep: true });
  openModal('Display', '', items, { back });
  refreshText();
  S.modal.index = Math.max(0, displays.findIndex(d => d.current));
  renderModal();
}

function confirmPower(action, question, back) {
  openModal(question, 'Unsaved progress in open games will be lost.', [
    { label: 'Cancel', action: () => back && back() },
    { label: 'Yes', danger: true, action: () => api.power(action) },
  ], { back });
}

// ================================================================= modal
// Item kinds: plain action { label, sub?, action }, checkbox { check: true, checked },
// text field { input: true, value, placeholder }, plus flags keepOpen / danger / sep / detail.
function openModal(title, text, items, opts = {}) {
  S.modal = { items, index: 0, back: opts.back, onClose: opts.onClose };
  $('#modal-title').textContent = title;
  $('#modal-text').textContent = text;
  $('#modal').classList.toggle('wide', !!opts.wide);
  $('#modal').classList.toggle('popdown', !!opts.popdown);
  if (opts.popdown) {  // hang the panel under the element it belongs to (the Steam profile, top right)
    const r = opts.popdown.getBoundingClientRect(), m = $('#modal').style;
    m.setProperty('--pd-top', `${r.bottom + 12}px`);
    m.setProperty('--pd-right', `${Math.max(16, innerWidth - r.right - 8)}px`);
    m.setProperty('--pd-caret', `${Math.max(16, Math.min(r.width / 2, 120))}px`);
  }
  renderModal();
  $('#modal').hidden = false;
  Sfx.play('open');
  renderHints();
}
function renderModal() {
  const box = $('#modal-items');
  box.innerHTML = '';
  S.modal.items.forEach((it, i) => {
    const focused = i === S.modal.index;
    if (it.input) {
      const wrap = document.createElement('label');
      wrap.className = 'mi field' + (focused ? ' focused' : '');
      wrap.innerHTML = `<span class="field-label">${esc(it.label)}</span>`;
      const inp = document.createElement('input');
      inp.type = 'text';
      inp.value = it.value || '';
      inp.placeholder = it.placeholder || '';
      inp.spellcheck = false;
      inp.addEventListener('input', () => { it.value = inp.value; });
      inp.addEventListener('focus', () => { if (S.modal && S.modal.index !== i) { S.modal.index = i; renderModal(); } });
      wrap.appendChild(inp);
      box.appendChild(wrap);
      if (focused) setTimeout(() => { inp.focus(); inp.setSelectionRange(inp.value.length, inp.value.length); });
      return;
    }
    const b = document.createElement('button');
    b.className = 'mi' + (it.danger ? ' danger' : '') + (it.sep ? ' sep' : '') + (it.primary ? ' primary' : '') +
      (it.check ? ' check' : '') + (focused ? ' focused' : '');
    const box_ = it.check ? `<span class="box${it.checked ? ' on' : ''}">${it.checked ? '✓' : ''}</span>` : '';
    const label = it.detail
      ? `<span class="two">${esc(it.label)}<small>${esc(it.detail)}</small></span>`
      : `<span>${esc(it.label)}</span>`;
    const main = 'icon' in it
      ? `<span class="mi-main"><span class="mi-av ${esc(it.iconState || '')}">${it.icon ? `<img src="${esc(it.icon)}" alt="">` : ''}</span>${label}</span>`
      : label;
    b.innerHTML = box_ + main + (it.sub ? `<span class="sub">${esc(it.sub)}</span>` : '');
    bindPointer(b, () => { S.modal.index = i; renderModal(); }, () => modalSelect());
    box.appendChild(b);
  });
  if (!S.modal.items[S.modal.index]?.input && document.activeElement && document.activeElement.tagName === 'INPUT') {
    document.activeElement.blur();
  }
  const f = box.children[S.modal.index];
  if (f) f.scrollIntoView({ block: 'nearest' });
}
function closeModal() {
  if (document.activeElement && document.activeElement.tagName === 'INPUT') document.activeElement.blur();
  const onClose = S.modal && S.modal.onClose;
  S.modal = null;
  $('#modal').hidden = true;
  renderHints();
  if (onClose) onClose();
}
function modalSelect() {
  const it = S.modal.items[S.modal.index];
  if (it.input) {  // Enter / A in a text field moves on to the next item
    S.modal.index = Math.min(S.modal.index + 1, S.modal.items.length - 1);
    Sfx.play('move'); renderModal();
    return;
  }
  if (it.check) {
    it.checked = !it.checked;
    Sfx.play('move');
    if (S.modal.onChange) S.modal.onChange();
    renderModal();
    return;
  }
  if (it.keepOpen) { it.action(it); renderModal(); return; }
  Sfx.play('select');
  closeModal();
  it.action(it);
}
$('#modal').addEventListener('click', ev => { if (ev.target.id === 'modal') { Sfx.play('back'); closeModal(); } });

// ================================================================= toast
let toastTimer;
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.hidden = false;
  t.style.animation = 'none'; void t.offsetWidth; t.style.animation = '';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}

// ================================================================= input routing
Input.on(action => {
  if (skipBoot) { skipBoot(); return; }
  if (S.launching) {
    const state = S.launching.state;
    if (action === 'b' && state !== 'returning') { Sfx.play('back'); hideLaunching(); api.leave_splash(); }
    else if (action === 'a' && (state === 'playing' || state === 'store')) { Sfx.play('select'); api.resume_game(); }
    return;
  }
  if (S.modal) {
    const n = S.modal.items.length;
    if (action === 'up' || action === 'down') {
      S.modal.index = (S.modal.index + (action === 'up' ? -1 : 1) + n) % n;
      Sfx.play('move'); renderModal();
    } else if (action === 'a') modalSelect();
    else if (action === 'b' && S.modal.back) { Sfx.play('back'); const back = S.modal.back; closeModal(); back(); }
    else if (action === 'b' || action === 'menu') { Sfx.play('back'); closeModal(); }
    else if (action === 'view' && S.modal.friends) { Sfx.play('back'); closeModal(); }  // the same button closes it
    return;
  }
  if (document.body.classList.contains('booting')) return;  // the launcher isn't on screen yet
  if (action === 'menu') return mainMenu();
  if (action === 'view') return openProfile();
  if (action === 'lb' || action === 'rb') {
    const order = ['home', 'library', 'manage'];
    const next = order[order.indexOf(S.view === 'details' ? 'library' : S.view) + (action === 'rb' ? 1 : -1)];
    if (next) { Sfx.play('tab'); setView(next); }
    return;
  }
  if (S.view === 'manage') return manageInput(action);
  if (S.view === 'details') return detailsInput(action);
  if (!S.games.length) return;

  if (S.view === 'home') {
    const H = S.home;
    if (action === 'lt' || action === 'rt') {  // triggers: previous / next genre, the row follows right away
      const gi = H.genres.findIndex(([k]) => k === H.genre);
      setHomeGenre(gi + (action === 'rt' ? 1 : -1));
      return;
    }
    if (action === 'left') focusHome(H.index - 1);
    else if (action === 'right') focusHome(H.index + 1);
    else if (action === 'a') activate();
    else if (action === 'x' && currentGame()) gameOptions(currentGame());
    else if (action === 'y' && currentGame()) toggleFavorite(currentGame());
    return;
  }

  // library
  const L = S.lib;
  if (action === 'b') { Sfx.play('back'); setView('home'); return; }
  if (L.zone === 'filters') {
    if (action === 'left') focusLib('filters', L.filterIndex - 1);
    else if (action === 'right') focusLib('filters', L.filterIndex + 1);
    else if (action === 'down') focusLib('grid', 0);
    else if (action === 'a') openFilter(L.filterIndex);
    else if (action === 'x' && LIB_FILTERS.some(filterActive)) clearFilters();
    return;
  }
  const cols = gridColumns();
  if (action === 'left') { if (L.index % cols) focusLib('grid', L.index - 1); }
  else if (action === 'right') { if (L.index % cols < cols - 1 && L.index + 1 < L.items.length) focusLib('grid', L.index + 1); }
  else if (action === 'up') {
    if (L.index < cols) focusLib('filters', L.filterIndex);
    else focusLib('grid', L.index - cols);
  }
  else if (action === 'down') { if (L.index + cols < L.items.length) focusLib('grid', L.index + cols); else if (Math.floor(L.index / cols) < Math.floor((L.items.length - 1) / cols)) focusLib('grid', L.items.length - 1); }
  else if (action === 'a') activate();
  else if (action === 'x' && currentGame()) gameOptions(currentGame());
  else if (action === 'y' && currentGame()) toggleFavorite(currentGame());
});

// ================================================================= Steam account & friends
// The account Steam signs in with on this PC shows in the top right. With a Steam Web API key,
// friends show live: playing, online, away or offline (see launcher/steamlink.py).
const STEAM = { account: null, me: null, friends: [], live: false, error: null };
async function refreshSteam(fresh) {
  STEAM.account = await api.steam_account().catch(() => null);
  if (!STEAM.account || !STEAM.account.linked) { $('#me').hidden = true; return; }
  const f = await api.steam_friends(!!fresh).catch(() => null) || {};
  STEAM.friends = f.friends || []; STEAM.live = !!f.live; STEAM.me = f.me || null; STEAM.error = f.ok === false ? f.error : null;
  paintMe();
}
const isOn = f => f.state === 'game' || f.state === 'online' || f.state === 'away';
function friendsSummary() {
  if (!STEAM.account || !STEAM.account.linked) return 'Needs Steam on this PC';
  if (!STEAM.live) return `${STEAM.friends.length} from your Steam account`;
  const n = STEAM.friends.filter(isOn).length, playing = STEAM.friends.filter(f => f.state === 'game').length;
  return n ? `${n} online${playing ? ` · ${playing} playing` : ''}` : 'No friends online';
}
function paintMe() {
  const a = STEAM.account, me = STEAM.me, el = $('#me');
  el.hidden = false;
  const img = el.querySelector('img'), src = (me && me.avatar) || a.avatar || '';
  if (img.getAttribute('src') !== src) img.setAttribute('src', src);
  el.querySelector('.me-name').textContent = (me && me.name) || a.name;
  const status = me && me.game ? `Playing ${me.game}` : STEAM.live ? friendsSummary() : STEAM.error ? 'Steam: friends unavailable' : 'Steam';
  el.querySelector('.me-status').textContent = status;
  el.dataset.state = me ? me.state : 'online';
}
setInterval(() => { if (!document.hidden) refreshSteam(); }, 60000);
// The profile, top right: click it, or press View (Share/Create on PlayStation, − on Switch pads, P on a keyboard).
function openProfile() {
  if ($('#me').hidden) return;  // no Steam account on this PC
  if (S.modal && S.modal.friends && $('#modal').classList.contains('popdown')) { Sfx.play('back'); closeModal(); return; }
  friendsMenu(null, true);
}
$('#me').addEventListener('click', openProfile);

// From the menu (back given) the list opens as a dialog; from the profile in the top right, as a
// drop-down under it, showing what's known straight away and refreshing in the background.
async function friendsMenu(back, pop) {
  const anchor = pop ? $('#me') : null;
  const show = () => {
    const self = () => friendsMenu(back, pop);
    if (!STEAM.account || !STEAM.account.linked) {
      openModal('Friends', 'Sign in to Steam on this PC to see your friends here.', [{ label: 'Back', action: back || (() => {}) }], { back, popdown: anchor });
      return;
    }
    const items = STEAM.friends.map(f => ({ label: f.name, detail: f.status || '',
      icon: f.avatar || '', iconState: f.state || '', sub: '›', action: () => friendMenu(f, self) }));
    if (!items.length) items.push({ label: 'No friends to show', action: self });
    if (!STEAM.live && !STEAM.error) items.push({ label: 'Add a Steam Web API key', detail: 'To see who is online and what they are playing', sub: '›', action: () => steamMenu(self) });
    items.push({ label: 'Open Steam friends', detail: 'The friends list in Steam itself', action: () => api.steam_open('friends') });
    if (pop) items.push({ label: 'Steam account & friends', detail: 'Key, and showing your games in Steam', sub: '›', action: () => steamMenu(self) });
    const text = STEAM.error || (STEAM.live ? friendsSummary() + (pop ? '' : '.') : 'People from your Steam account, as Steam remembers them on this PC. Add a Steam Web API key to see who is online and what they are playing.');
    const keep = S.modal && S.modal.friends ? S.modal.index : 0;
    openModal(pop ? (STEAM.me && STEAM.me.name) || STEAM.account.name : 'Friends', text, items, { back, wide: !pop, popdown: anchor });
    S.modal.friends = true;
    S.modal.index = Math.min(keep, items.length - 1);
    renderModal();
  };
  if (pop && STEAM.account) show();
  else openModal('Friends', 'Loading…', [{ label: 'Back', action: back || (() => {}) }], { back, wide: !pop, popdown: anchor });
  const before = S.modal;
  await refreshSteam(true);
  if (S.modal && (S.modal === before || S.modal.friends) && !$('#modal').hidden) show();  // still open: show the fresh list
}
function friendMenu(f, back) {
  openModal(f.name, f.status || '', [
    { label: 'Send a message', detail: 'Opens the chat in Steam', action: () => api.steam_open('chat', f.steamid) },
    { label: 'View profile', detail: 'Opens their profile in Steam', action: () => api.steam_open('profile', f.steamid) },
    { label: 'Back', action: back },
  ], { back });
}
async function steamMenu(back) {
  const a = await api.steam_account();
  const self = () => steamMenu(back);
  if (!a.linked) {
    openModal('Steam account', a.installed ? 'Sign in to Steam on this PC, then come back here.' : "Steam isn't installed on this PC.", [{ label: 'Back', action: back }], { back });
    return;
  }
  const key = { input: true, label: 'Steam Web API key', value: '', placeholder: a.has_key ? 'Saved. Paste a new key to replace it' : 'Paste your key here' };
  const items = [
    key,
    { label: 'Save key', action: async () => {
      if (!key.value.trim()) { toast('Paste a key first'); self(); return; }
      toast('Checking the key with Steam…');
      const r = await api.set_steam_key(key.value);
      if (!r.ok) { Sfx.play('error'); openModal('Key not saved', r.error, [{ label: 'Back', action: self }], { back: self }); return; }
      toast('Steam friends linked');
      await refreshSteam(true);
      self();
    } },
    { label: 'Get a key', detail: 'Opens steamcommunity.com/dev/apikey in your browser', action: () => api.steam_open('apikey') },
  ];
  if (a.has_key) items.push({ label: 'Remove key', detail: 'Friends show without their status', action: async () => { await api.set_steam_key(''); toast('Key removed'); await refreshSteam(true); self(); } });
  items.push({ label: 'Show non-Steam games in Steam', detail: 'So friends see what you play outside Steam too', sub: '›', action: () => shareMenu(self) });
  items.push({ label: 'Friends', detail: friendsSummary(), sub: '›', action: () => friendsMenu(self) });
  const text = `Linked to ${a.name}, the account Steam signs in with on this PC. ` + (a.has_key
    ? 'Friends show live status.'
    : "To see who's online and what they play, create a Steam Web API key for your account (any domain name works) and paste it here. It stays on this PC. Your Steam friends list must be public.");
  openModal('Steam account', text, items, { back, wide: true });
  S.modal.index = a.has_key ? items.length - 2 : 0;
  renderModal();
}
async function shareMenu(back) {
  const r = await api.steam_share_list();
  const items = r.games.map(g => ({ id: g.id, label: g.name, check: true, checked: g.shared,
    detail: g.own ? 'Uses your own Steam shortcut' : 'The launcher adds a Steam shortcut' }));
  items.unshift({ label: 'Save', primary: true, action: () => applyShare(items.filter(i => i.check && i.checked).map(i => i.id), back) });
  openModal('Show in Steam when playing',
    'Ticked games start through Steam, so your friends see "In non-Steam game" with its name. Steam games always show.',
    items, { back, wide: true });
}
async function applyShare(ids, back, confirmed) {
  if (confirmed) toast('Restarting Steam…');
  const r = await api.set_steam_share(ids, !!confirmed);
  if (r.needs_restart) {
    openModal('Restart Steam?', `Steam has to close for a moment while ${r.count === 1 ? 'a shortcut is' : `${r.count} shortcuts are`} added, then it starts again on its own. Close any game running from Steam first.`, [
      { label: 'Restart Steam', primary: true, action: () => applyShare(ids, back, true) },
      { label: 'Not now', action: back || (() => {}) },
    ], { back });
    return;
  }
  if (!r.ok) { Sfx.play('error'); toast(r.error || 'Couldn\'t change that'); return; }
  S.games.forEach(g => { g.steam_share = r.shared.includes(g.id); });
  toast(r.shared.length ? `${r.shared.length} game${r.shared.length === 1 ? '' : 's'} show in Steam when you play` : 'No non-Steam games show in Steam');
  if (back) back();
}

// ================================================================= clock & cursor
function tick() {
  $('#clock').textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}
setInterval(tick, 5000); tick();

let cursorTimer;
window.addEventListener('mousemove', () => {
  document.body.classList.remove('cursor-hidden');
  clearTimeout(cursorTimer);
  cursorTimer = setTimeout(() => document.body.classList.add('cursor-hidden'), 2500);
});
document.body.classList.add('cursor-hidden');

// ================================================================= boot
async function loadLibrary(rescan) {
  const data = await api.get_library(!!rescan);
  S.games = data.games;
  S.byId = Object.fromEntries(S.games.map(g => [g.id, g]));
  S.settings = Object.assign({ sounds: true, music: true, music_level: 'medium', boot: true, theme: 'turbo' }, data.settings);
  Sfx.enabled = S.settings.sounds;
  Music.level = S.settings.music_level;
  if (Themes.current !== S.settings.theme || !document.body.dataset.themed) {
    Themes.apply(S.settings.theme);
    document.body.dataset.themed = '1';
  }
  $('#empty').hidden = S.games.length > 0;
  renderHome();
  if (S.view === 'library') renderLibrary(true);
  if (S.view === 'details' && S.det.game) {  // the game's page shows the refreshed game, or goes back if it's gone
    const fresh = S.byId[S.det.game.id];
    if (!fresh) setView('library');
    else if (fresh !== S.det.game) { S.det.game = fresh; S.det.info = null; renderDetails(); }
  }
  if (rescan) toast(`Games refreshed: ${S.games.length} games`);
}

// Boot screen of the active theme: ~3s, skippable with any button.
let skipBoot = null;
async function playBoot() {
  const b = Themes.boot();
  skipBoot = b.skip;
  await b.done;
  skipBoot = null;
}

function themeMenu(back) {
  const items = Themes.LIST.map(t => ({
    label: t.name, detail: t.era, sub: t.id === Themes.current ? '●' : '',
    action: async () => {
      if (t.id === Themes.current) return;
      S.settings.theme = t.id;
      api.set_setting('theme', t.id);
      Themes.apply(t.id);
      renderHints();
      await playBoot();  // show off the new boot screen + jingle
    },
  }));
  items.push({ label: 'Boot animation', detail: 'Play the boot screen when the launcher starts', sep: true,
    sub: onOff(S.settings.boot), keepOpen: true, action: toggleSetting('boot') });
  openModal('Theme', 'Changes the menus, the music and the boot screen.', items, { wide: true, back });
  S.modal.index = Math.max(0, Themes.LIST.findIndex(t => t.id === Themes.current));
  renderModal();
}

(async () => {
  document.body.dataset.view = 'home';
  document.querySelector('.tab[data-view="home"]').classList.add('active');
  $('#view-home').classList.add('active');
  api = await whenApi();
  const libReady = loadLibrary(false);
  refreshSteam();
  const setup = api.switcher_info().catch(() => null);  // asked for early: it takes about half a second
  const settings = await libReady.then(() => S.settings, () => S.settings);
  // before anything of the launcher shows, so it starts once, on the right screen
  const switched = settings.welcomed ? await offerTvSetup(setup) : null;
  if (settings.boot !== false) await playBoot();
  renderHints();
  document.body.classList.remove('booting');
  Music.enabled = S.settings.music;
  if (!S.settings.welcomed) showWelcome();
  if (switched && !switched.ok) switchResult(switched);
})();
