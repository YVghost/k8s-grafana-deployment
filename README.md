# Grafana en Kubernetes: Deployment y ReplicaSet

Repositorio público del laboratorio: https://github.com/YVghost/k8s-grafana-deployment

Laboratorio de Mateo Nicolás Herrera Morales — Universidad de las Américas (UDLA).
Se despliega Grafana, se comprueban autorreparación, escalado, actualización progresiva,
rollback y reconciliación GitOps. Las evidencias corresponden a ejecuciones reales;
los PNG con prefijo `terminal-` son renderizados de los logs, identificados como tales.
El informe y las evidencias se conservan únicamente en el equipo local: `informe/` y
`evidencias/` están excluidos de Git y no se publican en este repositorio.

## Arquitectura

```mermaid
flowchart LR
  D[Deployment grafana] --> R[ReplicaSet administrado]
  R --> P[Pods Grafana x3]
  U[Usuario] --> S[Service NodePort 30300]
  S --> P
  G[Git público] --> A[Argo CD]
  A --> D
  C[ConfigMap] --> P
  X[Secret creado desde .env] --> P
  RI[ReplicaSet independiente] --> PI[Pods demo x2]
```

## Requisitos y preparación (Windows / PowerShell)

Docker Desktop con contenedores Linux, Minikube, kubectl, Helm, Git, GitHub CLI y Python 3.11+.
Helm se verifica como herramienta de clase; la instalación se realiza con manifiestos.

```powershell
winget install --id Kubernetes.minikube --exact
winget install --id Helm.Helm --exact
winget install --id GitHub.cli --exact
minikube start --driver=docker --cpus=4 --memory=6144
minikube status
kubectl config use-context minikube
kubectl get nodes
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r scripts/requirements.txt
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD/.browsers"
.venv/Scripts/python.exe -m playwright install chromium
```

Copiar `.env.example` a `.env` y configurar una contraseña aleatoria propia.
Si `.env` no existe, `lab.py` lo genera con `secrets.token_urlsafe(30)`.
El namespace, imagen inicial, réplicas y NodePort de los YAML son declarativos:
si se cambian estos valores en `.env`, deben actualizarse también los manifiestos.
Las versiones 10.4.2 y 11.1.0 se conservan para reproducir el ejercicio;
para producción se debe elegir una versión mantenida y revisar sus avisos de seguridad.

## Despliegue y acceso

```powershell
./scripts/deploy.ps1
minikube service grafana -n grafana-lab --url
# Otra terminal; mantener abierta:
kubectl --context=minikube port-forward svc/grafana -n grafana-lab 3000:3000
curl.exe http://localhost:3000/api/health
```

Grafana: http://localhost:3000 — usuario y contraseña en `.env`.
En Windows con driver Docker la IP del nodo no suele ser accesible directamente;
`minikube service --url` crea un túnel con puerto local dinámico y debe mantenerse ejecutándose.
El Service conserva NodePort 30300. `port-forward` es una alternativa estable local y
se conecta a un Pod seleccionado; reiniciarlo si ese Pod se elimina durante las demostraciones.

El Secret se construye en memoria desde `.env` y se envía a kubectl por stdin.
Es equivalente a `kubectl create secret generic ... --dry-run=client -o yaml | kubectl apply -f -`,
evitando poner contraseñas en los argumentos del proceso. Base64 no es cifrado.
No publicar `.env`, el YAML real del Secret ni la anotación last-applied que lo contiene.

## Almacenamiento y alcance

Cada Pod usa `emptyDir` y su propia SQLite: el estado local se pierde al recrear el Pod.
Los datasources y el dashboard TestData se aprovisionan desde ConfigMap para ser iguales
en todas las réplicas. Los datos del dashboard son simulados, no métricas del clúster.
El PVC de 1 Gi se crea solamente como ejemplo y no se monta.
ReadWriteOnce permite montaje de lectura/escritura en un nodo, no significa un único Pod;
compartir el archivo SQLite entre varias instancias tampoco constituye una solución de HA.
Tres Pods en un nodo demuestran disponibilidad de procesos, no tolerancia al fallo del nodo.
En producción se requiere PostgreSQL/MySQL compartido y almacenamiento/alertas diseñados para HA.

## Demostraciones

Ejecutar ANTES de activar Argo CD, porque `selfHeal` revertiría cambios manuales:

```powershell
./scripts/demo.ps1
```

El script registra comandos, fecha, salida y código de retorno en `evidencias/logs/`:

