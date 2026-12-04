"""Informe del laboratorio Argo Rollouts con las evidencias existentes, sin inventar resultados.

1. Renderiza cada log de evidencias/rollouts/logs como imagen identificada (no es captura de terminal).
2. Genera informe/Informe_Argo_Rollouts.docx con el mismo formato del informe de Deployment/ReplicaSet.
"""
from pathlib import Path
import re
import textwrap
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
EVID = ROOT / 'evidencias/rollouts'
LOGS, SHOTS = EVID / 'logs', EVID / 'capturas'
REPO = 'https://github.com/YVghost/k8s-grafana-deployment'
STUDENT = 'Mateo Michael Ortega Vacas'


# ---------- Renderizado de logs ----------
def render_logs():
    font = ImageFont.truetype('C:/Windows/Fonts/consola.ttf', 18)
    for f in sorted(LOGS.glob('*.txt')):
        lines = ['EVIDENCIA: texto renderizado del log real (no es captura de terminal)', f.name, '']
        for line in f.read_text(encoding='utf-8').splitlines():
            lines.extend(textwrap.wrap(line, 118, replace_whitespace=False, drop_whitespace=False) or [''])
        for n, start in enumerate(range(0, len(lines), 48), 1):
            part = lines[start:start + 48]
            img = Image.new('RGB', (1240, 44 + len(part) * 24), '#101827')
            draw = ImageDraw.Draw(img)
            for i, line in enumerate(part):
                head = start == 0 and i < 3
                draw.text((20, 20 + i * 24), line, font=font, fill='#bce5d1' if head else '#e1e8f0')
            img.save(SHOTS / f'terminal-{f.stem}-{n:02d}.png')


def trimmed(path):
    """Recorta el área vacía inferior/derecha de las capturas de navegador."""
    img = Image.open(path).convert('RGB')
    left = 240 if img.width > 1700 else 0  # se ignora la barra lateral de Argo CD
    area = img.crop((left, 0, img.width, img.height))
    bg = Image.new('RGB', area.size, area.getpixel((area.width - 5, area.height - 5)))
    box = ImageChops.difference(area, bg).getbbox()
    box = box and (box[0] + left, box[1], box[2] + left, box[3])
    if box and (box[3] < img.height - 60 or box[2] < img.width - 60):
        img = img.crop((0, 0, min(img.width, box[2] + 40), min(img.height, box[3] + 40)))
        out = path.with_name(path.stem + '-recorte.png')
        img.save(out)
        return out
    return path


# ---------- Documento ----------
D = Document()
normal = D.styles['Normal']
normal.font.name = 'Calibri'
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(7)
for section in D.sections:
    section.header.paragraphs[0].text = 'UDLA | Laboratorio de Kubernetes | Argo Rollouts'
    footer = section.footer.paragraphs[0]
    footer.alignment = 2
    footer.add_run('Página ')
    field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)


def para(text, bold_prefix=None):
    p = D.add_paragraph()
    if bold_prefix:
        p.add_run(bold_prefix).bold = True
    p.add_run(text)
    return p


def title(text): D.add_heading(text, level=1)
def sub(text): D.add_heading(text, level=2)
def bullet(text): D.add_paragraph(text, style='List Bullet')


def code(text):
    p = D.add_paragraph(); r = p.add_run(text.rstrip('\n')); r.font.name = 'Consolas'; r.font.size = Pt(9)


def link(url, label=None):
    p = D.add_paragraph()
    h = OxmlElement('w:hyperlink')
    h.set(qn('r:id'), p.part.relate_to(url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True))
    r = OxmlElement('w:r'); pr = OxmlElement('w:rPr'); color = OxmlElement('w:color'); color.set(qn('w:val'), '0563C1')
    u = OxmlElement('w:u'); u.set(qn('w:val'), 'single'); pr.append(color); pr.append(u); r.append(pr)
    t = OxmlElement('w:t'); t.text = label or url; r.append(t); h.append(r); p._p.append(h)


def table(header, rows, widths=None):
    t = D.add_table(rows=1, cols=len(header))
    t.style = 'Light Grid Accent 1'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, text in zip(t.rows[0].cells, header):
        cell.text = ''; cell.paragraphs[0].add_run(text).bold = True
    for row in rows:
        cells = t.add_row().cells
        for cell, text in zip(cells, row):
            cell.text = str(text)
    for row in t.rows:
        for i, cell in enumerate(row.cells):
            for p in cell.paragraphs:
                for r in p.runs: r.font.size = Pt(9.5)
            if widths: cell.width = Inches(widths[i])
    D.add_paragraph()


