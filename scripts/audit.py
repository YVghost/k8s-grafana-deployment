"""Audita archivos rastreados y parches históricos antes de publicar."""
import base64
import subprocess
import zipfile
from lab import E, ROOT

files = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
values = []
for k in ('GRAFANA_ADMIN_PASSWORD', 'ARGOCD_ADMIN_PASSWORD'):
    v = E.get(k, '')
    if v:
        values.extend([v.encode(), base64.b64encode(v.encode())])
assert '.env' not in files, '.env está rastreado'
assert not any(name.startswith(('informe/', 'evidencias/')) for name in files), 'Informe o evidencias están rastreados'
history = subprocess.run(['git', 'log', '-p', '--all'], cwd=ROOT, capture_output=True).stdout
assert not any(v in history for v in values), 'Credencial real en historial'
for name in filter(None, files):
    p = ROOT / name
    data = p.read_bytes()
    assert not any(v in data for v in values), 'Credencial real en ' + name
    if p.suffix == '.docx':
        with zipfile.ZipFile(p) as z:
            for item in z.namelist():
                assert not any(v in z.read(item) for v in values), 'Credencial en DOCX'
print('PASS: .env excluido; sin contraseñas reales ni sus base64 en archivos rastreados, DOCX o historial Git.')
