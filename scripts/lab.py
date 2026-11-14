"""Operaciones reproducibles del laboratorio; no registra credenciales."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import base64
import json
import os
import secrets
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
# Excepción limitada a este proceso y a este repositorio, creado por la terminal aislada.
os.environ['GIT_CONFIG_COUNT'] = '1'
os.environ['GIT_CONFIG_KEY_0'] = 'safe.directory'
os.environ['GIT_CONFIG_VALUE_0'] = ROOT.as_posix()
LOGS = ROOT / 'evidencias/logs'
LOGS.mkdir(parents=True, exist_ok=True)
ENV = ROOT / '.env'
if not ENV.exists():
    ENV.write_text((ROOT / '.env.example').read_text().replace('CAMBIAR_POR_UN_VALOR_ALEATORIO', secrets.token_urlsafe(30)), encoding='utf-8')
E = dict(line.split('=', 1) for line in ENV.read_text(encoding='utf-8').splitlines() if line and not line.startswith('#'))
NS = E['NAMESPACE']
K = ['kubectl', '--context=minikube']

def redact(text):
    for key in ('GRAFANA_ADMIN_PASSWORD', 'ARGOCD_ADMIN_PASSWORD'):
        value = E.get(key, '')
        if value:
            text = text.replace(value, '[ENMASCARADO]').replace(base64.b64encode(value.encode()).decode(), '[BASE64 ENMASCARADO]')
    return text

def run(args, label=None, timeout=300, input=None, check=True, display=None, quiet=False):
    args = [str(x) for x in args]
    command = display or subprocess.list2cmdline(args)
    stamp = datetime.now(timezone(timedelta(hours=-5))).isoformat()
    try:
        p = subprocess.run(args, input=input, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        output, code = p.stdout + p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        def dec(v): return v.decode('utf-8', errors='replace') if isinstance(v, bytes) else (v or '')
        output, code = dec(exc.stdout) + dec(exc.stderr) + '\nObservación finalizada por timeout.\n', 124
    output = redact(output)
    content = f'Comando: {command}\nFecha: {stamp}\n\n{output}\nCódigo de salida: {code}\n'
    if label:
        (LOGS / f'{label}.txt').write_text(content, encoding='utf-8')
    elif not quiet:
        with (LOGS / '99-comandos-adicionales.txt').open('a', encoding='utf-8') as transcript:
            transcript.write(content + '\n')
    if not quiet:
        print(content, flush=True)
    if check and code:
        raise RuntimeError(f'Falló {command}: {code}')
    return output

def kub(*args, **kwargs):
    return run(K + list(args), **kwargs)

def objects(kind, selector):
    return json.loads(kub('get', kind, '-n', NS, '-l', selector, '-o', 'json', quiet=True))['items']

def deploy():
    kub('apply', '-f', 'manifests/00-namespace.yaml', label='01-namespace')
    # Se entrega JSON por stdin para que la contraseña no aparezca en argumentos ni logs.
    secret = {'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': 'grafana-credentials', 'namespace': NS},
              'type': 'Opaque', 'stringData': {'admin-user': E['GRAFANA_ADMIN_USER'], 'admin-password': E['GRAFANA_ADMIN_PASSWORD']}}
    kub('apply', '-f', '-', input=json.dumps(secret), label='02-secret-desde-env', display='kubectl --context=minikube apply -f - < Secret generado en memoria desde .env')
    for n, f in enumerate(sorted((ROOT / 'manifests').glob('0[2-5]-*.yaml')), 4):
        kub('apply', '-f', f, label=f'{n:02d}-{f.stem}')
    kub('rollout', 'status', 'deployment/grafana', '-n', NS, '--timeout=300s', label='03-despliegue')

def demo():
    kub('get', 'all', '-n', NS, '-o', 'wide', label='10-recursos')
    kub('get', 'deploy,rs,pods', '-n', NS, '--show-labels', label='11-labels')
    pod = objects('pods', 'app=grafana')[0]
    kub('get', 'pod', pod['metadata']['name'], '-n', NS, '-o', 'jsonpath={.metadata.ownerReferences}', label='12-owner-pod')
    rs = pod['metadata']['ownerReferences'][0]['name']
    kub('get', 'rs', rs, '-n', NS, '-o', 'jsonpath={.metadata.ownerReferences}', label='13-owner-rs')
    kub('describe', 'deployment', 'grafana', '-n', NS, label='14-describe-deployment')
    kub('describe', 'rs', '-n', NS, label='15-describe-rs')
    old_uid = pod['metadata']['uid']
    kub('delete', 'pod', pod['metadata']['name'], '-n', NS, label='16-borrar-pod')
    kub('get', 'pods', '-n', NS, '-w', label='17-self-healing-watch', timeout=25, check=False)
    kub('rollout', 'status', 'deployment/grafana', '-n', NS, '--timeout=180s')
    assert all(p['metadata']['uid'] != old_uid for p in objects('pods', 'app=grafana'))
    kub('get', 'pods', '-n', NS, '-o', 'wide', label='18-self-healing-resultado')
    for count, prefix in [(5, '20'), (2, '23')]:
        kub('scale', 'deployment', 'grafana', '-n', NS, f'--replicas={count}', label=f'{prefix}-escalado-{count}')
        kub('rollout', 'status', 'deployment/grafana', '-n', NS, '--timeout=240s')
        kub('get', 'pods', '-n', NS, '-o', 'wide', label=f'{int(prefix)+1:02d}-pods-{count}')
    kub('set', 'image', 'deployment/grafana', f'grafana={E["GRAFANA_IMAGE"]}:{E["GRAFANA_VERSION_V2"]}', '-n', NS, label='26-rolling-update')
    kub('rollout', 'status', 'deployment/grafana', '-n', NS, '--timeout=300s', label='27-rollout-status')
    # Anotar después del cambio: hacerlo antes puede sobrescribir la causa del RS antiguo.
    kub('annotate', 'deployment', 'grafana', '-n', NS, f'kubernetes.io/change-cause=Actualizacion a Grafana {E["GRAFANA_VERSION_V2"]}', '--overwrite')
    kub('get', 'rs', '-n', NS, '-o', 'wide', label='28-dos-replicasets')
    kub('rollout', 'history', 'deployment/grafana', '-n', NS, label='29-historial')
    kub('rollout', 'undo', 'deployment/grafana', '-n', NS, label='30-rollback')
    kub('rollout', 'status', 'deployment/grafana', '-n', NS, '--timeout=240s')
    kub('annotate', 'deployment', 'grafana', '-n', NS, f'kubernetes.io/change-cause=Rollback a Grafana {E["GRAFANA_VERSION_V1"]}', '--overwrite')
    kub('get', 'rs', '-n', NS, '-o', 'wide', label='31-rs-rollback')
    kub('apply', '-f', 'manifests/replicaset-demo.yaml', label='32-rs-independiente')
    kub('wait', '--for=condition=Ready', 'pod', '-l', 'app=grafana-rs-demo', '-n', NS, '--timeout=240s')
    p = objects('pods', 'app=grafana-rs-demo')[0]
    kub('delete', 'pod', p['metadata']['name'], '-n', NS, label='33-rs-borrar-pod')
    kub('get', 'pods', '-l', 'app=grafana-rs-demo', '-n', NS, '-w', timeout=20, check=False, label='34-rs-self-healing')
    kub('wait', '--for=condition=Ready', 'pod', '-l', 'app=grafana-rs-demo', '-n', NS, '--timeout=180s')
    new = objects('pods', 'app=grafana-rs-demo')
    assert len(new) == 2 and all(x['metadata']['uid'] != p['metadata']['uid'] for x in new)
    kub('get', 'rs,pods', '-l', 'app=grafana-rs-demo', '-n', NS, '-o', 'wide', label='35-rs-resultado')
    # Nunca se persiste el YAML original: incluye base64 y last-applied con stringData.
    raw = subprocess.check_output(K + ['get', 'secret', 'grafana-credentials', '-n', NS, '-o', 'json'], text=True)
    value = json.loads(raw)
    value.pop('data', None)
    value['data'] = {'admin-user': '[ENMASCARADO]', 'admin-password': '[ENMASCARADO]'}
    value['metadata'].pop('annotations', None)
    (LOGS / '36-secret-enmascarado.txt').write_text('Comando: kubectl get secret grafana-credentials -n grafana-lab -o yaml (sanitizado en memoria)\nFecha: ' + datetime.now().isoformat() + '\n' + json.dumps(value, indent=2), encoding='utf-8')
    kub('logs', 'deploy/grafana', '-n', NS, '--tail=30', label='37-logs-grafana')
    kub('scale', 'deployment', 'grafana', '-n', NS, '--replicas=3')
    kub('rollout', 'status', 'deployment/grafana', '-n', NS, '--timeout=180s')

def argocd():
    kub('create', 'namespace', 'argocd', check=False)
    kub('apply', '--server-side', '--force-conflicts', '-n', 'argocd', '-f', 'https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml', label='40-argocd-instalacion', timeout=300)
    kub('wait', '--for=condition=Available', 'deployment', '--all', '-n', 'argocd', '--timeout=600s', label='41-argocd-ready', timeout=650)
    value = subprocess.check_output(K + ['get', 'secret', 'argocd-initial-admin-secret', '-n', 'argocd', '-o', 'jsonpath={.data.password}'], text=True)
    E['ARGOCD_ADMIN_PASSWORD'] = base64.b64decode(value).decode()
    ENV.write_text(''.join(f'{k}={v}\n' for k, v in E.items()), encoding='utf-8')
    print('Contraseña de Argo CD guardada exclusivamente en .env')

if __name__ == '__main__':
    {'deploy': deploy, 'demo': demo, 'argocd': argocd}[sys.argv[1]]()
