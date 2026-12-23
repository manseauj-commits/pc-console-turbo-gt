"""Started by Steam, from a shortcut the launcher added, so Steam can show friends a non-Steam game.

    pythonw steamrun.py <game id>

Starts the game the way the launcher does, then keeps running until the game closes: Steam shows
"In non-Steam game" for as long as this process lives. The game's launch details are saved by the
launcher in data/steam/games/ when sharing is turned on (and refreshed on every library scan).
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from launcher import elevate, winsys  # noqa: E402


def main():
    if len(sys.argv) < 2:
        return
    gid = sys.argv[1]
    path = os.path.join(ROOT, 'data', 'steam', 'games', re.sub(r'[^A-Za-z0-9_-]+', '_', gid) + '.json')
    try:
        with open(path, encoding='utf-8') as f:
            spec = json.load(f)
    except (OSError, ValueError):
        return
    t0 = time.time()
    if spec.get('elevated') and elevate.exists(gid):
        elevate.run(gid)
    else:
        winsys.launch(spec['launch'])
    session = winsys.GameSession(spec.get('install_dir'), lambda: None, lambda secs: None, lambda hwnd: None, t0)
    while winsys.GameSession.current is session:
        time.sleep(2)


if __name__ == '__main__':
    main()