fig = 0
def image(path, caption):
    global fig
    if not path.exists():
        para(f'[Captura pendiente: {path.name}]'); return
    fig += 1
    D.add_picture(str(trimmed(path) if not path.name.startswith('terminal-') else path), width=Inches(6.2))
    D.add_paragraph(f'Figura {fig}. {caption}', style='Caption')


def evidence(stem, heading, note=None):
    files = sorted(LOGS.glob(stem + '*.txt'))
    if not files:
        para('Evidencia pendiente: ' + heading); return
    f = files[0]
    sub(heading)
    first = f.read_text(encoding='utf-8').split('\n\n', 1)[0]
    para(first)
    if note:
        para(note)
    pages = sorted(SHOTS.glob(f'terminal-{f.stem}-*.png'))
    for i, png in enumerate(pages, 1):
        suffix = f' (parte {i} de {len(pages)})' if len(pages) > 1 else ''
        image(png, f'{heading}{suffix}. Renderizado del log real; salida íntegra en {f.name}.')


def counts(stem):
    files = sorted(LOGS.glob(stem + '*.txt'))
    if not files:
        return {}
    text = files[0].read_text(encoding='utf-8')
    return {m.group(1): int(m.group(2)) for m in re.finditer(r'Grafana (\S+): (\d+)/\d+', text)}


def shot(name, caption):
    image(SHOTS / name, caption)


