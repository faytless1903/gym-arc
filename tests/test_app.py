"""Gym Arc – automatischer Nutzertest mit erfundenen Daten und nachgebautem Server."""
import base64, datetime as dt, functools, http.server, json, os, re, sys, threading, traceback, urllib.parse
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OUT = os.environ.get('OUT', os.path.join(ROOT, 'test-ergebnis')); os.makedirs(OUT, exist_ok=True)
BROWSER = os.environ.get('BROWSER', 'chromium')
NOW = dt.datetime(2026, 12, 8, 17, 30)                       # Dienstag; feste Uhrzeit, damit das Ergebnis nicht vom Tag abhängt
OWNER = 'b489f427-ee44-495c-bdb4-858ae3c9773f'               # nur die Kennung aus dem App-Code, keine echte Anmeldung
ms = lambda d: int((d - dt.datetime(1970, 1, 1)).total_seconds() * 1000) - 3600_000      # Winterzeit Berlin
day = lambda n: NOW - dt.timedelta(days=n)
key = lambda d: d.strftime('%Y-%m-%d')

# ---------- Erfundene Daten ----------
PLAN = {'pull': [('lz', 80), ('tbr', 40), ('pc', 25)], 'push': [('sbp', 50), ('sh', 40), ('td', 80)]}
def data():
    s = {'settings': {'days': [2, 4], 'planName': 'Pull/Push', 'rest': 120, 'steps': {}, 'stacks': {}, 'customEx': {}, 'resets': None, 'profile': None,
        'workouts': [{'id': 'pull', 'name': 'Pull', 'color': '#0a84ff'}, {'id': 'push', 'name': 'Push', 'color': '#bf5af2'}],
        'plan': {w: [{'id': i, 'sets': 3, 'reps': 10, 'repsMax': None, 'rest': 120} for i, _ in L] for w, L in PLAN.items()},
        'order': {w: [i for i, _ in L] for w, L in PLAN.items()}}}
    for n, back in enumerate(range(33, 2, -3)):              # 11 Trainings im Wechsel, zuletzt Wdh 9/8/7
        w = 'pull' if n % 2 == 0 else 'push'; t = ms(day(back)); L = list(PLAN[w])
        ex = [{'exId': i, 'name': i, 'sets': [{'kg': kg, 'reps': r} for r in (9, 8, 7)]} for i, kg in L]
        if n < 4: ex.append({'exId': 'nh', 'name': 'Nackenheben', 'sets': [{'kg': 20, 'reps': 10}]})     # steht nicht mehr im Plan
        s[f'w{t}'] = {'id': str(t), 'start': t, 'end': t + 3600_000, 'name': w.title(), 'workoutId': w, 'exercises': ex, 'score': {'P': 80, 'Q': 80, 'V': 100, 'up': 1, 'down': 1, 'score': 85}}
    s['body'] = {'del': {}, 'entries': [{'d': key(day(n)), 'kg': round(80 - (40 - n) * .05 + (n % 3) * .2, 1)} for n in range(40, 0, -1)]}
    comp = [{'name': 'Reis, gekocht', 'g': 200, 'bn': 'Reis gekocht', 'k100': {'kcal': 112, 'p': 2.5, 'c': 24.6, 'f': .2}}, {'name': 'Hähnchenbrust', 'g': 150, 'bn': 'Hähnchen', 'k100': {'kcal': 136, 'p': 29.3, 'c': 0, 'f': 2.1}}]
    s['f' + key(day(1))] = {'v': 2, 'upd': ms(day(1)), 'breakfast': [], 'snack': [], 'dinner': [], 'lunch': [{'name': 'Testgericht Reis', 'kcal': 428, 'p': 49, 'c': 49, 'f': 4, 'parts': 'Reis 200 g', 'comp': comp, 't': ms(day(1))}]}
    s['nutri'] = {'upd': ms(day(1)), 'kg': 78, 'height': 180, 'age': 30, 'sex': 'm', 'act': 'sit', 'kfa': 20, 'rate': .7, 'std': {}, 'del': {}, 'stdFav1': 1, 'goalFix1': 1, 'favLbl1': 1,
        'cut': {'active': True, 'start': key(day(20)), 'startKg': 79.5, 'targetKg': 72, 'rate': .7}, 'shopFreq': ['Milch'], 'shopCats': {}, 'eanFix': {},
        'favs': [{'id': 'fvT1', 'name': 'Testpudding', 'kcal': 150, 'p': 20, 'c': 10, 'f': 3, 'parts': ''}],
        'canteen': [{'id': 'knT1', 'name': 'Ein sehr langer Name für ein Kantinengericht mit Beilage', 'kcal': 700, 'p': 40, 'c': 70, 'f': 25, 'parts': 'A sehr lange Zutatenliste ' * 6}],
        'recipes': [{'id': 'rcA', 'name': 'Rezept A', 'servings': 2, 'kcal': 800, 'p': 60, 'c': 80, 'f': 20, 'ingredients': '80 g Zwiebel\n200 g Reis\n' + '\n'.join(f'{i} g Zutat{i}' for i in range(1, 16)), 'steps': ''},
                    {'id': 'rcB', 'name': 'Rezept B', 'servings': 2, 'kcal': 800, 'p': 60, 'c': 80, 'f': 20, 'ingredients': '60 g Zwiebel\n1 Paprika', 'steps': ''}], 'shop': []}
    return s

