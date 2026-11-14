"""Cambia Git y verifica reconciliación automática; no aplica el Deployment."""
import json
import subprocess
import time
from lab import ROOT, kub, run

def wait_sync(revision, replicas, label):
    deadline = time.monotonic() + 360
    while time.monotonic() < deadline:
        raw = subprocess.check_output(['kubectl', '--context=minikube', 'get', 'application', 'grafana-lab', '-n', 'argocd', '-o', 'json'], text=True)
        app = json.loads(raw)
        status = app.get('status', {})
        if status.get('sync', {}).get('revision') == revision and status.get('sync', {}).get('status') == 'Synced' and status.get('health', {}).get('status') == 'Healthy':
            deployment = json.loads(subprocess.check_output(['kubectl', '--context=minikube', 'get', 'deployment', 'grafana', '-n', 'grafana-lab', '-o', 'json'], text=True))
            if deployment['spec']['replicas'] == replicas and deployment['status'].get('readyReplicas') == replicas:
                kub('get', 'application', 'grafana-lab', '-n', 'argocd', '-o', 'yaml', label=label)
                return
        time.sleep(5)
    raise RuntimeError('Argo CD no alcanzó la revisión y las réplicas esperadas')

if __name__ == '__main__':
    path = ROOT / 'manifests/04-deployment.yaml'
    for before, after, label in [(3, 4, '44-gitops-push-cuatro'), (4, 3, '47-gitops-restauracion')]:
        text = path.read_text(encoding='utf-8')
        assert f'  replicas: {before}\n' in text
        path.write_text(text.replace(f'  replicas: {before}\n', f'  replicas: {after}\n', 1), encoding='utf-8')
        run(['git', 'add', 'manifests/04-deployment.yaml'])
        run(['git', 'commit', '-m', f'GitOps: declarar {after} replicas de Grafana'])
        run(['git', 'push', 'origin', 'main'], label=label)
        sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        # Esperamos el sondeo natural de Argo CD, sin sync ni apply manuales.
        wait_sync(sha, after, '45-gitops-sync-cuatro' if after == 4 else '47b-gitops-sync-tres')
        kub('get', 'deploy,rs,pods', '-n', 'grafana-lab', '-o', 'wide', label='46-gitops-cuatro-replicas' if after == 4 else '48-estado-final')
