# TypeScript 입문 — Python 개발자를 위한 가이드

> 우리 프론트엔드 (React) 가 TypeScript. Python / Java 배경에서 처음 보면 헷갈리는
> 문법들 정리. 특히 옵셔널 (`?:`), null vs undefined, `===` vs `==` 위주.

## 1. 한 줄 요약

TypeScript = **JavaScript + 타입 시스템**. JS 가 동적 타입이라 발생하는 휴먼 에러를 컴파일 시점에 잡아주는 도구. 빌드 후엔 일반 JS 로 변환됨.

## 2. 왜 쓰는가 (Python 비교)

| | JavaScript | TypeScript | Python |
|---|---|---|---|
| 타입 검사 시점 | 런타임 (실행 중) | 컴파일 시점 (저장 시) | 런타임 (mypy 옵션) |
| 변수 타입 | 동적 | 정적 (선언) | 동적 (힌트는 문서화 정도) |
| IDE 자동완성 | 약함 | 강함 | 약함→타입힌트로 강해짐 |
| 빌드 | 없음 | `tsc` 또는 Vite | 없음 |

→ Pydantic 이 Python 에 타입 안전성을 주듯, TypeScript 가 JS 에 줌.

## 3. 기본 타입

```typescript
let id: number = 5
let name: string = "tom"
let active: boolean = true
let tags: string[] = ["a", "b"]
let nothing: null = null
let unknown: undefined = undefined
```

## 4. interface vs type alias

둘 다 객체 타입 정의. 거의 비슷한데:

```typescript
// interface — 객체 타입 위주, 확장 (extends) 가능
interface Track {
  track_id: number
  class_name: string
}

// type alias — 더 유연 (union, primitive 등)
type Status = "queued" | "processing" | "done"   // union — interface 로 못 함
type ID = number                                  // 단순 별명
```

**우리 프로젝트 규칙**: 객체는 `interface`, union 은 `type`.

## 5. `?:` 옵셔널 — 가장 헷갈리는 부분

```typescript
interface Track {
  track_id: number          // 필수
  risk?: number             // 옵셔널
}

// risk?: number 는 사실상 risk: number | undefined 와 동일.
// → 객체에 키가 없거나, undefined 일 수 있음

const a: Track = { track_id: 5 }                    // OK
const b: Track = { track_id: 5, risk: 0.7 }         // OK
const c: Track = { track_id: 5, risk: undefined }   // OK (옵셔널 = undefined 허용)
const d: Track = { track_id: 5, risk: null }        // ❌ null 은 undefined 가 아님!
```

### 5.1. `?:` vs `| null` vs `| undefined`

```typescript
interface Track {
  a?: number              // a: number | undefined  (키 없거나 undefined)
  b: number | null        // 키는 항상 있고, 값이 null 일 수 있음
  c: number | undefined   // 키는 항상 있고, 값이 undefined 일 수 있음 — ?: 와 미세 차이
  d?: number | null       // 셋 다 가능 (가장 방어적)
}
```

### 5.2. JSON 과의 매핑 — 백엔드와의 약속

```python
# Python (Pydantic) 기본 동작
class M(BaseModel):
    a: int | None = None
M(a=None).model_dump_json()  # → '{"a": null}'   ← null 이 JSON 에 들어감
```

```typescript
// 그러면 frontend 는 어떻게?
interface M {
  a: number | null   // ← JSON 에 null 이 오므로 이 형태 매칭
  // a?: number       // ← X. JSON null 받으면 a 가 undefined 가 아닌 null 이 됨
}
```

→ **백엔드와 frontend 는 직렬화 약속이 정확히 맞아야 함**. Pydantic 의 `model_dump_json(exclude_none=True)` 를 켜면 None 필드는 JSON 에서 빠짐 → frontend 는 `?:` 사용 가능.

우리 프로젝트는 `exclude_none=True` 채택 → frontend 는 `?:` 스타일 일관 사용.

## 6. `===` / `!==` vs `==` / `!=` — 비교 연산자

JS 에 비교 연산자가 두 종류 있다:

| 기호 | 이름 | 동작 |
|---|---|---|
| `==`  | 느슨한 같다     | 값만 비교, 타입 다르면 자동 변환 후 비교 |
| `===` | **엄격한 같다**  | 값 + 타입 둘 다 같아야 true |
| `!=`  | 느슨한 같지 않다 | `==` 의 반대 |
| `!==` | **엄격한 같지 않다** | `===` 의 반대 |

