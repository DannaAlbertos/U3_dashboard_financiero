"""Evidencias reales contra U3_Act4; SQLite y procesos aislados en /tmp.

Ejecutar con el entorno de Playwright y dependencias del backend instaladas.
No guarda tokens, contraseñas, HAR ni trazas de autenticación.
"""
import contextlib
import functools
import hashlib
import html
import http.server
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
ACT = ROOT / 'U3_Act4'
OUT = ACT / 'evidencias'
sys.path.insert(0, str(ACT))
# Importar únicamente las constantes de credenciales sin abrir la BD del proyecto.
import ast
tree = ast.parse((ACT / 'preparar_actividad4.py').read_text())
credentials = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
               if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
               and n.targets[0].id in ('PASS_ADMIN', 'PASS_CONSULTA')}

FILES = ['g00_pytest_passed', 'g01_banco_control', 'g02_caja_en_rojo',
         'g03_ahorro_sin_movimientos', 'g04_empresa_control',
         'g05_cambio_periodo_noviembre', 'g06_comparacion_cuentas_vs_general',
         'g07_rol_consulta_graficas', 'g08_sin_token_rechazado',
         'g09_aislamiento_otra_empresa', 'g10_nuevo_movimiento_actualiza_grafica']
CHECKS = []

def check(name, actual, expected):
    assert actual == expected, (name, actual, expected)
    CHECKS.append({'comprobacion': name, 'observado': actual, 'esperado': expected})
    print('OK:', name, flush=True)

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass

def live_console(page, title, tests):
    """Página auxiliar: ejecuta fetch real, presenta consultas y respuestas sin JWT."""
    page.goto('http://127.0.0.1:5500/U3_Act4/evidencias/consola.html')
    page.evaluate('(t)=>document.querySelector("h1").textContent=t', title)
    results = []
    for label, query, variables, token in tests:
        result = page.evaluate(r'''async p => {
          const headers={'Content-Type':'application/json'};
          if(p.token) headers.Authorization='Bearer '+p.token;
          const r=await fetch('http://127.0.0.1:8000/graphql', {
            method:'POST',headers,body:JSON.stringify({query:p.query,variables:p.variables})});
          const data=await r.json();
          const article=document.createElement('article');
          const h=document.createElement('h2');h.textContent=p.label;article.append(h);
          const q=document.createElement('pre');q.textContent=p.query+'\n'+JSON.stringify(p.variables);article.append(q);
          const status=document.createElement('p');status.textContent='Respuesta HTTP '+r.status+' · API real /graphql';article.append(status);
          const out=document.createElement('pre');out.textContent=JSON.stringify(data,null,2);article.append(out);
          document.querySelector('main').append(article);return data;
        }''', {'label': label, 'query': query, 'variables': variables, 'token': token})
        results.append(result)
    return results

CONSOLE = '''<!doctype html><html lang="es"><meta charset="utf-8"><title>Verificación GraphQL · Act4</title>
<style>body{font:18px Arial;background:#f3f5f7;color:#172b40;margin:35px}header{border-bottom:4px solid #16874f}h1{font-size:28px}small{color:#4c6277}article{background:white;padding:18px 25px;margin:18px 0;border:1px solid #ccd5df;border-radius:10px}h2{font-size:20px;margin:0 0 12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:15px monospace;background:#eef3f6;padding:12px}p{font-size:15px;color:#41674b}</style>
<header><small>U3_Act4 · Consola auxiliar de verificación HTTP GraphQL · SQLite temporal</small><h1></h1></header>
<main></main><footer><small>Consultas y respuestas reales. Credenciales y encabezados de autorización omitidos.</small></footer></html>'''

