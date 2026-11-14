"""Genera informe formal con evidencias existentes, sin inventar resultados."""
from pathlib import Path
import subprocess
import shutil
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
E = dict(x.split('=', 1) for x in (ROOT / '.env').read_text(encoding='utf-8').splitlines() if x and not x.startswith('#'))
REPO = E.get('GITHUB_REPO_URL') or 'Pendiente de autenticación y publicación en GitHub'
D = Document()
normal = D.styles['Normal']
normal.font.name = 'Calibri'
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(7)
for section in D.sections:
    section.header.paragraphs[0].text = 'UDLA | Laboratorio de Kubernetes | Grafana'
    footer = section.footer.paragraphs[0]
    footer.alignment = 2
    footer.add_run('Página ')
    field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)

def para(text): D.add_paragraph(text)
def title(text): D.add_heading(text, level=1)
def link(url, label=None):
    if not url.startswith('http'):
        para(url); return
    p = D.add_paragraph()
    h = OxmlElement('w:hyperlink')
    h.set(qn('r:id'), p.part.relate_to(url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True))
    r = OxmlElement('w:r'); pr = OxmlElement('w:rPr'); color = OxmlElement('w:color'); color.set(qn('w:val'), '0563C1'); pr.append(color); r.append(pr)
    t = OxmlElement('w:t'); t.text = label or url; r.append(t); h.append(r); p._p.append(h)

fig = 0
def image(name, caption):
    global fig
    path = ROOT / 'evidencias/capturas' / name
    if path.exists():
        fig += 1
        D.add_picture(str(path), width=Inches(6.2))
        D.add_paragraph(f'Figura {fig}. {caption}', style='Caption')

def evidence(stem, explanation):
    files = sorted((ROOT / 'evidencias/logs').glob(stem + '*.txt'))
    if not files:
        para('Evidencia pendiente: ' + explanation); return
    f = files[0]
    D.add_heading(explanation, level=2)
    text = f.read_text(encoding='utf-8')
    para(text.split('\n\n', 1)[0])
    image('terminal-' + f.stem + '-01.png', explanation + '. Renderizado del log real; salida íntegra en ' + f.name + '.')

D.add_heading('Deployment y ReplicaSet en Kubernetes con Grafana', 0)
para('Materia: DevOps / Kubernetes')
para('Estudiante: Mateo Nicolás Herrera Morales')
para('Universidad de las Américas (UDLA)')
para('Fecha: 14 de noviembre de 2026 — Quito, Ecuador')
para('Repositorio público:'); link(REPO)
if not E.get('GITHUB_REPO_URL'):
    para('ESTADO DE ENTREGA: despliegue y demostraciones locales verificados. Pendientes por autenticación de GitHub: publicación del repositorio público, Application vinculada, prueba GitOps y captura Synced/Healthy. Este documento deberá regenerarse al completar esas etapas.')
para('Entregables: manifiestos, automatización, logs, capturas e informe. Las imágenes de navegador son capturas reales; las imágenes de terminal son representaciones de salidas reales guardadas en texto.')
D.add_page_break()
title('1. Objetivo')
para('Desplegar Grafana en un clúster local Minikube y comprobar experimentalmente la relación Pod–ReplicaSet–Deployment, la autorreparación, el escalado horizontal, la actualización progresiva y la reversión de versiones. Exponer la plataforma mediante Service NodePort y port-forward e integrar la configuración declarativa con Argo CD y un repositorio público.')
title('2. Marco teórico')
for name, text in [
    ('Pod', 'Unidad mínima desplegable de Kubernetes. Agrupa contenedores que comparten red y volúmenes. Los Pods son reemplazables y tienen identificadores únicos.'),
    ('ReplicaSet', 'Controlador que compara el número deseado de Pods con los existentes y crea o elimina instancias según un selector de etiquetas. Reemplaza Pods eliminados, pero no ofrece por sí mismo el flujo de rolling update y rollback de un Deployment.'),
    ('Deployment', 'Declara una plantilla de Pods y administra ReplicaSets. Una modificación de la plantilla genera una revisión y normalmente un nuevo ReplicaSet. Cambiar únicamente replicas escala el conjunto, sin crear una nueva plantilla.'),
    ('Service', 'Proporciona una dirección estable y selecciona Pods mediante etiquetas. NodePort publica un puerto del nodo; port-forward establece un túnel local de desarrollo.'),
    ('Secret y ConfigMap', 'Secret almacena credenciales y ConfigMap configura la aplicación sin incorporar esos valores a la imagen. Base64 en un Secret no equivale a cifrado; el control de acceso al API sigue siendo necesario.'),
    ('Argo CD y GitOps', 'Argo CD compara el estado deseado en Git con el estado del clúster y lo reconcilia. automated permite sincronización automática, prune retira recursos rastreados eliminados de Git y selfHeal corrige divergencias manuales.')]:
    D.add_heading(name, level=2); para(text)