```javascript
0 == "0"      // true   ← "0" → 숫자 0 으로 자동 변환
0 === "0"     // false  ← 타입 다르니 바로 false
0 != "0"      // false
0 !== "0"     // true   ← 타입까지 따져서 진짜 "다르다"

null == undefined    // true   ← 둘이 같다고 봄 (느슨하니까)
null === undefined   // false  ← 명확히 다른 타입
null !== undefined   // true   ← "이 둘은 다르다"
```

**규칙**: TS/JS 에선 거의 항상 `===` / `!==` 사용. `==` / `!=` 는 자동 변환 때문에 예측 어려움.

```typescript
// 안전한 옵셔널 체크
if (track.risk !== undefined) {
  // risk 가 명시적으로 들어와있을 때만
}

// null + undefined 둘 다 한 번에 (느슨한 비교)
if (track.risk != null) {
  // null 도 undefined 도 아닐 때 — 이 패턴은 예외적으로 OK
  // == null 은 null + undefined 둘 다 매칭하는 관용구
}
```

## 7. 자주 쓰는 다른 문법

### 7.1. 선택적 체이닝 (Optional chaining)

```typescript
const name = user?.profile?.name   // user 가 null/undefined 면 undefined, 아니면 .profile.name
// 자바스크립트 기본 문법 (TS 도 지원)
```

### 7.2. Nullish coalescing

```typescript
const display = name ?? "익명"
// name 이 null/undefined 면 "익명", 아니면 name
// (||  과 다름: || 는 빈 문자열도 "없음" 으로 봄. ?? 는 정확히 null/undefined 만)
```

### 7.3. Spread / Rest

```typescript
const a = [1, 2, 3]
const b = [...a, 4]                    // [1, 2, 3, 4]

const o1 = { x: 1 }
const o2 = { ...o1, y: 2 }             // { x: 1, y: 2 }

function fn(first: number, ...rest: number[]) {  // rest 는 [number]
  // ...
}
```

### 7.4. 화살표 함수

```typescript
const add = (a: number, b: number) => a + b
const log = (x: number) => { console.log(x) }
// Python lambda 와 비슷, 더 강력
```

## 8. React + TypeScript

### 8.1. 컴포넌트 props 타입

```typescript
interface VideoViewProps {
  src: string
  videoWidth: number
  tracks: Track[]
}

export function VideoView({ src, videoWidth, tracks }: VideoViewProps) {
  return <video src={src} width={videoWidth} />
}
```

### 8.2. useState 의 타입

```typescript
const [count, setCount] = useState(0)               // 타입 자동 추론 — number
const [user, setUser] = useState<User | null>(null) // 명시적 — null 도 허용
```

### 8.3. useEffect 의 cleanup

```typescript
useEffect(() => {
  const timer = setInterval(() => { /* ... */ }, 1000)
  return () => clearInterval(timer)   // unmount 시 정리
}, [])
```

## 9. Python 개발자가 헷갈리는 함정

| Python | TypeScript | 함정 |
|---|---|---|
| `None` | `null` 또는 `undefined` (둘이 다름!) | 백엔드와 직렬화 약속 맞춰야 |
| `str` | `string` (소문자, 비명시) | `String` (대문자) 은 wrapper, 거의 안 씀 |
| `int / float` | `number` (구분 없음) | JS 는 모든 숫자가 `number` |
| `dict` | `Record<string, T>` 또는 interface | 모양 정해진 게 더 일반적 |
| `is None` | `=== null` 또는 `=== undefined` | `==` 쓰면 자동 변환으로 양쪽 매칭 |
| `if x:` | `if (x)` | falsy 값들이 다름 (0, "", null, undefined, NaN) |
| `__init__.py` | `index.ts` (관용) | 폴더 진입점 |

## 10. 우리 프로젝트의 사용

`services/frontend/src/types/detection.ts` — 백엔드 schemas.py 와 1:1 매핑. interface 위주.

```typescript
export interface Track {
  track_id: number
  bbox: BBox
  direction?: Direction          // 옵셔널 (백엔드에서 None 일 때)
  risk?: number
  predicted_path: PredictedPoint[]
}
```

`services/frontend/src/components/DetectionOverlay.tsx` — 위 타입을 받아서 SVG 렌더.

## 11. 학습 자료

- 공식 핸드북 (한국어): https://typescript-kr.github.io/
- 공식 (영어): https://www.typescriptlang.org/docs/handbook/intro.html
- React + TS: https://react-typescript-cheatsheet.netlify.app/

## 관련 파일

- [`services/frontend/src/types/detection.ts`](../../services/frontend/src/types/detection.ts) — 우리 핵심 타입 정의
- [`services/frontend/tsconfig.json`](../../services/frontend/tsconfig.json) — TS 컴파일러 설정
- [15-pydantic-primer.md](15-pydantic-primer.md) — 백엔드 쪽 데이터 모델 (TS 와 매칭)