def main():
    OUT.mkdir(exist_ok=True)
    (OUT / 'consola.html').write_text(CONSOLE)
    # Evitar interferir con servidores existentes.
    for port in (8000, 5500):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(('127.0.0.1', port))
    runtime = Path(tempfile.mkdtemp(prefix='act4-evidencias-'))
    env = dict(os.environ, PYTHONPATH=str(ACT), JWT_SECRET=secrets.token_urlsafe(48))
    seed = subprocess.run([sys.executable, str(ACT / 'preparar_actividad4.py')],
                          cwd=runtime, env=env, capture_output=True, text=True)
    if seed.returncode:
        raise RuntimeError(seed.stderr)
    # El script original imprime contraseñas: se excluyen esas líneas del registro.
    (OUT / 'datos_temporales.txt').write_text('\n'.join(
        l for l in seed.stdout.splitlines() if 'Login Admin:' not in l))
    db = sqlite3.connect(runtime / 'sistema.db')
    def account(company, name):
        return str(db.execute('SELECT a.id FROM accounts a JOIN companies c ON c.id=a.company_id WHERE c.name=? AND a.name=?', (company,name)).fetchone()[0])
    bank = account('Empresa Control Act4', 'Banco')
    other = account('Empresa Demo Visualizacion', 'Banco Principal')
    account_ids={name:account('Empresa Control Act4',name) for name in ['Banco','Caja','Ahorro']}
    concept = str(db.execute("SELECT concept_id FROM account_concepts ac JOIN concepts c ON c.id=ac.concept_id WHERE account_id=? AND c.concept_type='INCOME' AND ac.is_active=1", (bank,)).fetchone()[0])
    db.close()
    backend_log = open(runtime / 'backend.log', 'w')
    backend = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'], cwd=runtime, env=env, stdout=backend_log, stderr=backend_log)
    web = http.server.ThreadingHTTPServer(('127.0.0.1',5500), functools.partial(QuietHandler,directory=str(ROOT)))
    threading.Thread(target=web.serve_forever,daemon=True).start()
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=1)
                break
            except Exception:
                if backend.poll() is not None: raise RuntimeError((runtime/'backend.log').read_text())
                time.sleep(.2)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path='/home/venus/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome', headless=True, args=['--no-sandbox'])
            context = browser.new_context(viewport={'width':1440,'height':1080}, record_video_dir=str(runtime/'video'), record_video_size={'width':1440,'height':1080}, locale='es-MX', timezone_id='America/Mexico_City', ignore_https_errors=True)
            page = context.new_page()
            api = page
            page_errors=[]
            page.on('pageerror', lambda err:page_errors.append(str(err)))
            def pause(seconds=2): page.wait_for_timeout(seconds*1000)
            def shot(n, target=None):
                (target or page).screenshot(path=str(OUT/(FILES[n]+'.png')),full_page=True)
                pause(2)
            def chart_data(canvas='gr-chart-account'):
                return page.evaluate('id=>{const c=Chart.getChart(document.getElementById(id));return {id:c.id,labels:c.data.labels,data:c.data.datasets.map(d=>d.data)}}',canvas)
            def wait_chart(name='gr-chart-account'):
                page.wait_for_function('id=>typeof Chart!=="undefined" && !!Chart.getChart(document.getElementById(id))',arg=name)
                pause(.8)
            def login(email, role='ADMIN'):
                page.goto('http://127.0.0.1:5500/dashboard.html')
                page.evaluate('sessionStorage.clear()')
                page.reload()
                page.locator('#em').fill(email)
                page.locator('#pw').fill(credentials['PASS_CONSULTA' if role=='CONSULTA' else 'PASS_ADMIN'])
                page.locator('#lf button[type=submit]').click()
                page.locator('#dash').wait_for(state='visible')
                page.locator('[data-route=graficas]').click()
                wait_chart()
            # G00: salida original, sin transcribir ni simular resultados.
            log=(OUT/'pytest_graficas.txt').read_text()
            assert '13 passed' in log
            page.goto('http://127.0.0.1:5500/U3_Act4/evidencias/consola.html')
            page.evaluate('t=>{document.querySelector("h1").textContent="G00 · Resultado real de pytest";const p=document.createElement("pre");p.textContent=t;document.querySelector("main").append(p)}',log)
            shot(0)
            login('control.act4@example.com')
            page.locator('#gr-acc').select_option(value=bank)
            pause(1)
            d=chart_data();check('G01 Banco cierre',d['data'][0][-1],1800);check('G01 días',len(d['labels']),5)
            shot(1)
            page.locator('#gr-acc').select_option(value=account_ids['Caja']);pause(1)
            check('G02 Caja cierre',chart_data()['data'][0][-1],-200)
            shot(2)
            page.locator('#gr-acc').select_option(value=account_ids['Ahorro']);pause(1)
            check('G03 Ahorro puntos',chart_data()['data'][0],[0,0,0,0,0])
            shot(3)
            page.locator('[data-gr-tab=empresa]').click();wait_chart('gr-chart-company')
            check('G04 serie global',chart_data('gr-chart-company')['data'][0],[4500,3300,2300,1600,1600])
            shot(4)
            login('demo.act4@example.com')
            page.locator('#gr-acc').select_option(value=other);pause(1)
            old=chart_data()['id']
            page.locator('[data-gr-preset=demo]').click();pause(1)
            d=chart_data();check('G05 30 días',len(d['labels']),30);check('G05 cierre',d['data'][0][-1],27625.25)
            check('G05 instancia anterior destruida',page.evaluate('id=>!Chart.instances[id]',old),True)
            shot(5)
            d=chart_data('gr-chart-compare')
            check('G06 suma cierres',round(sum(d['data'][1]),2),48276.20)
            check('G06 cuenta en rojo',min(d['data'][1]),-8162.25)
            shot(6)
            page.locator('#gr-chart-compare').scroll_into_view_if_needed();pause(4)
            page.locator('[data-gr-tab=empresa]').click();wait_chart('gr-chart-company');pause(4)
            check('G06 cierre general',chart_data('gr-chart-company')['data'][0][-1],48276.20)
            login('consulta.demo4@example.com','CONSULTA')
            page.locator('[data-gr-preset=demo]').click();pause(1)
            check('G07 consulta lee gráfica',len(chart_data()['labels']),30)
            check('G07 botón de crear cuenta oculto',page.locator('#ac-new').is_visible(),False)
            shot(7)
            query='query($id:ID!){accountFinancialSeries(accountId:$id,fromDate:"2026-10-26",toDate:"2026-10-30"){accountName closingBalance}}'
            mutation='mutation($input:CreateTransactionInput!){createTransaction(input:$input){id amount}}'
            tx={'input':{'accountId':bank,'conceptId':concept,'transactionType':'INCOME','amount':'200.00','transactionDate':'2026-10-30T12:00:00Z','idempotencyKey':'g10-evidencias-200','shortDescription':'G10 ingreso adicional 30 oct'}}
            token=page.evaluate('sessionStorage.getItem("tk")')
            # Cuenta de la propia empresa para aislar la restricción de escritura.
            consulta_tx=json.loads(json.dumps(tx));consulta_tx['input']['accountId']=other
            db=sqlite3.connect(runtime/'sistema.db')
            consulta_tx['input']['conceptId']=str(db.execute("SELECT c.id FROM concepts c JOIN accounts a ON a.company_id=c.company_id WHERE a.id=? AND c.concept_type='INCOME' LIMIT 1",(other,)).fetchone()[0]);db.close()
            r=live_console(api,'G07 · Rol CONSULTA: intento real de escritura', [('createTransaction con CONSULTA',mutation,consulta_tx,token)])[0]
            check('G07 escritura rechazada',bool(r.get('errors')),True)
            api.screenshot(path=str(OUT/'g07_consulta_escritura_rechazada.png'),full_page=True)
            api.bring_to_front();api.wait_for_timeout(4000)
            r=live_console(api,'G08 · Autenticación requerida', [('Sin Authorization',query,{'id':bank},None),('JWT inválido (no se muestra)',query,{'id':bank},'invalido')])
            check('G08 sin token rechazado',bool(r[0].get('errors')),True)
            check('G08 token inválido rechazado',bool(r[1].get('errors')),True)
            shot(8,api)
            login('control.act4@example.com')
            token=page.evaluate('sessionStorage.getItem("tk")')
            r=live_console(api,'G09 · Aislamiento entre empresas', [('Cuenta ajena',query,{'id':other},token),('Cuenta inexistente',query,{'id':'999999'},token)])
            errors=[x['errors'][0]['message'] for x in r]
            check('G09 mensajes idénticos',errors[0],errors[1]);check('G09 mensaje genérico',errors[0],'Cuenta no disponible')
            shot(9,api)
            page.goto('http://127.0.0.1:5500/dashboard.html');wait_chart()
            page.bring_to_front();page.locator('#gr-acc').select_option(value=bank);pause(1)
            check('G10 cierre antes',chart_data()['data'][0][-1],1800)
            pause(3)
            r=live_console(api,'G10 · Movimiento de ingreso por $200.00 MXN', [('createTransaction como administrador',mutation,tx,token)])[0]
            assert not r.get('errors'),r
            check('G10 ingreso registrado',r['data']['createTransaction']['amount'],'200.00')
            api.screenshot(path=str(OUT/'g10_mutacion_real.png'),full_page=True)
            api.bring_to_front();api.wait_for_timeout(4000)
            page.goto('http://127.0.0.1:5500/dashboard.html');wait_chart()
            page.bring_to_front();page.locator('#gr-go').click();pause(1)
            d=chart_data();check('G10 cierre después',d['data'][0][-1],2000)
            check('G10 ingreso día 30',d['data'][1][-1],200)
            shot(10);pause(4)
            check('Errores JavaScript',page_errors,[])
            (OUT/'verificaciones_playwright.json').write_text(json.dumps(CHECKS,indent=2,ensure_ascii=False))
            (OUT/'ejecucion.json').write_text(json.dumps({'backend':'U3_Act4/app.main:app','frontend':'dashboard.html','sqlite_temporal':str(runtime/'sistema.db'),'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'capturas':FILES,'verificaciones':len(CHECKS)},indent=2))
            video=page.video
            context.close()
            video.save_as(str(OUT/'demostracion_dashboard.webm'))
            browser.close()
        print('Capturas y grabaciones guardadas',flush=True)
    finally:
        web.shutdown();web.server_close();backend.terminate()
        try: backend.wait(timeout=10)
        except subprocess.TimeoutExpired: backend.kill();backend.wait()
        backend_log.close()

if __name__=='__main__':main()