1. `kubectl get all -n grafana-lab -o wide` y `get deploy,rs,pods --show-labels`.
2. `ownerReferences`: Pod → ReplicaSet → Deployment y `describe` de controladores.
3. Borrado de Pod y observación `get pods -w` durante 25 segundos; valida cambio de UID.
4. `scale deployment grafana --replicas=5`, espera rollout; vuelve a 2 y muestra Pods.
5. `set image deployment/grafana grafana=grafana/grafana:11.1.0`, espera rollout; muestra dos RS.
6. `rollout history` y `rollout undo`; comprueba el RS anterior activo.
7. Aplica ReplicaSet independiente, borra un Pod y valida reemplazo con UID diferente.
8. Consulta Secret y lo enmascara antes de persistir; obtiene logs de Grafana.
9. Restaura tres réplicas para iniciar GitOps.

Un ReplicaSet mantiene el número de Pods. El Deployment administra revisiones de ReplicaSets,
rolling updates y rollback; por ello se prefiere para aplicaciones habituales.

## Argo CD / GitOps

```powershell
.venv/Scripts/python.exe scripts/lab.py argocd
gh auth login
git init -b main
git add .
git status
git ls-files
# Confirmar que .env NO está en archivos rastreados.
git commit -m "Laboratorio Grafana Deployment y ReplicaSet"
gh repo create k8s-grafana-deployment --public --source=. --push
# Poner la URL real en argocd/application.yaml y .env (GITHUB_REPO_URL).
kubectl apply -f argocd/application.yaml
kubectl get applications -n argocd
kubectl port-forward svc/argocd-server -n argocd 8089:443
```

Argo CD: https://localhost:8089 — `admin`, contraseña privada en `.env`.
Certificado autofirmado esperado en el laboratorio.
Se usa la instalación oficial de clase con `--server-side` para evitar el límite de tamaño
de anotaciones en CRD. La Application observa `manifests`, excluye la demo de RS
independiente y omite naturalmente `*.yaml.example`. El Secret se crea fuera de Git.
`prune` borra recursos rastreados retirados de Git y `selfHeal` corrige divergencias.

Para probar GitOps, cambiar `spec.replicas` en `manifests/04-deployment.yaml`, hacer commit
y push, y observar la sincronización sin aplicar el Deployment manualmente.
Esperar `Synced`, `Healthy` y la revisión Git del commit; verificar réplicas con kubectl.

Prueba ejecutada el 14 de noviembre de 2026: el commit `4080acc` declaró cuatro réplicas
y Argo CD alcanzó `Synced/Healthy` con `4/4` disponibles. El commit `a4475e9` restauró tres
réplicas y alcanzó de nuevo `Synced/Healthy` con `3/3`. Se esperó el sondeo automático,
sin ejecutar `sync` ni aplicar manualmente el Deployment. Véanse los logs 44–48.

## Argo Rollouts: despliegue progresivo Canary y Blue-Green

Segunda práctica sobre el mismo clúster: Grafana se despliega con un recurso **Rollout**
(no Deployment) y se libera una versión nueva de forma progresiva.

| Versión | Imagen | Uso |
|---|---|---|
| v1 | `grafana/grafana:10.4.2` | versión estable inicial |
| v2 | `grafana/grafana:11.1.0` | versión nueva |
| v3 | `grafana/grafana:11.1.0` + BD inexistente | fallo simulado para el rollback |

```mermaid
flowchart LR
  G[Git: rollouts/manifests] --> A[Argo CD: rollouts-lab]
  A --> RC[Rollout grafana-canary x5]
  A --> RB[Rollout grafana-bluegreen x2]
  RC --> S1[RS estable] & S2[RS canary]
  SC[Service grafana-canary :30310] --> S1 & S2
  RB --> B[RS blue] & GR[RS green]
  SA[Service active :30320] --> B
  SP[Service preview :30321] --> GR
  T[tester curl] --> SC & SA & SP
```

Archivos:

- `rollouts/manifests/02-canary-rollout.yaml`: 5 réplicas; pasos `setWeight` 20/40/60/80;
  `pause: {}` (manual) en 20 % y 80 %; `pause: {duration: 3m}` (validación temporizada) en 40 % y 60 %.
  Sin malla de servicio, cada Pod equivale al 20 % del tráfico del Service.
- `rollouts/manifests/04-bluegreen-rollout.yaml`: Services `active`/`preview`,
  `autoPromotionEnabled: false` y `scaleDownDelaySeconds: 60`.
- `rollouts/manifests/05-tester.yaml`: Pod con curl para medir el reparto real del tráfico (`/api/health` devuelve la versión).
- `argocd/application-rollouts.yaml`: Application que sincroniza `rollouts/manifests` (prune + selfHeal).
- `scripts/rollouts.py`: ejecuta y registra todo el laboratorio; `scripts/rollouts_report.py` genera el informe.

