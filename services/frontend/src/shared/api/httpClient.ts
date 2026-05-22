// fetch로 REST API를 호출합니다.
// query parameter를 붙입니다.
// HTTP 404, 500 같은 실패 응답을 에러로 바꿉니다.
// JSON 응답을 TypeScript 타입으로 반환합니다.

// REST API 요청과 JSON 응답 처리를 공통으로 담당하는 클라이언트

export type QueryValue = string | number | boolean | null | undefined;

export type QueryParams = Record<string, QueryValue>;

export interface HttpRequestOptions extends RequestInit {
  // GET 요청에 붙일 query string 값 관리
  query?: QueryParams;
}

export class HttpError extends Error {
  status: number;
  statusText: string;

  constructor(response: Response) {
    // fetch 자체는 404, 500이어도 reject하지 않으므로 직접 에러 객체 생성
    super(`HTTP ${response.status} ${response.statusText}`);
    this.name = 'HttpError';
    this.status = response.status;
    this.statusText = response.statusText;
  }
}

function buildUrl(path: string, query?: QueryParams) {
  // query가 없으면 원본 API 경로 그대로 사용
  if (!query) {
    return path;
  }

  const searchParams = new URLSearchParams();

  Object.entries(query).forEach(([key, value]) => {
    // null/undefined 값은 요청 쿼리에서 제외
    if (value === null || value === undefined) {
      return;
    }

    // number, boolean도 URL query에서는 문자열로 전송
    searchParams.set(key, String(value));
  });

  const queryString = searchParams.toString();

  // query 값이 모두 비어 있으면 ? 없이 원본 경로 사용
  return queryString ? `${path}?${queryString}` : path;
}

export async function getJson<T>(path: string, options: HttpRequestOptions = {}): Promise<T> {
  // query는 URL 생성에 쓰고, 나머지 옵션은 fetch에 전달
  const { query, headers, ...requestOptions } = options;
  const url = buildUrl(path, query);

  const response = await fetch(url, {
    ...requestOptions,
    // 현재 데이터 조회 계층은 GET 중심이므로 기본 method는 GET으로 고정
    method: requestOptions.method ?? 'GET',
    headers: {
      // backend에서 JSON 응답을 받는다는 의도 명시
      Accept: 'application/json',
      ...headers,
    },
  });

  // HTTP 에러 상태를 React hook에서 잡을 수 있도록 예외로 변환
  if (!response.ok) {
    throw new HttpError(response);
  }

  // 호출하는 쪽에서 응답 타입을 지정해서 사용할 수 있게 generic으로 반환
  return response.json() as Promise<T>;
}
