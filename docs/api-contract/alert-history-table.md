# 전체 알림 이력 표 — 프론트 전달용

> 작성: 2026-05-21. **backend 코드 변경 없음** — 기존 `/api/events/episodes` 의 응답을 frontend 가 표로 표시.
> 함께 보면 좋음: [recent-alerts-episode-api.md](recent-alerts-episode-api.md), [today-kpi-cards.md](today-kpi-cards.md)

## 1. 화면 목표

```
전체 알림 이력
발생한 알람의 상세 내역입니다

알림 목록 (5건)
─────────────────────────────────────────────────────────────────────────
알림 ID            발생 시간    위험도    위험점수    발생위치       발생원인
─────────────────────────────────────────────────────────────────────────
ACC-2025-0520-001  14:18:32   ⚠ 위험     88점     1F 입구-북측    지게차-보행자 접촉 사고
ACC-2025-0520-002  11:45:17   ⚠ 경고     59점     1F 자재 구역    후진 중 적재물 충돌
ACC-2025-0520-003  10:22:05   ⚠ 위험     92점     2F 포장 구역    지게차 간 경미한 접촉
ACC-2025-0520-004  09:15:48   🚶 주의    20점     2F 출하 구역    적재물 낙하 사고
ACC-2025-0520-005  08:02:21   ⚠ 경고     70점     외부 하역장      팔레트 충돌 사고
```

## 2. 데이터 소스

```
GET /api/events/episodes?limit=100&since_hours=24
```

자세한 응답 구조: [recent-alerts-episode-api.md](recent-alerts-episode-api.md). 한 사건이 1 row.

## 3. 표 컬럼 매핑

| 화면 컬럼 | 데이터 | 변환 |
|---------|------|------|
| **알림 ID** | `episode.episode_id` 또는 *사용자 친화적 라벨* | 아래 §4 참고 |
| **발생 시간** | `episode.started_at` | `new Date(...).toLocaleTimeString("ko-KR", { hour12: false })` → `"14:18:32"` |
| **위험도** | `episode.level` | 배지 + 아이콘 (위험=⚠빨강 / 경고=⚠주황 / 주의=🚶노랑) |
| **위험 점수** | `episode.max_risk` | `Math.round(max_risk * 100) + "점"` → `"88점"` |
| **발생 위치** | `episode.cam_id` | frontend 상수 매핑 `CAM_LABELS[cam_id]` → `"1F 입구-북측"` |
| **발생 원인** | `episode.track_classes` + `episode.reason` | frontend 한국어 매핑 (아래 §5) |

## 4. "알림 ID" 형식 — `ACC-YYYY-MMDD-NNN`

backend 의 `episode_id` 는 UUID (`"abc12345-6789-..."`) — *unique 식별자* 로는 완벽하지만 화면 표시엔 부적합.

화면용 *사용자 친화적 라벨* 은 frontend 측에서 *날짜 + 그날의 N번째 사건* 으로 생성:

```typescript
function formatAlertId(episodes: EpisodeItem[], target: EpisodeItem): string {
  // 같은 날짜의 사건들 시작 시각 오름차순 정렬해서 번호 매김.
  const targetDate = new Date(target.started_at).toISOString().slice(0, 10).replace(/-/g, "")
  // 예: "20260521"

  const sameDay = episodes
    .filter(e => new Date(e.started_at).toISOString().slice(0, 10).replace(/-/g, "") === targetDate)
    .sort((a, b) => new Date(a.started_at).getTime() - new Date(b.started_at).getTime())

  const idx = sameDay.findIndex(e => e.episode_id === target.episode_id) + 1
  // "ACC-2026-0521-001"
  const yyyy = targetDate.slice(0, 4)
  const mmdd = targetDate.slice(4, 8)
  return `ACC-${yyyy}-${mmdd}-${String(idx).padStart(3, "0")}`
}
```

⚠ **주의**: 이 라벨은 *현재 화면에 로드된 episode 목록 기준* — *그날 전체* 가 아닐 수 있음. 정확한 *그날 N번째* 가 필요하면 *backend 측에서 sequence number 부여* 가 정확. 이번 단계엔 화면용 cosmetic 으로 충분.

원본 `episode_id` (UUID) 는 *내부 키* 로 보관 (상세 보기 클릭 → `GET /events?episode_id=...` 후속).

## 5. 발생 원인 한국어 매핑

backend 가 보내는 raw:
- `track_classes`: `["forklift", "person"]`
- `reason`: `"imminent"` / `"approach"` / `"proximity"`

화면 표시:
```typescript
const CLASS_KO: Record<string, string> = {
  forklift: "지게차",
  person: "보행자",
}

const REASON_KO: Record<string, string> = {
  imminent: "접촉 사고",
  approach: "접근 사고",
  proximity: "근접 감지",
}

function describeCause(classes: [string, string] | null, reason: string | null): string {
  if (!classes) return REASON_KO[reason ?? ""] ?? "위험 감지"
  const a = CLASS_KO[classes[0]] ?? classes[0]
  const b = CLASS_KO[classes[1]] ?? classes[1]
  const r = REASON_KO[reason ?? ""] ?? "접촉"
  return `${a}-${b} ${r}`   // → "지게차-보행자 접촉 사고"
}
```

mockup 의 "후진 중 적재물 충돌" / "지게차 간 경미한 접촉" / "적재물 낙하 사고" / "팔레트 충돌 사고" 같은 *더 풍부한 분류* 는 현재 backend 가 못 채움 — `reason` 이 imminent/approach/proximity 3 종 뿐. *후속 PR (PR C, reason 한국어 확장 + 더 세분화)* 예정. 일단 위 단순 매핑으로 충분.

## 6. 페이지네이션 / 필터

응답에 `total / limit / offset` 포함:
```typescript
const { items, total, limit, offset } = await fetch(
  `/api/events/episodes?limit=20&offset=${(page - 1) * 20}`
).then(r => r.json())

const totalPages = Math.ceil(total / limit)
```

쿼리 파라미터 (recent-alerts-episode-api.md §2 와 동일):
- `cam_id=cam-01` — 특정 카메라만
- `level=위험` — 단계 필터
- `since_hours=168` — 일주일 등

## 7. 상세 보기 (행 클릭 시)

```
GET /api/events?episode_id=<UUID>  ← 후속 PR 에서 episode_id 필터 추가 예정
```

응답: 그 사건의 *모든 frame 단위 row* (EventItem[]). `tracks_snapshot` / `ring_buffer` / 시간별 risk 추이 등 풍부한 데이터.

리플레이 / 위험도 그래프 / bbox 시점별 위치 등 표시 가능.

## 8. backend 가 못 채우는 정보 (현재)

| 정보 | 현재 frontend 처리 | 후속 |
|------|----------------|------|
| 카메라 위치 라벨 ("1F 입구-북측") | 상수 매핑 (CAM_LABELS) | PR B — `/api/cameras` 메타 API |
| 발생 원인 세분화 ("후진 중 적재물 충돌") | reason 영문 → 단순 매핑 | PR C — reason 한국어/세분화 확장 |
| asset_id 영구번호 (`FK-007`) | 미표시 또는 더미 | 자산관리 시스템 도입 후 (장기) |
| ACC-YYYY-MMDD-NNN 정확한 sequence | frontend 측 화면 단위 계산 | backend sequence 컬럼 추가 시 정확화 |

## 9. 변경/추가 요청

이 spec 의 컬럼 추가/제거, ID 형식 변경, 한국어 매핑 표 등 frontend 측 요구 우선. PR 댓글로.