### Instalación

```powershell
kubectl create namespace argo-rollouts
# --server-side: el CRD de Rollout supera el límite de 256 KiB de la anotación last-applied
kubectl apply --server-side -n argo-rollouts -f https://github.com/argoproj/argo-rollouts/releases/latest/download/install.yaml
kubectl apply -f argocd/application-rollouts.yaml
```

### Operación manual

Los cambios de versión se publican en Git (Argo CD los sincroniza). Promoción y abort modifican
el `status` del Rollout, que Argo CD no reconcilia. Con el plugin oficial `kubectl-argo-rollouts`:

```powershell
kubectl argo rollouts get rollout grafana-canary -n rollouts-lab --watch
kubectl argo rollouts promote grafana-canary -n rollouts-lab     # avanzar una pausa manual
kubectl argo rollouts abort grafana-canary -n rollouts-lab       # todo el tráfico a la versión estable
kubectl argo rollouts promote grafana-bluegreen -n rollouts-lab  # preview -> active
```

Sin el plugin, los mismos cambios con kubectl:

```powershell
kubectl patch rollout grafana-canary -n rollouts-lab --subresource=status --type=merge -p '{"status":{"pauseConditions":null}}'  # promote
kubectl patch rollout grafana-canary -n rollouts-lab --subresource=status --type=merge -p '{"status":{"abort":true}}'           # abort
```

**Rollback**: con Argo CD y `selfHeal`, el rollback se declara en Git (`git revert <commit>` + push).
Si la plantilla vuelve a coincidir con el ReplicaSet estable, Argo Rollouts la restaura sin repetir los pasos.
Sin GitOps, el equivalente es `kubectl argo rollouts undo grafana-canary -n rollouts-lab`.

### Ejecución reproducible

```powershell
.venv/Scripts/python.exe scripts/rollouts.py           # install app canary rollback bluegreen final
.venv/Scripts/python.exe scripts/rollouts_report.py    # informe/Informe_Argo_Rollouts.docx
```

El script crea commits y hace `git push` a `main` para cada cambio de versión (v2, v3 defectuosa,
revert y v2 blue-green), por lo que el historial de Git documenta el despliegue. Ejecutado el
4 de diciembre de 2026; logs en `evidencias/rollouts/logs/` (locales, no publicados).

## Capturas e informe

```powershell
.venv/Scripts/python.exe scripts/screenshots.py
.venv/Scripts/python.exe scripts/report.py
```

El navegador captura login, Home, datasource y dashboard de Grafana; login y Application
de Argo CD. Los logs se renderizan con Pillow sin pretender que sean pantallazos de terminal.
Conviene añadir manualmente una captura de VS Code con el usuario visible y otra del
comando `kubectl get deploy,rs,pods -n grafana-lab` para los criterios del profesor.
El informe se genera localmente en `informe/Informe_Deployment_ReplicaSet.docx`;
PDF solamente si hay LibreOffice. El informe, los logs y las capturas no se suben a GitHub.

## Limpieza

Con Argo CD activo, retirar primero la Application sin cascada para evitar recreación:

```powershell
kubectl delete application grafana-lab -n argocd
kubectl delete ns grafana-lab
minikube stop
```

Cerrar port-forwards y túneles asociados. El borrado del namespace elimina sus datos.

## Problemas frecuentes

- Docker inaccesible: iniciar Docker Desktop, usar Linux containers y comprobar `docker info`.
- `Pending`: revisar `kubectl describe pod` y recursos disponibles en Docker/Minikube.
- `ImagePullBackOff`: revisar conexión y `kubectl describe pod`; no inventar estado Ready.
- Puerto ocupado: cerrar el port-forward anterior o elegir otro puerto local.
- Cambios manuales revertidos: Argo CD está reconciliando; editar Git o pausar sync para repetir demos.
- Login o dashboard desaparece: con SQLite/emptyDir cada Pod es independiente; usar el port-forward
  y el dashboard aprovisionado, o una base compartida para una instalación permanente.

## Referencias

- [Kubernetes: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [Kubernetes: ReplicaSet](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/)
- [Kubernetes: volúmenes persistentes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Grafana: alta disponibilidad](https://grafana.com/docs/grafana/latest/setup-grafana/set-up-for-high-availability/)
- [Argo CD: inicio](https://argo-cd.readthedocs.io/en/stable/getting_started/)
- [Argo CD: directorios y exclusiones](https://argo-cd.readthedocs.io/en/stable/user-guide/directory/)
