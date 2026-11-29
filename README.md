# 클라우드 네이티브 게시판

React + Nginx / FastAPI / PostgreSQL 게시판을 VirtualBox VM(`myserver01`)의 k3s에 배포합니다.
GitHub Actions가 이미지를 만들고 Argo CD가 배포하며, Prometheus/Grafana로 모니터링합니다.

## 구조

```
[git push main] → GitHub Actions ─ 이미지 build/push → GHCR
                        └─ k8s/kustomization.yaml 태그 커밋 → Argo CD가 감지 → k3s 배포

[브라우저] → NodePort 30080 → frontend(nginx ×2) ─ /api → backend(FastAPI ×2) → postgres(StatefulSet + PVC)
                                                           ↑ /metrics
                              Prometheus → Grafana(NodePort 30030)
```

| 폴더 | 내용 |
|---|---|
| `frontend/` `backend/` | 소스와 Dockerfile |
| `k8s/` | Argo CD가 배포하는 매니페스트 |
| `argocd/` | Argo CD Application |
| `monitoring/` | Helm 설정, ServiceMonitor, 대시보드 (직접 apply) |
| `.github/workflows/ci.yml` | CI 워크플로 |

## 0. 준비 (myserver01)

```bash
free -h                      # 메모리 4GB 이상 권장 (부족하면 VM 종료 후 설정에서 늘리기)
df -h /                      # 디스크 여유 10GB 이상 권장
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl get nodes            # Ready
kubectl get pods -n myargocd # Argo CD 전부 Running
helm version
```

(선택) Docker가 있으면 `docker compose up --build` 후 `curl localhost:8080/api/posts`로 먼저 확인할 수 있습니다.

## 1. GitHub에 올리기

1. GitHub에서 **Public** 저장소 `cloudnative-board`를 만듭니다. README 등은 추가하지 않습니다.
2. **토큰 권한 확인:** `.github/workflows/` 파일을 push하려면 토큰(classic)에 `repo`와 **`workflow`** 권한이 모두 필요합니다.
   예전에 `repo`만 체크해 저장했다면 push가 거절되므로, 토큰 설정에서 `workflow`를 추가하세요.
3. 압축을 푼 폴더에서:

```bash
git init -b main
git add .
git commit -m "init: board service"
git remote add origin https://github.com/zacsd123/cloudnative-board.git
git push -u origin main
```

저장소 이름을 바꾸면 `argocd/application.yaml`의 `repoURL`도 바꿔야 합니다.

## 2. CI 확인과 이미지 공개

1. 저장소 **Actions** 탭에서 `build-and-deploy`가 성공하는지 확인합니다. 실행이 없으면 **Run workflow**를 누릅니다.
   - 권한 오류(403)가 나면 Settings → Actions → General → Workflow permissions → *Read and write*.
2. 성공하면 `deploy: xxxxxxx` 커밋이 자동으로 생깁니다.
3. 프로필 → **Packages** → `board-backend`, `board-frontend` 각각 → Package settings → **Change visibility → Public**.
   (처음 올라간 패키지는 비공개라, 안 바꾸면 `ImagePullBackOff`가 납니다.)

> 자동 커밋 때문에 내 PC는 항상 한 커밋 뒤처집니다. 다음 수정 전에 `git pull --rebase`를 하세요.

## 3. DB 계정과 Argo CD 연결 (myserver01)

```bash
git clone https://github.com/zacsd123/cloudnative-board.git
cd cloudnative-board

kubectl create namespace board
kubectl -n board create secret generic db-secret \
  --from-literal=POSTGRES_USER=board \
  --from-literal=POSTGRES_PASSWORD='여기에_비밀번호' \
  --from-literal=POSTGRES_DB=board

kubectl apply -f argocd/application.yaml
kubectl -n board get pods -w      # 전부 Running/Ready 가 될 때까지
curl http://localhost:30080/api/info
```

## 4. Windows에서 접속

VirtualBox 포트 포워딩에 아래를 추가합니다.
(NAT 네트워크: 파일 → 도구 → 네트워크 관리자 → NAT 네트워크 → 포트 포워딩, 게스트 IP는 `hostname -I`의 VM 주소.
일반 NAT 어댑터: VM 설정 → 네트워크 → 고급 → 포트 포워딩.)

| 용도 | 호스트 포트 | 게스트 포트 |
|---|---|---|
| 게시판 | 8888 | 30080 |
| Grafana | 3000 | 30030 |

→ http://localhost:8888 , http://localhost:3000

Argo CD는 기존처럼 `port-forward`를 켜고 접속합니다.

```bash
kubectl port-forward svc/argo-cd-1794458967-argocd-server -n myargocd 8080:443 --address 0.0.0.0
```

## 5. 모니터링 설치 (myserver01, 저장소 폴더에서)

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f monitoring/values.yaml
kubectl -n monitoring get pods -w

kubectl apply -f monitoring/servicemonitor.yaml -f monitoring/dashboard.yaml

