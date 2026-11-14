"""Comprueba API sin publicar contraseñas en argumentos o evidencia."""
from lab import run, E, ROOT
import re

run(['curl.exe', '--fail', '--silent', '--show-error', 'http://localhost:3000/api/health'], label='38-api-health')
config = f'user = "{E["GRAFANA_ADMIN_USER"]}:{E["GRAFANA_ADMIN_PASSWORD"]}"\n'
run(['curl.exe', '--fail', '--silent', '--show-error', '--config', '-', 'http://localhost:3000/api/org'], input=config,
    label='39-api-org-autenticada', display='curl.exe --fail --config - http://localhost:3000/api/org (credenciales desde .env por stdin)')
path = ROOT / '.runtime/minikube-service.log'
text = path.read_text(encoding='utf-8', errors='replace')
urls = re.findall(r'http://(?:127\.0\.0\.1|localhost):\d+', text)
if not urls:
    raise RuntimeError('No se encontró URL del túnel minikube')
run(['curl.exe', '--fail', '--silent', '--show-error', urls[0] + '/api/health'], label='39b-nodeport-tunel')