# ---------- Browser + nachgebauter Server ----------
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
b64 = lambda o: base64.urlsafe_b64encode(json.dumps(o).encode()).decode().rstrip('=')
class App:
    def __init__(self, br, dev, store, uid=OWNER):
        self.store, self.off, self.errs = store, False, []
        jwt = b64({'alg': 'HS256'}) + '.' + b64({'sub': uid, 'exp': 4102444800}) + '.x'
        sess = json.dumps({'access_token': jwt, 'refresh_token': 'r', 'expires_at': 4102444800, 'email': 'test@test.de'})
        self.c = br.new_context(**dev, timezone_id='Europe/Berlin', locale='de-DE', service_workers='block'); self.c.set_default_timeout(8000)
        self.c.route(lambda u: not u.startswith('http://127.0.0.1'), self.route)
        self.c.add_init_script(f"""(()=>{{const RD=Date,OFF={ms(NOW)}-RD.now(),N=()=>RD.now()+OFF;function D(...a){{if(!(this instanceof D))return new RD(N()).toString();return a.length?new RD(...a):new RD(N())}}
          D.prototype=RD.prototype;D.now=N;D.parse=RD.parse;D.UTC=RD.UTC;Object.setPrototypeOf(D,RD);window.Date=D;}})();
          if(!localStorage.getItem('ga-sb-session'))localStorage.setItem('ga-sb-session',{json.dumps(sess)});
          window.__toast=[];addEventListener('DOMContentLoaded',()=>{{const t=document.getElementById('toast');if(t)new MutationObserver(()=>{{const x=t.innerText.trim();if(/^Fehler/.test(x))window.__toast.push(x)}}).observe(t,{{childList:true,subtree:true,characterData:true}})}});""")
        self.p = self.c.new_page(); self.p.on('pageerror', lambda e: self.errs.append(str(e)[:300])); self.p.on('dialog', lambda d: d.dismiss())
        self.p.goto(f'http://127.0.0.1:{srv.server_port}/index.html'); self.p.wait_for_selector('.tabbar .tab, #gaAuth, .ob-opt'); self.w(2500)
    def route(self, r):
        q, u = r.request, r.request.url; js = lambda o, st=200: r.fulfill(status=st, content_type='application/json', headers={'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}, body=json.dumps(o))
        if self.off: return r.abort()
        if q.method == 'OPTIONS': return js({})
        if '/rest/v1/docs' in u:
            m = re.search(r'[?&]id=eq\.([^&]+)', u); k = m and urllib.parse.unquote(m[1])
            if q.method == 'GET':
                o = int((re.search(r'offset=(\d+)', u) or [0, 0])[1]); ids = [k] if k else sorted(self.store)[o:o + 500]
                return js([{'id': i, 'data': self.store[i]} for i in ids if i in self.store])
            if q.method == 'POST':
                b = json.loads(q.post_data or '[]')
                for x in b if isinstance(b, list) else [b]: self.store[x['id']] = x['data']
                return js([], 201)
            if q.method == 'DELETE' and k: self.store.pop(k, None)
            return js([])
        if '/auth/v1/user' in u: return js({'email': 'test@test.de'})
        if 'supabase.co/functions/' in u: return js({})
        if 'supabase.co' in u: return js([])
        return r.abort()
    def w(self, t=400): self.p.wait_for_timeout(t)
    def js(self, code, arg=None): return self.p.evaluate(code, arg)
    def tap(self, sel, n=0, t=450):
        l = self.p.locator(sel).nth(n); l.wait_for(state='visible'); l.evaluate("e=>e.scrollIntoView({block:'center'})"); self.w(120); l.tap(); self.w(t)
    def tab(self, n): self.js("()=>{document.activeElement&&document.activeElement.blur&&document.activeElement.blur()}"); self.p.locator(f'.tabbar [data-tab="{n}"]').tap(); self.w(600)
    def wide(self): return self.js("""()=>[...document.querySelectorAll('#app *, #modal.open *')].filter(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);if(!r.width||r.right<=innerWidth+2||s.position==='fixed')return false;
        for(let p=e;p&&p!==document.body;p=p.parentElement){const o=getComputedStyle(p);if(/auto|scroll|hidden|clip/.test(o.overflowX))return p!==e&&/hidden|clip/.test(o.overflowX)&&p.getBoundingClientRect().right>innerWidth+2;}return true}).slice(0,3).map(e=>e.className+': '+(e.innerText||'').slice(0,40))""")
    def clean(self):
        e = self.errs + self.js('()=>window.__toast||[]'); assert not e, 'Fehlermeldung in der App: ' + ' | '.join(e[:4])

def eq(a, b, what): assert a == b, f'{what}: erwartet {b!r}, ist {a!r}'

# ---------- Abläufe ----------
def t_tabs(a):
    "Alle Tabs und Reiter öffnen, nichts ragt über den Rand"
    for n, words in {'train': 'Pull', 'library': 'Übungen', 'progress': 'Fortschritt', 'nutrition': 'Ernährung', 'shop': 'Einkauf'}.items():
        a.tab(n); assert words in a.js("()=>document.body.innerText"), f'Tab {n} leer'; eq(a.wide(), [], f'Tab {n} zu breit')
    for tab, var, subs in (('progress', 'progTab', ['body', 'train']), ('nutrition', 'nuTab', ['goals', 'track', 'cook'])):
        a.tab(tab)
        for s in subs:
            a.js('([v,s])=>{UI[v]=s;renderHome()}', [var, s]); a.w(300); assert len(a.js("()=>document.querySelector('#app').innerText")) > 80, f'{tab}/{s} leer'; eq(a.wide(), [], f'{tab}/{s} zu breit')
    a.js('()=>settingsModal()'); a.w(600); assert a.p.locator('#modal.open').count(), 'Einstellungen öffnen nicht'
def t_training(a):
    "Ganzes Training mit dem Ziffernfeld, Neuladen mittendrin, Speichern"
    before = a.js('()=>S.history.length'); nxt = a.p.locator('.hw').first.get_attribute('data-w'); a.tap('.hw', 0, 900); a.tap('#preview [data-act=start]', 0, 900)
    eq(a.js('()=>S.active&&S.active.workoutId'), nxt, 'gestartetes Training')
    ids = a.js('()=>AW(S.active).exercises.map(e=>e.id)'); eq(ids, [i for i, _ in PLAN[nxt]], 'Übungen')
    pre = a.js('()=>S.active.ex[AW(S.active).exercises[0].id].sets.map(s=>[s.kg,s.reps])'); eq(pre, [[PLAN[nxt][0][1], r] for r in (9, 8, 7)], 'Vorbelegung vom letzten Mal')
    for n, i in enumerate(ids):
        a.js('i=>openEx(i)', i); a.w(700)
        for k in range(3):
            a.tap(f'#exsheet input[data-in=reps][data-i="{k}"]:not([data-warm])', 0, 350); assert f'Satz {k+1}' in a.p.locator('.kp-done').inner_text(), 'Haken-Taste fehlt'
            if k == 0: a.p.locator('#kp [data-k="1"]').tap(); a.p.locator('#kp [data-k="0"]').tap(); a.w(150)
            a.p.locator('.kp-done').tap(); a.w(500)
            if not (n == 2 and k == 2): eq(a.js('i=>S.active.ex[i].sets.filter(s=>s.done).length', i), k + 1, f'Sätze erledigt ({i})')
            a.w(500)
        if n == 0:
            a.p.reload(); a.p.wait_for_selector('.tabbar .tab', state='attached'); a.w(2500); eq(a.js('i=>S.active&&S.active.ex[i].sets.filter(s=>s.done).length', i), 3, 'Sätze nach Neuladen')
    a.w(2500); eq(a.js('()=>!!S.active'), False, 'Training noch offen'); eq(a.js('()=>S.history.length'), before + 1, 'Trainings im Verlauf')
    eq(a.js('()=>S.history[0].exercises.map(e=>e.sets.filter(s=>!s.warm).map(s=>s.reps))'), [[10, 8, 7]] * 3, 'gespeicherte Wdh')
    a.w(1500); assert any(k.startswith('w') and v.get('exercises') and v['start'] >= ms(NOW) for k, v in a.store.items()), 'Training nicht auf dem Server'
def t_uebung_dazu(a):
    "Übung im laufenden Training hinzufügen, Verlauf aller Übungen öffnen"
    a.js("()=>startWorkout('push')"); a.w(700); a.js("()=>libAdd('nh','push')"); a.w(400); a.js('()=>resumeWorkout()'); a.w(700); assert a.p.locator('#workout.open').count(), 'Fortsetzen geht nicht'
    eq(a.js("()=>S.active.ex.nh&&S.active.ex.nh.sets.length>0"), True, 'neue Übung im Training')
    eq(a.js("()=>libAll().map(x=>{try{libOpen(x.id);openExChart(x.id);return null}catch(e){return x.id+': '+e.message}}).filter(Boolean)"), [], 'Übungen, die abstürzen')
def t_ueberspringen(a):
    "Letzten Satz überspringen beendet ohne Rückfrage, Knöpfe im Weiß-Stil lesbar"
    a.js("()=>startWorkout('push')"); a.w(700); a.js("()=>{document.documentElement.dataset.acc='weiss';finishAsk()}"); a.w(600)
    bad = a.js("()=>[...document.querySelectorAll('#modal .m-btn')].filter(b=>{const s=getComputedStyle(b),n=c=>c.match(/[\\d.]+/g).slice(0,3).reduce((x,y)=>x+ +y,0);return Math.abs(n(s.color)-n(s.backgroundColor))<200}).map(b=>b.innerText)"); eq(bad, [], 'unlesbare Knöpfe')
    a.js("()=>closeModal()"); a.w(700); a.js("()=>{const e=AW(S.active).exercises;e.forEach((x,i)=>S.active.ex[x.id].sets.forEach((s,j,l)=>{if(i<e.length-1||j<l.length-1)s.done=true}));openEx(e.at(-1).id)}"); a.w(700)
    n = a.js('()=>S.history.length'); a.tap('#exsheet [data-act=skipSet]', 0, 1800); eq(a.js("()=>[!!S.active,S.history.length,S.history[0].exercises.at(-1).sets.length]"), [False, n + 1, 2], 'nach dem Überspringen')
def t_offline(a):
    "Ohne Netz trainieren und danach abgleichen"
    a.off = True; a.js("()=>startWorkout('pull')"); a.w(700); a.js("()=>openEx('lz')"); a.w(700); a.tap('#exsheet .chk[data-act=check][data-i="0"]', 0, 900)
    eq(a.js("()=>S.active.ex.lz.sets[0].done"), True, 'Satz offline erledigt'); a.off = False; a.js("()=>window.dispatchEvent(new Event('online'))")
    for _ in range(50):
        if (((a.store.get('active') or {}).get('session') or {}).get('ex') or {}).get('lz', {}).get('sets', [{}])[0].get('done'): return
        a.w(600)
    raise AssertionError('laufendes Training nach dem Wiederverbinden nicht auf dem Server')
def t_essen(a):
    "Essen: Favorit, von Hand, Suche mit Bestandteilen, Kantine"
    a.tab('nutrition'); a.js("()=>{UI.nuTab='track';renderHome()}"); a.w(300); L = "()=>(foodDay(todayKey()).dinner||[]).map(x=>[x.name,Math.round(x.kcal)])"
    plus = '.fr-add[data-m=dinner]'; a.tap(plus, 0, 700); a.tap('.fa-fv .fa-it', 0, 800); eq(a.js(L), [['Testpudding', 150]], 'Favorit eingetragen')
    a.tap(plus, 0, 700); a.tap('[data-act=foodManual]', 0, 700); a.p.fill('#fe_name', 'Handeintrag'); a.js("()=>{for(const[k,v]of[['kcal',300],['p',20],['c',30],['f',10]]){const e=document.getElementById('fe_'+k);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}}"); a.tap('[data-act=foodSave]', 0, 800); eq(a.js(L)[-1], ['Handeintrag', 300], 'Eintrag von Hand')
    a.tap(plus, 0, 700); a.p.fill('#fqIn', 'Testgericht'); a.w(400); a.tap('[data-act=fqAdd]', 0, 800); eq(a.js(L)[-1], ['Testgericht Reis', 428], 'Eintrag aus der Suche')
    eq(a.js("()=>foodDay(todayKey()).dinner.at(-1).comp.map(c=>c.g)"), [200, 150], 'Bestandteile'); a.w(1200); assert len(a.store.get('f' + key(NOW), {}).get('dinner', [])) == 3, 'Essen nicht auf dem Server'
    a.js("()=>{UI.nuTab='cook';renderHome()}"); a.w(400); a.p.locator('button', has_text='Kantine').first.tap(); a.w(600); eq(a.js("()=>[...document.querySelectorAll('.ck-card')].filter(c=>c.getBoundingClientRect().right>innerWidth).length"), 0, 'Kantine abgeschnitten')
def t_einkauf(a):
    "Einkauf: eintragen, zusammenfassen, abhaken, rückgängig, bearbeiten, löschen"
    a.tab('shop'); a.p.fill('#shopIn', '2x Milch'); a.p.keyboard.press('Enter'); a.w(500); a.js("()=>{document.activeElement.blur();shopAdd('rcA',1);shopAdd('rcB',1);renderHome()}"); a.w(2800)
    row = lambda t: a.js("t=>{const r=[...document.querySelectorAll('.sx-it')].find(x=>x.querySelector('b').textContent===t);return r?[(r.querySelector('.sx-q')||{}).textContent||'',r.dataset.ids]:null}", t)
    eq(row('Milch')[0], '2×', 'Menge Milch'); eq(row('Zwiebel')[0], '140 g', 'Zwiebel zusammengefasst'); ids = row('Zwiebel')[1]; a.tap(f'.sx-it[data-ids="{ids}"]', 0, 500)
    eq(a.js('()=>shopList().filter(x=>x.done).length'), 2, 'abgehakt'); a.p.locator('#undo button').tap(); a.w(400); eq(a.js('()=>shopList().filter(x=>x.done).length'), 0, 'rückgängig')
    a.js("i=>shopEdit(i.split(','))", row('Milch')[1]); a.w(600); a.p.fill('#seName', 'Hafermilch'); a.p.fill('#seQty', '3'); a.tap('[data-act=shopEdSave]', 0, 900); eq(row('Hafermilch')[0], '3', 'bearbeitet')
    a.js("i=>shopEdit(i.split(','))", row('Hafermilch')[1]); a.w(600); a.tap('[data-act=shopEdDel]', 0, 900); eq(row('Hafermilch'), None, 'gelöscht')
    a.js("()=>{UI.shopSel=null;shopPicker('r:rcA')}"); a.w(700); a.js("()=>{modalbox.scrollTop=200}"); a.w(150); y = a.js('()=>modalbox.scrollTop'); a.js("()=>document.querySelectorAll('[data-act=shopSelTog]')[9].click()"); a.w(300); eq(a.js('()=>modalbox.scrollTop'), y, 'Auswahl springt')
def t_gewicht(a):
    "Gewicht erfassen, Diagramm zeigt den angetippten Tag"
    a.tab('progress'); a.js("()=>{UI.progTab='body';renderHome()}"); a.w(400); a.js("()=>{const f=document.querySelector('form[data-form=body]'),i=f.querySelector('input');i.value='77,4';i.dispatchEvent(new Event('input',{bubbles:true}));f.requestSubmit()}"); a.w(900)
    eq(a.js("()=>S.body.find(x=>x.d===todayKey()).kg"), 77.4, 'Gewicht heute'); a.p.locator('.bchart').first.evaluate("e=>e.scrollIntoView({block:'center'})"); a.w(400); n = a.p.locator('.bchart').first.locator('.bc-dot').count(); assert n > 20, 'zu wenig Punkte'
    for i in (n // 3, n // 2, n - 3):
        x, y, t = a.js("i=>{const c=document.querySelector('.bchart').querySelectorAll('.bc-dot')[i],r=c.getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2,c.nextElementSibling.dataset.bt]}", i); a.p.touchscreen.tap(x, y); a.w(250); eq(a.js("()=>document.querySelector('.bc-tip').textContent"), t, 'Diagramm-Punkt')
def t_neues_konto(a):
    "Neues, leeres Konto startet ohne Fehler"
    a.p.locator('[data-act=obEmpty]').first.tap(); a.w(900); assert a.p.locator('.tabbar .tab').count() == 5, 'Tab-Leiste fehlt'
    for n in ('library', 'progress', 'nutrition', 'shop', 'train'): a.tab(n); eq(a.wide(), [], f'Tab {n} zu breit')

def main():
    only = sys.argv[1:]; fails = []
    with sync_playwright() as pw:
        ch = os.environ.get('CHROME'); br = getattr(pw, BROWSER).launch(**({'executable_path': ch, 'args': ['--no-sandbox']} if ch else {}))
        dev = {k: v for k, v in pw.devices['iPhone 13'].items() if k != 'default_browser_type'}
        for name, fn in [(k, v) for k, v in globals().items() if k.startswith('t_') and (not only or k in only)]:
            a = None
            try:
                a = App(br, dev, {}, '22222222-3333-4444-5555-666666666666') if name == 't_neues_konto' else App(br, dev, data()); fn(a); a.clean(); print('ok     ', fn.__doc__, flush=True)
            except Exception as e:
                msg = str(e).split('\n')[0][:400]; fails.append(name); print('FEHLER ', fn.__doc__, '→', msg, flush=True)
                if os.environ.get('GITHUB_ACTIONS'): print(f'::error title={BROWSER} {name}::{msg}')
                if not isinstance(e, AssertionError): traceback.print_exc(limit=-3)
                try: print('        offen:', a.js("()=>JSON.stringify({tab:UI.tab,y:scrollY,fenster:[...document.querySelectorAll('.open')].map(e=>e.id+': '+(e.innerText||'').slice(0,160)),seite:document.querySelector('#app').innerText.slice(0,120)})"))
                except Exception: pass
                if a and a.errs: print('        JS:', a.errs[:4])
                try: a.p.screenshot(path=f'{OUT}/{BROWSER}-{name}.png')
                except Exception: pass
            if a: a.c.close()
        br.close()
    print(f'\n{BROWSER}: {"ALLES GUT" if not fails else str(len(fails)) + " FEHLER"}'); sys.exit(bool(fails))
main()
