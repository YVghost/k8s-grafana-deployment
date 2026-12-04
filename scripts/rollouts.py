"""Laboratorio Argo Rollouts: Canary (20 %), Blue-Green, promoción manual y rollback.

Cada comando se registra con fecha, salida y código de salida en evidencias/rollouts/logs.
Los cambios de versión se publican en Git y Argo CD los sincroniza (GitOps); la promoción
y el aborto se aplican sobre el subrecurso status del Rollout, que es exactamente lo que
hacen `kubectl argo rollouts promote` y `kubectl argo rollouts abort`.

Uso: python scripts/rollouts.py [install] [app] [canary] [rollback] [bluegreen] [final]
Sin argumentos ejecuta todas las fases en orden.
"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import base64
import json
import os
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
EVID = ROOT / 'evidencias/rollouts'
LOGS = EVID / 'logs'
SHOTS = EVID / 'capturas'
LOGS.mkdir(parents=True, exist_ok=True)
SHOTS.mkdir(parents=True, exist_ok=True)
NS = 'rollouts-lab'
K = ['kubectl', '--context=minikube']
TZ = timezone(timedelta(hours=-5))
CANARY = 'rollouts/manifests/02-canary-rollout.yaml'
BLUEGREEN = 'rollouts/manifests/04-bluegreen-rollout.yaml'
INSTALL_URL = 'https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml'
TRAILER = '\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'
SECRETS = []


def now():
    return datetime.now(TZ)


def redact(text):
    for value in SECRETS:
        text = text.replace(value, '[ENMASCARADO]')
    return text


def execute(args, timeout=300, input=None):
    try:
        p = subprocess.run([str(a) for a in args], input=input, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=timeout)
        return redact(p.stdout + p.stderr), p.returncode
    except subprocess.TimeoutExpired as exc:
        def dec(v): return v.decode('utf-8', errors='replace') if isinstance(v, bytes) else (v or '')
        return redact(dec(exc.stdout) + dec(exc.stderr) + '\nObservación finalizada por timeout.\n'), 124


def record(label, blocks):
    """blocks: lista de (comando mostrado, salida, código). Se guarda un único log."""
    content = ''
    for command, output, code in blocks:
        content += f'Comando: {command}\nFecha: {now().isoformat()}\n\n{output.rstrip()}\n\nCódigo de salida: {code}\n\n'
    (LOGS / f'{label}.txt').write_text(content.rstrip() + '\n', encoding='utf-8')
    print(content, flush=True)


def run(args, label=None, timeout=300, input=None, check=True, display=None, quiet=False):
    command = display or subprocess.list2cmdline([str(a) for a in args])
    output, code = execute(args, timeout, input)
    if label:
        record(label, [(command, output, code)])
    elif not quiet:
        print(f'$ {command}\n{output}', flush=True)
    if check and code:
        raise RuntimeError(f'Falló {command}: {code}\n{output}')
    return output


def kub(*args, **kw):
    return run(K + list(args), **kw)


def multi(label, commands):
    blocks = []
    for args in commands:
        args = K + list(args)
        output, code = execute(args)
        blocks.append((subprocess.list2cmdline(args), output, code))
    record(label, blocks)


def get(kind, name, ns=NS):
    return json.loads(kub('get', kind, name, '-n', ns, '-o', 'json', quiet=True))


def wait_for(description, predicate, timeout=600, every=3):
    start = time.time()
    while time.time() - start < timeout:
        try:
            if predicate():
                return
        except (RuntimeError, KeyError, json.JSONDecodeError):
            pass
        time.sleep(every)
    raise TimeoutError(f'Tiempo agotado esperando: {description}')


# ---------- Vistas de estado (equivalentes a `kubectl argo rollouts get rollout`) ----------
ROLLOUT_COLS = ('custom-columns=ROLLOUT:.metadata.name,FASE:.status.phase,PASO:.status.currentStepIndex,'
                'DESEADAS:.spec.replicas,ACTUALIZADAS:.status.updatedReplicas,LISTAS:.status.readyReplicas,'
                'HASH_ESTABLE:.status.stableRS,HASH_ACTUAL:.status.currentPodHash,MENSAJE:.status.message')
RS_COLS = ('custom-columns=REPLICASET:.metadata.name,REVISION:.metadata.annotations.rollout\\.argoproj\\.io/revision,'
           'DESEADAS:.spec.replicas,LISTAS:.status.readyReplicas,VERSION:.spec.template.metadata.labels.version,'
           'IMAGEN:.spec.template.spec.containers[0].image')


def status(label, rollout, app):
    multi(label, [
        ['get', 'rollout', rollout, '-n', NS, '-o', ROLLOUT_COLS],
        ['get', 'rs', '-n', NS, '-l', f'app={app}', '-o', RS_COLS],
        ['get', 'pods', '-n', NS, '-l', f'app={app}', '-L', 'version,rollouts-pod-template-hash'],
    ])


def traffic(label, service, requests=100):
    """Envía peticiones reales al Service desde un Pod del clúster y cuenta la versión servida."""
    script = (f'for i in $(seq 1 {requests}); do curl -s http://{service}:3000/api/health '
              '| grep -o \'"version": *"[^"]*"\'; done | sort | uniq -c')
    args = K + ['exec', '-n', NS, 'deploy/tester', '--', 'sh', '-c', script]
    output, code = execute(args, timeout=240)
    counts = {m.group(2): int(m.group(1)) for m in re.finditer(r'(\d+)\s+"version":\s*"([^"]+)"', output)}
    total = sum(counts.values()) or 1
    summary = '\n'.join(f'  Grafana {v}: {n}/{total} respuestas = {100 * n / total:.0f} %' for v, n in sorted(counts.items()))
    record(label, [(subprocess.list2cmdline(args), output + '\nResumen del reparto observado:\n' + summary, code)])
    return counts


def promote(label, rollout):
    patch = '{"status":{"pauseConditions":null}}'
    kub('patch', 'rollout', rollout, '-n', NS, '--subresource=status', '--type=merge', '-p', patch, label=label,
        display=f"kubectl --context=minikube patch rollout {rollout} -n {NS} --subresource=status --type=merge "
                f"-p '{patch}'   # equivalente a: kubectl argo rollouts promote {rollout}")


def abort(label, rollout):
    patch = '{"status":{"abort":true}}'
    kub('patch', 'rollout', rollout, '-n', NS, '--subresource=status', '--type=merge', '-p', patch, label=label,
        display=f"kubectl --context=minikube patch rollout {rollout} -n {NS} --subresource=status --type=merge "
                f"-p '{patch}'   # equivalente a: kubectl argo rollouts abort {rollout}")


def paused_at(rollout, step):
    def check():
        s = get('rollout', rollout)['status']
        return s.get('currentStepIndex') == step and s.get('phase') == 'Paused' and s.get('readyReplicas') == s.get('replicas')
    return check


def healthy(rollout, version):
    def check():
        r = get('rollout', rollout)
        s = r['status']
        return (s.get('phase') == 'Healthy' and r['spec']['template']['metadata']['labels']['version'] == version
                and s.get('stableRS') == s.get('currentPodHash') and s.get('readyReplicas') == r['spec']['replicas']
                and s.get('replicas') == r['spec']['replicas'])
    return check


def observe(label, rollout, until, timeout=420):
    """Registra cada cambio de paso/fase con hora, como un watch acotado."""
    lines, last, start = [], None, time.time()
    while time.time() - start < timeout:
        s = get('rollout', rollout)['status']
        pause = (s.get('pauseConditions') or [{}])[0]
        state = (s.get('currentStepIndex'), s.get('phase'), s.get('message', ''), pause.get('startTime', '-'))
        if state != last:
            lines.append(f'{now():%H:%M:%S}  paso={state[0]}  fase={state[1]:<11} pausa_desde={state[3]}  {state[2]}')
            last = state
        if until(s):
            break
        time.sleep(3)
    record(label, [(f'observación periódica de status de rollout/{rollout} (cada 3 s)', '\n'.join(lines), 0)])


# ---------- GitOps ----------
def git(*args, label=None, display=None):
    return run(['git', *args], label=label, display=display)


def gitops_change(label, message, edits=None, revert=False):
    if revert:
        git('revert', '--no-edit', 'HEAD')
        git('commit', '--amend', '-m', message + TRAILER)
    else:
        for path, old, new in edits:
            text = (ROOT / path).read_text(encoding='utf-8')
            assert old in text, f'No se encontró el texto a reemplazar en {path}'
            (ROOT / path).write_text(text.replace(old, new, 1), encoding='utf-8')
        git('add', *{p for p, _, _ in edits})
        git('commit', '-m', message + TRAILER)
    out_log, _ = execute(['git', 'log', '-1', '--stat', '--format=commit %H%n%s'])
    out_push, code = execute(['git', 'push', 'origin', 'main'], timeout=120)
    record(label, [('git log -1 --stat', out_log, 0), ('git push origin main', out_push, code)])
    if code:
        raise RuntimeError('git push falló')
    sha = execute(['git', 'rev-parse', 'HEAD'])[0].strip()
    argocd_sync(sha)
    return sha


def argocd_sync(sha):
    kub('annotate', 'application', 'rollouts-lab', '-n', 'argocd', 'argocd.argoproj.io/refresh=hard', '--overwrite', quiet=True)

    def synced():
        s = get('application', 'rollouts-lab', 'argocd')['status']
        return (s.get('sync', {}).get('revision') == sha and s.get('sync', {}).get('status') == 'Synced'
                and s.get('operationState', {}).get('syncResult', {}).get('revision') == sha
                and s.get('operationState', {}).get('phase') == 'Succeeded')
    wait_for(f'Argo CD sincronizado con {sha[:7]}', synced, timeout=300)


def app_status(label):
    kub('get', 'application', 'rollouts-lab', '-n', 'argocd', '-o',
        'custom-columns=APPLICATION:.metadata.name,SYNC:.status.sync.status,SALUD:.status.health.status,'
        'REVISION:.status.sync.revision,REPO:.spec.source.repoURL,RUTA:.spec.source.path', label=label)


# ---------- Capturas reales del navegador ----------
class PortForward:
    def __init__(self, target, ports, ns=NS):
        self.args = K + ['port-forward', '-n', ns, target, ports]
        self.port = int(ports.split(':')[0])

    def __enter__(self):
        self.p = subprocess.Popen(self.args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.p.stdout.readline()  # "Forwarding from ..."
        time.sleep(1)
        return self

    def __exit__(self, *a):
        self.p.terminate()
        self.p.wait(10)


def argocd_password():
    raw = kub('get', 'secret', 'argocd-initial-admin-secret', '-n', 'argocd', '-o', 'jsonpath={.data.password}', quiet=True)
    value = base64.b64decode(raw).decode()
    SECRETS.append(value)
    return value


def browser(callback):
    if (ROOT / '.browsers').exists():
        os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / '.browsers'))
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={'width': 1600, 'height': 1000}, ignore_https_errors=True)
        callback(ctx.new_page())
        b.close()


def argocd_shot(name):
    password = argocd_password()

    def take(page):
        page.set_viewport_size({'width': 1920, 'height': 1700})
        page.goto('https://localhost:8089/login', wait_until='networkidle')
        page.locator('input[name="username"]').fill('admin')
        page.locator('input[name="password"]').fill(password)
        page.get_by_role('button', name='SIGN IN', exact=False).click()
        page.wait_for_url(lambda url: '/login' not in url, timeout=30000)
        page.goto('https://localhost:8089/applications/argocd/rollouts-lab?view=tree&resource=', wait_until='networkidle')
        page.wait_for_timeout(4000)
        page.wait_for_timeout(2500)
        page.screenshot(path=str(SHOTS / name), full_page=True)
    with PortForward('svc/argocd-server', '8089:443', 'argocd'):
        browser(take)


def grafana_shot(service, port, name):
    def take(page):
        page.goto(f'http://localhost:{port}/login', wait_until='networkidle')
        page.wait_for_timeout(2500)
        page.screenshot(path=str(SHOTS / name), full_page=True)
    with PortForward(f'svc/{service}', f'{port}:3000'):
        browser(take)


# ---------- Fases ----------
def install():
    kub('create', 'namespace', 'argo-rollouts', check=False, quiet=True)
    kub('apply', '--server-side', '--force-conflicts', '-n', 'argo-rollouts', '-f', INSTALL_URL,
        label='01-instalacion-argo-rollouts', timeout=300)
    kub('wait', '--for=condition=Available', 'deployment', '--all', '-n', 'argo-rollouts', '--timeout=300s',
        label='02-controlador-listo', timeout=330)
    multi('03-crds-y-controlador', [
        ['get', 'crd', 'rollouts.argoproj.io', 'analysistemplates.argoproj.io', 'analysisruns.argoproj.io', 'experiments.argoproj.io'],
        ['get', 'deploy,pods', '-n', 'argo-rollouts', '-o', 'wide'],
    ])


def app():
    kub('apply', '-f', 'argocd/application-rollouts.yaml', label='04-application-rollouts')
    head = execute(['git', 'rev-parse', 'HEAD'])[0].strip()
    argocd_sync(head)
    wait_for('canary v1 sano', healthy('grafana-canary', 'v1'))
    wait_for('blue-green v1 sano', healthy('grafana-bluegreen', 'v1'))
    kub('rollout', 'status', 'deploy/tester', '-n', NS, '--timeout=180s', quiet=True)
    app_status('05-application-synced')
    multi('06-recursos-v1', [['get', 'rollout,rs,svc,pods', '-n', NS, '-o', 'wide', '-L', 'version']])
    kub('get', 'rollout', 'grafana-canary', '-n', NS, '-o', 'jsonpath={.spec.strategy}', label='07-estrategia-canary')
    status('08-canary-v1-estado', 'grafana-canary', 'grafana-canary')
    traffic('09-trafico-v1', 'grafana-canary')
    argocd_shot('argocd-01-rollouts-v1.png')


def canary():
    gitops_change('10-gitops-canary-v2', 'Rollout canary: publicar v2 (Grafana 11.1.0)',
                  [(CANARY, 'image: grafana/grafana:10.4.2', 'image: grafana/grafana:11.1.0'),
                   (CANARY, 'version: v1', 'version: v2')])
    wait_for('pausa manual en 20 %', paused_at('grafana-canary', 1))
    status('11-canary-20-estado', 'grafana-canary', 'grafana-canary')
    traffic('12-canary-20-trafico', 'grafana-canary')
    argocd_shot('argocd-02-canary-20-pausado.png')
    promote('13-promocion-manual-20', 'grafana-canary')
    wait_for('pausa temporizada en 40 %', paused_at('grafana-canary', 3))
    status('14-canary-40-estado', 'grafana-canary', 'grafana-canary')
    kub('get', 'rollout', 'grafana-canary', '-n', NS, '-o', 'jsonpath={.status.pauseConditions}', label='15-canary-40-pausa-temporizada')
    traffic('16-canary-40-trafico', 'grafana-canary')
    observe('17-canary-40-avance-automatico', 'grafana-canary',
            lambda s: s.get('currentStepIndex') == 5 and s.get('phase') == 'Paused')
    wait_for('pausa temporizada en 60 %', paused_at('grafana-canary', 5))
    status('18-canary-60-estado', 'grafana-canary', 'grafana-canary')
    traffic('19-canary-60-trafico', 'grafana-canary')
    observe('20-canary-60-avance-automatico', 'grafana-canary',
            lambda s: s.get('currentStepIndex') == 7 and s.get('phase') == 'Paused')
    wait_for('pausa manual en 80 %', paused_at('grafana-canary', 7))
    status('21-canary-80-estado', 'grafana-canary', 'grafana-canary')
    traffic('22-canary-80-trafico', 'grafana-canary')
    argocd_shot('argocd-03-canary-80-pausado.png')
    promote('23-promocion-manual-80', 'grafana-canary')
    wait_for('canary v2 al 100 %', healthy('grafana-canary', 'v2'))
    status('24-canary-100-estado', 'grafana-canary', 'grafana-canary')
    traffic('25-canary-100-trafico', 'grafana-canary')
    kub('get', 'rs', '-n', NS, '-l', 'app=grafana-canary', '-o', RS_COLS, label='26-canary-historial-rs')


V3_ENV = '''          env:   # v3 DEFECTUOSA (fallo simulado): base de datos inexistente
            - name: GF_DATABASE_TYPE
              value: postgres
            - name: GF_DATABASE_HOST
              value: postgres-inexistente:5432
            - name: GF_DATABASE_NAME
              value: grafana
            - name: GF_DATABASE_USER
              value: grafana
          resources:'''


def rollback():
    gitops_change('30-gitops-canary-v3-defectuosa', 'Rollout canary: publicar v3 con configuracion defectuosa (fallo simulado)',
                  [(CANARY, 'version: v2', 'version: v3'), (CANARY, '          resources:', V3_ENV)])

    def crashing():
        pods = json.loads(kub('get', 'pods', '-n', NS, '-l', 'app=grafana-canary,version=v3', '-o', 'json', quiet=True))['items']
        return pods and any(cs.get('restartCount', 0) >= 2 for p in pods for cs in p['status'].get('containerStatuses', []))
    wait_for('Pod v3 en CrashLoopBackOff', crashing, timeout=300)
    status('31-canary-v3-fallo-detectado', 'grafana-canary', 'grafana-canary')
    pod = json.loads(kub('get', 'pods', '-n', NS, '-l', 'app=grafana-canary,version=v3', '-o', 'json', quiet=True))['items'][0]['metadata']['name']
    kub('logs', pod, '-n', NS, '--previous', '--tail=3', label='32-canary-v3-logs-error', check=False)
    traffic('33-trafico-durante-fallo', 'grafana-canary')
    argocd_shot('argocd-04-canary-v3-fallo.png')
    abort('34-abort-rollout', 'grafana-canary')
    wait_for('rollout abortado', lambda: get('rollout', 'grafana-canary')['status'].get('phase') == 'Degraded'
             and not json.loads(kub('get', 'pods', '-n', NS, '-l', 'app=grafana-canary,version=v3', '-o', 'json', quiet=True))['items'])
    status('35-estado-abortado', 'grafana-canary', 'grafana-canary')
    traffic('36-trafico-tras-abort', 'grafana-canary')
    argocd_shot('argocd-05-canary-abortado.png')
    gitops_change('37-gitops-rollback-revert', 'Rollback canary: revertir v3 defectuosa y volver a v2 estable', revert=True)
    wait_for('canary sano en v2 tras rollback', healthy('grafana-canary', 'v2'))
    status('38-estado-tras-rollback', 'grafana-canary', 'grafana-canary')
    traffic('39-trafico-tras-rollback', 'grafana-canary')
    kub('get', 'rs', '-n', NS, '-l', 'app=grafana-canary', '-o', RS_COLS, label='40-historial-rs-rollback')


def services_view(label):
    kub('get', 'svc', 'grafana-bg-active', 'grafana-bg-preview', '-n', NS, '-o',
        'custom-columns=SERVICE:.metadata.name,SELECTOR:.spec.selector,NODEPORT:.spec.ports[0].nodePort', label=label)


def bluegreen():
    status('50-bg-v1-estado', 'grafana-bluegreen', 'grafana-bg')
    services_view('51-bg-v1-servicios')
    gitops_change('52-gitops-bluegreen-v2', 'Rollout blue-green: publicar v2 (Grafana 11.1.0) en preview',
                  [(BLUEGREEN, 'image: grafana/grafana:10.4.2', 'image: grafana/grafana:11.1.0'),
                   (BLUEGREEN, 'version: v1', 'version: v2')])
    bluegreen_validate()


def bluegreen_validate():
    def preview_paused():
        # En Blue-Green status.readyReplicas solo cuenta el ReplicaSet activo; se valida el RS green.
        s = get('rollout', 'grafana-bluegreen')['status']
        green = get('rs', f"grafana-bluegreen-{s.get('currentPodHash')}")['status']
        return s.get('phase') == 'Paused' and s.get('blueGreen', {}).get('previewSelector') == s.get('currentPodHash') \
            and green.get('readyReplicas') == 2
    wait_for('green lista en preview', preview_paused)
    status('53-bg-preview-estado', 'grafana-bluegreen', 'grafana-bg')
    services_view('54-bg-servicios-active-preview')
    traffic('55-bg-trafico-active', 'grafana-bg-active', 20)
    traffic('56-bg-trafico-preview', 'grafana-bg-preview', 20)
    grafana_shot('grafana-bg-active', 3020, 'grafana-01-bg-active-v1.png')
    grafana_shot('grafana-bg-preview', 3021, 'grafana-02-bg-preview-v2.png')
    argocd_shot('argocd-06-bluegreen-preview.png')
    promote('57-bg-promocion-manual', 'grafana-bluegreen')
    wait_for('blue-green promovido', lambda: get('rollout', 'grafana-bluegreen')['status'].get('blueGreen', {}).get('activeSelector')
             == get('rollout', 'grafana-bluegreen')['status'].get('currentPodHash'))
    status('58-bg-promovido-estado', 'grafana-bluegreen', 'grafana-bg')
    services_view('59-bg-servicios-promovido')
    traffic('60-bg-trafico-active-v2', 'grafana-bg-active', 20)
    grafana_shot('grafana-bg-active', 3022, 'grafana-03-bg-active-v2.png')
    wait_for('blue escalado a cero tras 60 s', healthy('grafana-bluegreen', 'v2'), timeout=240)
    status('61-bg-blue-escalado-a-cero', 'grafana-bluegreen', 'grafana-bg')


def final():
    app_status('70-application-final')
    multi('71-estado-final', [['get', 'rollout,rs,svc,pods', '-n', NS, '-o', 'wide', '-L', 'version']])
    argocd_shot('argocd-07-estado-final.png')


PHASES = {'install': install, 'app': app, 'canary': canary, 'rollback': rollback, 'bluegreen': bluegreen,
          'bgvalidate': bluegreen_validate, 'final': final}

if __name__ == '__main__':
    # bgvalidate solo reanuda Blue-Green tras publicar v2; no forma parte de la secuencia por defecto.
    for phase in sys.argv[1:] or ['install', 'app', 'canary', 'rollback', 'bluegreen', 'final']:
        print(f'===== Fase {phase} =====', flush=True)
        PHASES[phase]()
