// 대시보드 날짜와 시간 표시를 담당하는 유틸리티

export function formatDateTime(value: string | number | Date) {
  // 문자열, timestamp, Date 객체를 모두 같은 방식으로 변환
  const date = new Date(value);

  return new Intl.DateTimeFormat('ko-KR', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date);
}

export function formatTime(value: string | number | Date) {
  // 최근 알림처럼 날짜보다 시각만 필요한 곳에서 사용
  const date = new Date(value);

  return new Intl.DateTimeFormat('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date);
}