def main():
    render_logs()
    D.add_heading('Despliegue progresivo con Argo Rollouts: estrategias Canary y Blue-Green', 0)
    para('Materia: DevOps / Kubernetes')
    para('Estudiante: ' + STUDENT)
    para('Tarea individual — Fecha de ejecución: 4 de diciembre de 2026')
    para('Repositorio público:'); link(REPO)
    para('Entregables: manifiestos Rollout, Application de Argo CD, automatización, logs, capturas e informe. '
         'Las imágenes de navegador (Argo CD y Grafana) son capturas reales; las imágenes de terminal son '
         'representaciones de salidas reales guardadas en texto, identificadas como tales en cada figura.')
    D.add_page_break()

    title('1. Objetivo')
    para('Implementar un mecanismo de despliegue progresivo con Argo Rollouts en el clúster Minikube del laboratorio anterior, '
         'reemplazando el recurso Deployment por un recurso Rollout. Se libera una nueva versión de Grafana (v1 = 10.4.2, '
         'v2 = 11.1.0) mediante la estrategia Canary con incrementos de 20 % y pausas de validación, y mediante la estrategia '
         'Blue-Green con entorno de vista previa y promoción manual. Finalmente se simula una versión defectuosa (v3), se '
         'detiene su avance con abort y se ejecuta el rollback a la versión estable, verificando en cada etapa el reparto '
         'real del tráfico.')

    title('2. Marco teórico')
    for name, text in [
        ('Argo Rollouts', 'Controlador y conjunto de CRD de Kubernetes que añade estrategias de entrega progresiva (Canary, '
         'Blue-Green, análisis y experimentos) que el Deployment nativo no ofrece. Se instala en el namespace argo-rollouts y '
         'administra ReplicaSets de la misma forma que un Deployment.'),
        ('Rollout frente a Deployment', 'El Rollout (argoproj.io/v1alpha1) mantiene la misma plantilla de Pods, selector y '
         'réplicas que un Deployment, pero reemplaza spec.strategy por canary o blueGreen. El Deployment solo admite '
         'RollingUpdate o Recreate y no puede detenerse en un porcentaje intermedio ni esperar una aprobación.'),
        ('Estrategia Canary', 'La versión nueva recibe primero una fracción pequeña del tráfico. Los pasos setWeight '
         'definen el porcentaje y los pasos pause detienen el avance. Sin malla de servicio ni ingress con pesos, Argo '
         'Rollouts aproxima el porcentaje con el número de Pods: con 5 réplicas, cada Pod equivale al 20 %.'),
        ('Estrategia Blue-Green', 'La versión nueva (green) se despliega completa junto a la actual (blue). El Service '
         'active sigue apuntando a blue y el Service preview a green. Al promover, Argo Rollouts cambia el selector del '
         'Service active al hash del ReplicaSet green: el cambio es instantáneo y blue permanece un tiempo para volver atrás.'),
        ('Pausas y promoción manual', 'pause: {} detiene el Rollout indefinidamente hasta una promoción explícita. '
         'pause: {duration: 3m} abre una ventana de validación y continúa al vencer. La promoción elimina '
         'status.pauseConditions, que es lo que hace kubectl argo rollouts promote.'),
        ('Abort y rollback', 'abort devuelve inmediatamente todo el tráfico a la versión estable y escala a cero la '
         'versión nueva; el Rollout queda Degraded hasta que se declare una versión válida. El rollback consiste en volver '
         'a declarar la plantilla estable: con GitOps se hace con git revert; de forma imperativa con kubectl argo rollouts '
         'undo. Si la plantilla coincide con el ReplicaSet estable, Argo Rollouts no repite los pasos.'),
        ('Argo CD y GitOps', 'Argo CD, ya instalado en el laboratorio anterior, sincroniza los manifiestos de rollouts/manifests '
         'desde Git. Los cambios de versión se publican con commits; la promoción y el abort modifican solo el status del '
         'Rollout, que Argo CD no reconcilia, por lo que selfHeal no interfiere con la operación manual.')]:
        sub(name); para(text)
    para('Relación: Git → Argo CD → Rollout → ReplicaSet estable + ReplicaSet canary/green → Pods ← Service ← usuario.')

    title('3. Cumplimiento de las condiciones obligatorias')
    table(['Condición', 'Implementación', 'Evidencia'], [
        ['Rollout en lugar de Deployment', 'kind: Rollout (grafana-canary y grafana-bluegreen)', 'Sección 4; logs 06, 07'],
        ['Canary con incrementos de 20 %', 'setWeight 20, 40, 60, 80 y 100 % final con 5 réplicas', 'Logs 11–25; tabla 2'],
        ['Pausas entre etapas', 'pause tras cada setWeight', 'Logs 11, 14, 18, 21'],
        ['Duración de pausa para validación', 'pause {duration: 3m} en 40 % y 60 %', 'Logs 15, 17, 20'],
        ['Imágenes diferenciadas v1 y v2', 'grafana/grafana:10.4.2 y grafana/grafana:11.1.0', 'Logs 09, 25; figuras de Grafana'],
        ['Promoción manual', 'pause {} en 20 % y 80 %; promoción en Blue-Green (autoPromotionEnabled: false)', 'Logs 13, 23, 57'],
        ['Rollback con problema simulado', 'v3 defectuosa → abort → git revert', 'Logs 30–40'],
        ['Estrategia Blue-Green', 'Services active/preview y promoción manual', 'Logs 50–61'],
    ], widths=[1.8, 2.8, 1.6])

    title('4. Diseño y configuración')
    para('Namespace rollouts-lab administrado por la Application rollouts-lab de Argo CD (repoURL del repositorio público, ruta '
         'rollouts/manifests, prune y selfHeal). Contiene: Rollout grafana-canary (5 réplicas) con Service NodePort 30310; '
         'Rollout grafana-bluegreen (2 réplicas) con Services grafana-bg-active (30320) y grafana-bg-preview (30321); y un '
         'Deployment tester con curl, usado para enviar 100 peticiones reales al Service y contar la versión que responde '
         'en /api/health. Cada Pod lleva la etiqueta version (v1, v2 o v3) para distinguir las versiones en kubectl.')
    para('Se conserva Grafana para dar continuidad al laboratorio anterior; las versiones 10.4.2 y 11.1.0 son imágenes '
         'oficiales distintas y el endpoint /api/health informa la versión que atiende cada petición.')
    canary_yaml = (ROOT / 'rollouts/manifests/02-canary-rollout.yaml').read_text(encoding='utf-8')
    sub('02-canary-rollout.yaml (estrategia)')
    code(canary_yaml[canary_yaml.index('  strategy:'):] if '  strategy:' in canary_yaml else canary_yaml)
    bg_yaml = (ROOT / 'rollouts/manifests/04-bluegreen-rollout.yaml').read_text(encoding='utf-8')
    sub('04-bluegreen-rollout.yaml (estrategia)')
    code(bg_yaml[bg_yaml.index('  strategy:'):])
    sub('Pasos del Canary')
    table(['Índice', 'Paso', 'Tráfico a v2', 'Tipo de control'], [
        ['0', 'setWeight: 20', '20 % (1 de 5 Pods)', '—'],
        ['1', 'pause: {}', '20 %', 'Manual: espera promoción'],
        ['2', 'setWeight: 40', '40 % (2 de 5)', '—'],
        ['3', 'pause: {duration: 3m}', '40 %', 'Ventana de validación de 3 min'],
        ['4', 'setWeight: 60', '60 % (3 de 5)', '—'],
        ['5', 'pause: {duration: 3m}', '60 %', 'Ventana de validación de 3 min'],
        ['6', 'setWeight: 80', '80 % (4 de 5)', '—'],
        ['7', 'pause: {}', '80 %', 'Manual: aprobación final'],
        ['—', 'fin de pasos', '100 %', 'v2 pasa a ser estable'],
    ], widths=[0.7, 1.8, 1.7, 2.0])
    para('maxSurge: 1 y maxUnavailable: 0 mantienen las 5 réplicas disponibles durante cada cambio. progressDeadlineSeconds: 300 '
         'marca el Rollout como degradado si una versión no queda disponible en 5 minutos.')

    title('5. Instalación de Argo Rollouts y estado inicial')
    para('El controlador se instala desde el manifiesto oficial de la última versión con aplicación server-side, como se '
         'hizo con Argo CD: el CRD de Rollout supera el límite de 256 KiB de la anotación last-applied de kubectl apply '
         'tradicional (el primer intento devolvió ese error).')
    for stem, h in [('01-', 'Instalación del controlador Argo Rollouts'), ('02-', 'Controlador disponible'),
                    ('03-', 'CRD y Pod del controlador'), ('04-', 'Application rollouts-lab en Argo CD'),
                    ('05-', 'Application sincronizada desde Git'), ('06-', 'Recursos iniciales del namespace'),
                    ('07-', 'Estrategia Canary aplicada en el clúster'), ('08-', 'Rollout canary estable en v1'),
                    ('09-', 'Tráfico inicial: 100 % v1')]:
        evidence(stem, h)
    shot('argocd-01-rollouts-v1.png', 'Argo CD: Application rollouts-lab Synced/Healthy; Rollouts con un único ReplicaSet v1.')

    title('6. Estrategia Canary: liberación progresiva de v2')
    para('La versión 2 se publica modificando la imagen y la etiqueta version en Git. Argo CD sincroniza el commit y Argo '
         'Rollouts crea un ReplicaSet nuevo que avanza por los pasos definidos. En cada pausa se verifica el estado del '
         'Rollout y se mide el reparto real del tráfico con 100 peticiones.')
    evidence('10-', 'Publicación de v2 en Git')
    evidence('11-', 'Canary al 20 %: pausa manual (paso 1)')
    evidence('12-', 'Tráfico observado al 20 %')
    shot('argocd-02-canary-20-pausado.png', 'Argo CD: Rollout en estado Suspended (pausa manual) con ReplicaSets estable y canary.')
    evidence('13-', 'Promoción manual desde el 20 %',
             'El plugin kubectl-argo-rollouts no se instaló en este equipo; se aplica el mismo cambio que realiza '
             '«kubectl argo rollouts promote»: eliminar status.pauseConditions del Rollout.')
    evidence('14-', 'Canary al 40 %: pausa temporizada (paso 3)')
    evidence('15-', 'Condición de pausa con hora de inicio')
    evidence('16-', 'Tráfico observado al 40 %')
    evidence('17-', 'Avance automático al vencer la ventana de 3 minutos',
             'No se ejecutó ninguna promoción: el paso cambia solo cuando transcurre la duración configurada.')
    evidence('18-', 'Canary al 60 %: pausa temporizada (paso 5)')
    evidence('19-', 'Tráfico observado al 60 %')
    evidence('20-', 'Avance automático desde el 60 %')
    evidence('21-', 'Canary al 80 %: pausa manual final (paso 7)')
    evidence('22-', 'Tráfico observado al 80 %')
    shot('argocd-03-canary-80-pausado.png', 'Argo CD: Canary al 80 % — cuatro Pods v2 y un Pod v1 a la espera de aprobación.')
    evidence('23-', 'Promoción manual final')
    evidence('24-', 'v2 estable al 100 %')
    evidence('25-', 'Tráfico observado al 100 %')
    evidence('26-', 'Historial de ReplicaSets del Rollout')
    sub('Resumen del reparto de tráfico observado')
    rows = []
    for stem, step in [('09-', 'Inicial (v1)'), ('12-', 'setWeight 20'), ('16-', 'setWeight 40'), ('19-', 'setWeight 60'),
                       ('22-', 'setWeight 80'), ('25-', 'Promoción completa')]:
        c = counts(stem)
        total = sum(c.values()) or 1
        rows.append([step, c.get('10.4.2', 0), c.get('11.1.0', 0), f"{100 * c.get('11.1.0', 0) / total:.0f} %"])
    table(['Etapa', 'Respuestas v1 (10.4.2)', 'Respuestas v2 (11.1.0)', '% v2 observado'], rows, widths=[1.8, 1.5, 1.5, 1.4])
    para('El balanceo de kube-proxy es aleatorio por conexión, por lo que el porcentaje observado se aproxima al peso '
         'configurado sin ser exacto. Para un reparto exacto e independiente del número de Pods se requiere un controlador de '
         'tráfico (NGINX Ingress, Istio, Gateway API) configurado en trafficRouting.')

    title('7. Simulación de un problema y rollback')
    para('Se publica una versión v3 con una configuración defectuosa: Grafana apunta a una base de datos PostgreSQL '
         'inexistente y no puede iniciar. El Pod canary entra en CrashLoopBackOff y nunca supera la readinessProbe, por lo que '
         'el Service no le envía tráfico: los usuarios siguen atendidos por v2. Se aborta el Rollout y se ejecuta el rollback '
         'revirtiendo el commit en Git.')
    evidence('30-', 'Publicación de v3 defectuosa')
    evidence('31-', 'Fallo detectado: Pod v3 en CrashLoopBackOff')
    evidence('32-', 'Causa del fallo en los logs del Pod v3')
    evidence('33-', 'Tráfico durante el fallo: usuarios atendidos por v2')
    shot('argocd-04-canary-v3-fallo.png', 'Argo CD: Pod canary v3 con error mientras v2 atiende el tráfico.')
    evidence('34-', 'Abort del Rollout', 'Equivalente a «kubectl argo rollouts abort grafana-canary».')
    evidence('35-', 'Estado tras abort: Degraded y canary escalado a cero')
    evidence('36-', 'Tráfico tras abort')
    shot('argocd-05-canary-abortado.png', 'Argo CD: Rollout Degraded por RolloutAborted; solo quedan Pods de la versión estable.')
    evidence('37-', 'Rollback declarativo con git revert',
             'Equivalente imperativo: «kubectl argo rollouts undo grafana-canary». Con Argo CD y selfHeal, el rollback debe '
             'hacerse en Git; un cambio solo en el clúster sería revertido a la versión declarada.')
    evidence('38-', 'Rollout saludable en v2 tras el rollback',
             'El ReplicaSet v2 (68c46c569) se reutiliza sin crear Pods nuevos ni repetir los pasos del Canary; '
             'Argo Rollouts le asigna la revisión 4 porque vuelve a ser la plantilla vigente.')
    evidence('39-', 'Tráfico tras el rollback')
    evidence('40-', 'Historial de ReplicaSets tras el rollback')

    title('8. Estrategia Blue-Green')
    para('El Rollout grafana-bluegreen publica v2 en el Service preview mientras el Service active continúa en v1. Con '
         'autoPromotionEnabled: false el Rollout queda en pausa hasta la promoción manual, que cambia el selector del Service '
         'active al ReplicaSet green. Blue se mantiene 60 segundos (scaleDownDelaySeconds) para un retorno rápido.')
    for stem, h in [('50-', 'Blue-Green inicial: v1 activa'), ('51-', 'Selectores de los Services en v1'),
                    ('52-', 'Publicación de v2 en Git'), ('53-', 'Green desplegada y en pausa'),
                    ('54-', 'Services active y preview apuntando a ReplicaSets distintos'),
                    ('55-', 'Tráfico del Service active: v1'), ('56-', 'Tráfico del Service preview: v2')]:
        evidence(stem, h)
    shot('grafana-01-bg-active-v1.png', 'Grafana servido por grafana-bg-active antes de promover (pie de página v10.4.2).')
    shot('grafana-02-bg-preview-v2.png', 'Grafana servido por grafana-bg-preview: versión green v11.1.0 en validación.')
    shot('argocd-06-bluegreen-preview.png', 'Argo CD: Rollout Blue-Green suspendido con ReplicaSets blue y green activos.')
    for stem, h in [('57-', 'Promoción manual Blue-Green'), ('58-', 'Estado tras la promoción'),
                    ('59-', 'Selector del Service active cambiado a green'), ('60-', 'Tráfico del Service active: v2'),
                    ('61-', 'Blue escalado a cero tras scaleDownDelaySeconds')]:
        evidence(stem, h)
    shot('grafana-03-bg-active-v2.png', 'Grafana servido por grafana-bg-active después de la promoción (v11.1.0).')

    title('9. Estado final')
    evidence('70-', 'Application final en Argo CD')
    evidence('71-', 'Recursos finales del namespace rollouts-lab')
    shot('argocd-07-estado-final.png', 'Argo CD: estado final Synced/Healthy con ambos Rollouts en v2.')

    title('10. Comandos de operación')
    para('Comandos equivalentes con el plugin oficial kubectl-argo-rollouts, útiles para operar el laboratorio:')
    code('kubectl argo rollouts get rollout grafana-canary -n rollouts-lab --watch\n'
         'kubectl argo rollouts promote grafana-canary -n rollouts-lab        # avanza una pausa\n'
         'kubectl argo rollouts promote grafana-canary -n rollouts-lab --full # salta los pasos restantes\n'
         'kubectl argo rollouts abort grafana-canary -n rollouts-lab          # todo el tráfico a la versión estable\n'
         'kubectl argo rollouts undo grafana-canary -n rollouts-lab           # rollback a la revisión anterior\n'
         'kubectl argo rollouts promote grafana-bluegreen -n rollouts-lab     # preview -> active\n'
         'kubectl argo rollouts dashboard                                     # interfaz web en :3100')
    para('Ejecución reproducible del laboratorio completo (ver README del repositorio):')
    code('.venv/Scripts/python.exe scripts/rollouts.py            # install, app, canary, rollback, bluegreen, final\n'
         '.venv/Scripts/python.exe scripts/rollouts_report.py     # renderiza logs y genera este informe')

    title('11. Conclusiones y recomendaciones')
    para('El recurso Rollout permitió liberar Grafana 11.1.0 de forma controlada: el tráfico hacia v2 creció en etapas de '
         '20 % y en cada pausa se comprobó el estado del Rollout y el reparto real de peticiones antes de continuar. Las '
         'pausas indefinidas funcionaron como puertas de aprobación manual y las pausas de 3 minutos como ventanas de '
         'validación que avanzan solas.')
    para('La simulación de v3 defectuosa mostró el valor de la estrategia: el fallo quedó limitado a un Pod canary que '
         'nunca recibió tráfico porque no superó la readinessProbe; el abort devolvió de inmediato la capacidad completa a v2 '
         'y el git revert restauró el estado declarado sin repetir los pasos, ya que la plantilla coincidía con el ReplicaSet '
         'estable.')
    para('Blue-Green ofrece validación completa de la versión nueva en un Service separado y un cambio de tráfico '
         'instantáneo, a cambio de duplicar temporalmente los recursos. Canary consume menos recursos y limita el radio de '
         'impacto, pero mantiene dos versiones atendiendo usuarios a la vez.')
    para('Recomendaciones: utilizar un controlador de tráfico para pesos exactos; automatizar la validación con '
         'AnalysisTemplate y métricas de Prometheus para abortar sin intervención humana; usar progressDeadlineAbort; y '
         'mantener el rollback en Git cuando Argo CD gestiona la aplicación con selfHeal.')
    para('Repositorio del proyecto:'); link(REPO)

    title('12. Referencias')
    for url in ['https://argoproj.github.io/argo-rollouts/', 'https://argoproj.github.io/argo-rollouts/features/canary/',
                'https://argoproj.github.io/argo-rollouts/features/bluegreen/',
                'https://argoproj.github.io/argo-rollouts/features/specification/',
                'https://argoproj.github.io/argo-rollouts/generated/kubectl-argo-rollouts/kubectl-argo-rollouts/',
                'https://argo-cd.readthedocs.io/en/stable/',
                'https://kubernetes.io/docs/concepts/workloads/controllers/deployment/']:
        link(url)
    para('Documentación oficial consultada el 4 de diciembre de 2026.')

    out = ROOT / 'informe'; out.mkdir(exist_ok=True)
    target = out / 'Informe_Argo_Rollouts.docx'
    D.save(target)
    print(target, f'({fig} figuras)')


if __name__ == '__main__':
    main()