para('Relación: Deployment → ReplicaSet → Pods ← Service ← usuario. ConfigMap y Secret se consumen en los Pods. Git → Argo CD → clúster describe el flujo de entrega declarativa.')
title('3. Grafana: elección y usos')
para('Grafana es una plataforma de visualización y observabilidad que consulta fuentes de datos y presenta paneles y alertas. Se eligió por su interfaz web, su imagen oficial y la posibilidad de verificar salud, autenticación y visualización desde un despliegue pequeño.')
for item in ['Monitoreo de CPU, memoria y disponibilidad de infraestructura al consultar Prometheus.', 'Observabilidad de microservicios: correlación de métricas, logs y trazas mediante fuentes compatibles.', 'Dashboards de negocio: ventas, operaciones e indicadores de servicio.', 'Alertas sobre umbrales y tendencias para facilitar la respuesta operativa.', 'Visualización de sensores e IoT y análisis de series temporales.']:
    D.add_paragraph(item, style='List Bullet')
para('Deployment y ReplicaSet se utilizan para sostener capacidad de servicio, escalar horizontalmente y reemplazar procesos fallidos. Deployment añade actualizaciones progresivas y rollback. En este laboratorio el dashboard usa TestData: sus datos son simulados y no representan mediciones del clúster.')
title('4. Diseño y configuración')
para('Namespace grafana-lab, Deployment grafana con tres réplicas, Service 3000/NodePort 30300, ConfigMap de configuración, Secret privado y ReplicaSet independiente con etiquetas distintas. El Service solo selecciona app=grafana; no envía tráfico al ReplicaSet de demostración.')
para('Cada Pod utiliza emptyDir y una base SQLite propia. El PVC de 1 Gi ReadWriteOnce se crea como ejemplo pero no se monta. ReadWriteOnce se refiere a un nodo, no a un único Pod. Compartir SQLite entre instancias no resuelve la consistencia de Grafana. El laboratorio demuestra redundancia de procesos; la alta disponibilidad real requiere base PostgreSQL/MySQL compartida y varios nodos.')
for filename in ['04-deployment.yaml', '05-service.yaml']:
    D.add_heading(filename, level=2)
    text = (ROOT / 'manifests' / filename).read_text(encoding='utf-8')
    # Extractos precisos, no transcripción completa de todas las páginas.
    for block in (text.split('  template:')[0],) if filename.startswith('04') else (text,):
        p = D.add_paragraph(); r = p.add_run(block); r.font.name = 'Consolas'; r.font.size = Pt(9)
para('El contenedor usa secretKeyRef para GF_SECURITY_ADMIN_USER y GF_SECURITY_ADMIN_PASSWORD; monta grafana.ini, datasource y dashboard desde ConfigMap. Requests: 100m CPU/128Mi. Limits: 500m/512Mi. Readiness y liveness consultan /api/health en 3000. El historial conserva cinco revisiones; maxSurge=1 y maxUnavailable=0 mantienen capacidad durante el rollout si los recursos y las probes lo permiten.')
title('5. Desarrollo y resultados experimentales')
steps = [
 ('00a-', 'Estado del clúster Minikube'), ('00b-', 'Nodo listo para ejecutar cargas'),
 ('02-', 'Creación del Secret privado desde .env'), ('03-', 'Despliegue inicial disponible'),
 ('10-', 'Recursos y exposición NodePort'), ('11-', 'Etiquetas y jerarquía de controladores'),
 ('12-', 'Propietario del Pod: ReplicaSet'), ('13-', 'Propietario del ReplicaSet: Deployment'),
 ('14-', 'Descripción del Deployment y estrategia'), ('16-', 'Eliminación controlada de un Pod'),
 ('17-', 'Autorreparación observada con watch acotado'), ('18-', 'Pods disponibles tras la sustitución'),
 ('20-', 'Escalado a cinco réplicas'), ('21-', 'Resultado del escalado a cinco'),
 ('23-', 'Reducción a dos réplicas'), ('24-', 'Resultado de la reducción'),
 ('26-', 'Actualización de imagen a Grafana 11.1.0'), ('27-', 'Finalización de la actualización progresiva'),
 ('28-', 'ReplicaSets antiguo y nuevo'), ('29-', 'Historial de revisiones'), ('29b-', 'Historial con anotaciones corregidas'),
 ('30-', 'Rollback de la revisión'), ('31-', 'ReplicaSets después de rollback'),
 ('32-', 'ReplicaSet independiente'), ('33-', 'Borrado de un Pod del ReplicaSet independiente'),
 ('34-', 'Recreación del Pod independiente'), ('35-', 'Estado final de la demo independiente'),
 ('36-', 'Secret con valores enmascarados'), ('37-', 'Logs de la plataforma'),
 ('38-', 'Endpoint de salud'), ('39-', 'Acceso autenticado a la organización')]
