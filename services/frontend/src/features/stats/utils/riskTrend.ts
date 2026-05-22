// episode를 30분 단위 위험/경고/주의 카운트 그래프 데이터로 변환하는 유틸리티
import type { EpisodeItem } from '../../alerts/types/event';
import type { RiskTrendPoint } from '../types/stats';

interface LevelCountBucket {
  cautionCount: number;
  warningCount: number;
  dangerCount: number;
}

function floorToInterval(date: Date, intervalMinutes: number) {
  // Date를 30분 같은 bucket 시작 시각으로 내림 처리
  const intervalMs = intervalMinutes * 60 * 1000;
  return new Date(Math.floor(date.getTime() / intervalMs) * intervalMs);
}

function formatBucketTime(date: Date) {
  // tooltip에는 30분 단위 시각을 그대로 표시
  return new Intl.DateTimeFormat('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date);
}

function createBucketStarts(hours: number, intervalMinutes: number, now = new Date()) {
  const intervalMs = intervalMinutes * 60 * 1000;
  const end = floorToInterval(now, intervalMinutes);
  const start = floorToInterval(new Date(end.getTime() - hours * 60 * 60 * 1000), intervalMinutes);
  const bucketStarts: string[] = [];

  for (let time = start.getTime(); time <= end.getTime(); time += intervalMs) {
    bucketStarts.push(new Date(time).toISOString());
  }

  return bucketStarts;
}

function normalizeBucketKey(value: string, intervalMinutes: number) {
  // backend timestamp를 프론트 bucket 기준으로 맞춤
  return floorToInterval(new Date(value), intervalMinutes).toISOString();
}

function createEmptyLevelCountBucket(): LevelCountBucket {
  // 각 30분 bucket은 항상 0부터 시작.
  return {
    cautionCount: 0,
    warningCount: 0,
    dangerCount: 0,
  };
}

function shouldShowHourlyDot(bucketStart: string) {
  // 그래프 점은 한 시간 간격으로만 표시
  return new Date(bucketStart).getMinutes() === 0;
}

export function buildRiskTrendPoints(
  episodes: EpisodeItem[],
  hours = 24,
  intervalMinutes = 30,
): RiskTrendPoint[] {
  const levelCountBuckets = new Map<string, LevelCountBucket>();

  episodes.forEach((episode) => {
    // 사건이 시작된 30분 bucket에 episode 1건으로 집계
    const key = normalizeBucketKey(episode.started_at, intervalMinutes);
    const current = levelCountBuckets.get(key) ?? createEmptyLevelCountBucket();

    if (episode.level === '위험') {
      current.dangerCount += 1;
    } else if (episode.level === '경고') {
      current.warningCount += 1;
    } else {
      current.cautionCount += 1;
    }

    levelCountBuckets.set(key, current);
  });

  return createBucketStarts(hours, intervalMinutes).map((bucketStart) => {
    const levelBucket = levelCountBuckets.get(bucketStart) ?? createEmptyLevelCountBucket();
    const date = new Date(bucketStart);

    return {
      time: formatBucketTime(date),
      bucketStart,
      cautionCount: levelBucket.cautionCount,
      warningCount: levelBucket.warningCount,
      dangerCount: levelBucket.dangerCount,
      showDot: shouldShowHourlyDot(bucketStart),
    };
  });
}