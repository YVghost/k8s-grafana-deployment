"""Capturas reales del navegador y renderizados claramente identificados de los logs."""
import os
from pathlib import Path
import textwrap
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / '.browsers'))
E = dict(x.split('=', 1) for x in (ROOT / '.env').read_text(encoding='utf-8').splitlines() if x and not x.startswith('#'))
OUT = ROOT / 'evidencias/capturas'
OUT.mkdir(parents=True, exist_ok=True)

def terminal_images():
    font = ImageFont.truetype('C:/Windows/Fonts/consola.ttf', 20)
    for f in sorted((ROOT / 'evidencias/logs').glob('*.txt')):
        lines = ['EVIDENCIA: texto renderizado del log real (no es captura de terminal)', f.name, '']
        for line in f.read_text(encoding='utf-8').splitlines():
            lines.extend(textwrap.wrap(line, 90, replace_whitespace=False) or [''])
        # Se conserva todo el contenido en páginas legibles.
        for n, start in enumerate(range(0, len(lines), 42), 1):
            part = lines[start:start+42]
            img = Image.new('RGB', (1100, 50+len(part)*27), '#101827')
            draw = ImageDraw.Draw(img)
            for i, line in enumerate(part):
                draw.text((24, 24+i*27), line, font=font, fill='#bce5d1' if i < 3 else '#e1e8f0')
            img.save(OUT / f'terminal-{f.stem}-{n:02d}.png')

def browser_images():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={'width': 1440, 'height': 960}, ignore_https_errors=True)
        page = context.new_page()
        page.goto('http://localhost:3000/login', wait_until='networkidle')
        page.screenshot(path=str(OUT / 'grafana-01-login.png'), full_page=True)
        page.locator('input[name="user"]').fill(E['GRAFANA_ADMIN_USER'])
        page.locator('input[name="password"]').fill(E['GRAFANA_ADMIN_PASSWORD'])
        page.get_by_role('button', name='Log in', exact=True).click()
        page.wait_for_url(lambda url: '/login' not in url, timeout=30000)
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / 'grafana-02-home.png'), full_page=True)
        page.goto('http://localhost:3000/connections/datasources', wait_until='networkidle')
        page.screenshot(path=str(OUT / 'grafana-03-datasources.png'), full_page=True)
        page.goto('http://localhost:3000/d/lab-kubernetes', wait_until='networkidle')
        page.wait_for_timeout(4000)
        page.screenshot(path=str(OUT / 'grafana-04-dashboard.png'), full_page=True)
        page.goto('https://localhost:8089/login', wait_until='networkidle')
        page.screenshot(path=str(OUT / 'argocd-01-login.png'), full_page=True)
        page.locator('input[name="username"]').fill('admin')
        page.locator('input[name="password"]').fill(E['ARGOCD_ADMIN_PASSWORD'])
        page.get_by_role('button', name='SIGN IN', exact=False).click()
        page.wait_for_url(lambda url: '/login' not in url, timeout=30000)
        if E.get('GITHUB_REPO_URL'):
            page.goto('https://localhost:8089/applications/argocd/grafana-lab', wait_until='networkidle')
            page.wait_for_timeout(5000)
            page.screenshot(path=str(OUT / 'argocd-02-application.png'), full_page=True)
        browser.close()

if __name__ == '__main__':
    import sys
    terminal_images()
    if '--terminal-only' not in sys.argv:
        browser_images()
