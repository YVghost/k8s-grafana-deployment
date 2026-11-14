"""Publicación autorizada del laboratorio y alta de Application GitOps."""
import json
import shutil
import subprocess
from lab import ROOT, E, ENV, run, kub
from gitops import wait_sync

gh = shutil.which('gh') or 'C:/Program Files/GitHub CLI/gh.exe'
run([gh, 'auth', 'status'])
login = subprocess.check_output([gh, 'api', 'user', '--jq', '.login'], text=True).strip()
url = f'https://github.com/{login}/k8s-grafana-deployment'
E['GITHUB_REPO_URL'] = url
ENV.write_text(''.join(f'{k}={v}\n' for k, v in E.items()), encoding='utf-8')
application = ROOT / 'argocd/application.yaml'
application.write_text(application.read_text(encoding='utf-8').replace('https://github.com/REEMPLAZAR/k8s-grafana-deployment.git', url + '.git'), encoding='utf-8')
readme = ROOT / 'README.md'
text = readme.read_text(encoding='utf-8')
if 'Repositorio público del laboratorio:' not in text:
    readme.write_text(text.replace('# Grafana en Kubernetes: Deployment y ReplicaSet\n', '# Grafana en Kubernetes: Deployment y ReplicaSet\n\nRepositorio público del laboratorio: ' + url + '\n'), encoding='utf-8')
run(['git', 'add', '.'])
run([str(ROOT / '.venv/Scripts/python.exe'), 'scripts/audit.py'])
run(['git', 'status', '--short'])
run(['git', 'ls-files', '.env'])
run(['git', 'commit', '-m', 'Publicar manifiestos, scripts y Application; entregables solo locales'])
# No se toma control de un repositorio preexistente del mismo nombre.
check = subprocess.run([gh, 'repo', 'view', f'{login}/k8s-grafana-deployment', '--json', 'name'], capture_output=True)
if check.returncode == 0:
    raise RuntimeError('Ya existe ese repositorio en GitHub. Revisar antes de publicar para evitar mezclar proyectos.')
run([gh, 'repo', 'create', 'k8s-grafana-deployment', '--public', '--source=.', '--push'], timeout=300, label='42a-repositorio-publico')
kub('apply', '-f', 'argocd/application.yaml', label='42-application')
sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
wait_sync(sha, 3, '43-application-synced-healthy')
print('Repositorio y Application listos: ' + url)