# Grafana admin 비밀번호
kubectl -n monitoring get secret monitoring-grafana -o jsonpath="{.data.admin-password}" | base64 -d; echo
```

Grafana → Dashboards → **게시판 서비스**. 그래프가 비어 있으면 `bash scripts/load.sh`로 요청을 만들고 1~2분 기다립니다.

수집 대상 확인:
```bash
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-prometheus 9090 --address 0.0.0.0
# Status → Targets 에서 board-backend 가 UP (Windows에서 보려면 9090 포트 포워딩 추가)
```

## 6. 5분 시연 순서

**시작 전:** 탭 4개(게시판, GitHub, Argo CD, Grafana) 로그인해 두기, Argo CD port-forward 켜기,
터미널 하나에서 `bash scripts/load.sh http://localhost:30080 600` 실행.

| 시간 | 할 일 |
|---|---|
| 0:00 | **먼저 코드 수정 push:** GitHub 웹에서 `frontend/src/App.jsx`의 `<h1>` 제목을 바꿔 main에 커밋 (빌드가 도는 동안 아래 진행) |
| 0:20 | 구조 설명 |
| 1:00 | CRUD: 작성 → 목록 → 수정 → 삭제 (하단의 응답 pod 이름이 바뀌는 것도 새로고침으로 확인) |
| 2:00 | k8s/DB 상태 (아래 명령) |
| 3:00 | Actions 성공 → 자동 커밋 → Argo CD **Refresh** → 롤링 업데이트 → 게시판 새로고침(제목·버전 변경) |
| 4:00 | Grafana: 요청 수, p95, pod CPU/메모리 |

```bash
kubectl -n board get deploy,sts,pods,svc,pvc
kubectl -n board exec -it postgres-0 -- psql -U board -d board -c 'SELECT id, title, author FROM posts;'

# 여유가 있으면: DB pod를 지워도 데이터가 남는 것 보여주기
kubectl -n board delete pod postgres-0
kubectl -n board get pods -w
```

Argo CD는 몇 분 간격으로 Git을 확인하므로 시연 때는 **Refresh**를 누르세요.
3:00에 빌드가 안 끝났으면 이전 성공 기록을 먼저 보여주고, Grafana 설명 뒤에 다시 확인하세요.
발표 전에 처음부터 끝까지 한 번 시간을 재며 연습하세요.

## 7. 문제가 생기면

| 증상 | 확인 |
|---|---|
| `ImagePullBackOff` | 패키지를 Public으로 바꿨는지, CI가 성공해 태그가 `init`이 아닌지 |
| `CreateContainerConfigError` | `db-secret`이 `board` 네임스페이스에 있는지 |
| backend가 Ready가 안 됨 | `kubectl -n board logs deploy/backend`, `kubectl -n board get pod postgres-0` |
| secret 비밀번호를 바꾼 뒤 DB 접속 실패 | DB 볼륨에는 처음 비밀번호가 남음. **데이터가 지워져도 될 때만** `kubectl -n board delete sts postgres && kubectl -n board delete pvc data-postgres-0` |
| `Pending`, pod가 자꾸 재시작 | `kubectl -n board describe pod <이름>`, `free -h` (메모리 부족) |
| `git push` 거절 (workflow scope) | 토큰에 `workflow` 권한 추가 |
| `git push` 거절 (fetch first) | `git pull --rebase` 후 다시 push |
| NodePort 접속 안 됨 | NodePort는 `ss -tlnp`에 안 나오는 것이 정상이므로 `curl localhost:30080`으로 확인. VM 안에서 되면 VirtualBox 포워딩 문제. 급하면 `kubectl -n board port-forward svc/frontend 8081:80 --address 0.0.0.0` |

## 8. 제한사항 (보고서용)

- 로그인/권한이 없어 누구나 글을 수정·삭제할 수 있음
- 단일 노드 k3s: 노드 장애 시 전체 중단. DB는 1개이며 백업 없음, local-path 볼륨은 노드에 종속
- HTTP만 사용, Ingress/LoadBalancer 대신 NodePort로 노출
- DB Secret과 모니터링 리소스는 Git 자동 배포 대상이 아니라 수동 적용
- CI에 자동 테스트와 이미지 취약점 검사 없음
- 요청마다 DB 연결을 새로 생성(커넥션 풀 없음), 게시글 목록 페이지네이션 없음
- 애플리케이션 카운터는 pod가 재시작되면 0부터 다시 집계, 알림(Alertmanager) 미사용

## 9. 발표 예상 질문

- **프론트가 백엔드를 어떻게 찾나?** nginx가 `/api`를 Service 이름 `backend:8000`으로 프록시. 클러스터 DNS가 해석.
- **readiness와 liveness를 왜 나눴나?** DB가 죽었을 때 backend를 재시작하지 않고 트래픽에서만 빼기 위해.
- **새 이미지가 어떻게 배포되나?** CI가 Git의 이미지 태그를 바꾸고, Argo CD가 Git과 클러스터 차이를 동기화.
- **DB에 StatefulSet을 쓴 이유?** 고정된 pod 이름과 전용 PVC가 유지되기 때문.
- **`selfHeal`은?** `kubectl scale`처럼 직접 바꿔도 Git에 적힌 상태로 되돌림.
- **서버리스는?** 구현하지 않음 (선택 항목 중 CI/CD와 모니터링을 선택).
