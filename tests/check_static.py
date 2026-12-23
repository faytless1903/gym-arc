"""Schnelle Prüfungen ohne Browser: Syntax, Versionsnummer, keine Geheimnisse."""
import re, subprocess, sys, tempfile, os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
bad = []
def node(name, code):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f: f.write(code)
    r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True); os.unlink(f.name)
    if r.returncode: bad.append(f'Syntaxfehler in {name}: {r.stderr[:300]}')
h = open('index.html', encoding='utf-8').read()
n = 0
for m in re.finditer(r'<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>', h, re.S):
    if re.search(r'type="(?!module|text/javascript)', m[1]): continue
    n += 1; node(f'index.html Block {n}', m[2])
if not n: bad.append('index.html: keine Skripte gefunden')
for f in ('standalone.js', 'sw.js', 'config.js'): node(f, open(f, encoding='utf-8').read())
ver = lambda s: int((re.search(r'gym-arc-v(\d+)', s) or [0, 0])[1])
git = lambda *a: subprocess.run(['git', *a], capture_output=True, text=True, encoding='utf-8')
new, old = ver(open('sw.js', encoding='utf-8').read()), git('show', 'origin/main:sw.js')
APP = ['index.html', 'standalone.js', 'config.js', 'manifest.webmanifest']
if old.returncode == 0:
    changed = git('diff', '--name-only', 'origin/main', '--', *APP).stdout.split()
    if changed and new <= ver(old.stdout): bad.append(f'{", ".join(changed)} geändert, aber Version in sw.js nicht erhöht (v{new})')
SECRET = r'sk-ant-[A-Za-z0-9_-]{8}|sb_secret_[A-Za-z0-9]{6}|BEGIN (EC |RSA )?PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{30}'
for f in git('ls-files').stdout.split('\n'):
    if not f or f.endswith('.png'): continue
    try: t = open(f, encoding='utf-8').read()
    except Exception: continue
    if f != 'tests/check_static.py' and re.search(SECRET, t): bad.append(f'Möglicher geheimer Schlüssel in {f}')
print('\n'.join('FEHLER ' + b for b in bad) or f'ok: {n} Skriptblöcke, Version v{new}')
sys.exit(bool(bad))