for stem, explanation in steps: evidence(stem, explanation)
para('Los watches finalizan intencionalmente por timeout: el código 124 representa el límite de observación, no un fallo de Kubernetes. Después se comprueba readiness y cambio de UID. Los logs completos incluyen las observaciones de creación y terminación, que pueden solaparse temporalmente.')
para('Diagnóstico del historial: anotar la causa antes de cambiar la imagen puede propagar esa causa al ReplicaSet vigente y repetir la descripción en ambas revisiones. Se corrigieron las anotaciones y el script ahora anota después de completar la actualización. La evidencia 29 conserva la observación original y 29b muestra las causas corregidas; las imágenes y la distribución de réplicas verifican las versiones efectivas.')
title('6. Evidencia de exposición e interfaz')
para('Grafana se expone mediante Service NodePort 30300 y túnel local en http://localhost:3000. En Windows con Docker, minikube service --url usa un puerto local dinámico; la IP interna del nodo puede no ser accesible directamente. La prueba autenticada de /api/org confirma credenciales funcionales sin imprimir la contraseña.')
for name, caption in [('grafana-01-login.png','Pantalla de acceso de Grafana.'), ('grafana-02-home.png','Inicio tras autenticar al administrador.'), ('grafana-03-datasources.png','Datasource TestData aprovisionado.'), ('grafana-04-dashboard.png','Dashboard con series temporales simuladas.')]: image(name, caption)
title('7. Integración con Argo CD y prueba GitOps')
para('Se instala Argo CD en argocd desde el manifiesto oficial stable, con aplicación server-side para evitar el límite de anotaciones de CRD. La contraseña inicial se decodifica en memoria y se almacena en .env. La Application observa manifests en el repositorio público y habilita prune y selfHeal; el Secret queda fuera de Git y el ReplicaSet independiente se excluye para no mezclar las demostraciones manuales con la reconciliación.')
for stem, explanation in [('40-', 'Instalación de Argo CD'), ('41-', 'Componentes de Argo CD disponibles'), ('42-', 'Application declarativa'), ('43-', 'Estado inicial Synced y Healthy'), ('44-', 'Cambio de réplicas publicado en Git'), ('45-', 'Sincronización automática al commit nuevo'), ('46-', 'Réplicas verificadas después de GitOps'), ('47-', 'Restauración declarativa a tres réplicas'), ('47b-', 'Restauración sincronizada y saludable'), ('48-', 'Estado final de los recursos')]: evidence(stem, explanation)
for name, caption in [('argocd-01-login.png','Login de Argo CD con certificado local.'), ('argocd-02-application.png','Application con sincronización y salud verificadas.')]: image(name, caption)
title('8. Conclusiones y recomendaciones')
if (ROOT / 'evidencias/logs/45-gitops-sync-cuatro.txt').exists() and (ROOT / 'evidencias/logs/47b-gitops-sync-tres.txt').exists():
    para('Resultado GitOps verificado: se publicó el cambio declarativo de tres a cuatro réplicas y Argo CD lo reconcilió automáticamente hasta Synced/Healthy; después se publicó la restauración a tres y se comprobó nuevamente la revisión Git y las réplicas disponibles. No se aplicó manualmente el Deployment durante esta prueba. Las revisiones exactas constan en las evidencias 45 y 47b.')
para('Las evidencias registradas permiten distinguir los niveles de responsabilidad: el ReplicaSet mantiene la cantidad de Pods y el Deployment administra su evolución. El borrado controlado y el cambio de UID permiten comprobar reemplazo, mientras que las revisiones documentan actualización y reversión. Los resultados deben interpretarse junto con cada log y su código de salida.')
para('La exposición mediante Service desacopla el acceso de los nombres efímeros de los Pods. Argo CD enlaza la práctica con GitOps al usar Git como fuente del estado deseado. Para repetir cambios imperativos conviene hacerlo antes de activar selfHeal, que corrige divergencias.')
para('Se recomienda usar versiones mantenidas para producción, HTTPS, controles de acceso, base de datos compartida, copias de seguridad y varios nodos. emptyDir y SQLite por Pod son decisiones didácticas, con pérdida de datos al reemplazar Pods. Los cambios de versión prueban el ciclo de Kubernetes y no una migración de base de datos persistente.')
para('Repositorio del proyecto:'); link(REPO)
title('9. Referencias')
for url in ['https://kubernetes.io/docs/concepts/workloads/controllers/deployment/', 'https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/', 'https://kubernetes.io/docs/concepts/services-networking/service/', 'https://kubernetes.io/docs/concepts/storage/persistent-volumes/', 'https://grafana.com/docs/grafana/latest/setup-grafana/set-up-for-high-availability/', 'https://argo-cd.readthedocs.io/en/stable/getting_started/', 'https://argo-cd.readthedocs.io/en/stable/user-guide/directory/']:
    link(url)
para('Documentación oficial consultada el 14 de noviembre de 2026.')
OUT = ROOT / 'informe'; OUT.mkdir(exist_ok=True)
target = OUT / 'Informe_Deployment_ReplicaSet.docx'
D.save(target)
print(target)
soffice = shutil.which('soffice')
if soffice:
    subprocess.run([soffice, '--headless', '--convert-to', 'pdf', '--outdir', str(OUT), str(target)], check=True)
else:
    print('PDF no generado: LibreOffice no está instalado.')
