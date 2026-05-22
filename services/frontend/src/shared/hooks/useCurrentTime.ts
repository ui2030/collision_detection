// 현재 시각을 1초마다 갱신해서 대시보드 헤더에 제공하는 hook
import { useEffect, useState } from 'react';

function formatCurrentTime(date: Date) {
  // 한국어 날짜 포맷 유지.
  const dateText = date.toLocaleDateString('ko-KR', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    weekday: 'short',
  });

  // 24시간제 시간 표시.
  const timeText = date.toLocaleTimeString('ko-KR', {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });

  return `${dateText} ${timeText}`;
}

export function useCurrentTime() {
  const [currentTime, setCurrentTime] = useState(() => formatCurrentTime(new Date()));

  useEffect(() => {
    // 헤더 시계 1초 단위 갱신.
    const timerId = window.setInterval(() => {
      setCurrentTime(formatCurrentTime(new Date()));
    }, 1000);

    // 페이지 이탈 시 interval 정리.
    return () => {
      window.clearInterval(timerId);
    };
  }, []);

  return currentTime;
}