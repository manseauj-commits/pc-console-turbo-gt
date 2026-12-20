r"""Rebuild assets/icon.ico (and ui/icon.png) from ui/logo.svg.

Needs Pillow (pip install pillow) and Microsoft Edge, which renders the SVG.
Run: .venv\Scripts\python tools\make_icon.py
"""
import glob
import os
import subprocess
import tempfile
import time

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SVG = os.path.join(ROOT, 'ui', 'logo.svg')
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def edge():
    for p in glob.glob(r'C:\Program Files*\Microsoft\Edge\Application\msedge.exe'):
        return p
    raise SystemExit('Microsoft Edge not found')


def render(size, out):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        html = os.path.join(tmp, 'icon.html')
        with open(html, 'w') as f:
            # The logo has no backdrop, so the icon is the white mark with a black outline:
            # it stays readable on both light and dark taskbars.
            mask = f'url(file:///{SVG.replace(os.sep, "/")}) center / contain no-repeat'
            o = max(1, size // 64)
            shadows = ' '.join(f'drop-shadow({x}px {y}px 0 #000)' for x, y in ((o, 0), (-o, 0), (0, o), (0, -o)))
            f.write(f'<html><body style="margin:0;background:transparent">'
                    f'<div style="width:{size}px;height:{size}px;filter:{shadows}">'
                    f'<div style="width:100%;height:100%;padding:0;box-sizing:border-box;transform:scale(.94);'
                    f'background:#fff;-webkit-mask:{mask};mask:{mask}"></div></div></body></html>')
        subprocess.run([edge(), '--headless=new', '--disable-gpu', '--hide-scrollbars',
                        '--default-background-color=00000000', '--allow-file-access-from-files', f'--window-size={size},{size}',
                        f'--screenshot={out}', f'--user-data-dir={os.path.join(tmp, "p")}',
                        'file:///' + html.replace(os.sep, '/')], capture_output=True)
        for _ in range(100):  # Edge can hand off and return before the file is written
            if os.path.exists(out):
                break
            time.sleep(.1)
        else:
            raise SystemExit('Edge did not render the icon')
        time.sleep(.3)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        big = os.path.join(tmp, 'big.png')
        render(1024, big)
        img = Image.open(big).convert('RGBA').crop((0, 0, 1024, 1024))
        frames = [img.resize((s, s), Image.LANCZOS) for s in SIZES]
        ico = os.path.join(ROOT, 'assets', 'icon.ico')
        frames[-1].save(ico, sizes=[(s, s) for s in SIZES], append_images=frames[:-1])
        frames[-1].save(os.path.join(ROOT, 'ui', 'icon.png'))
        print('wrote', ico)


if __name__ == '__main__':
    main()
