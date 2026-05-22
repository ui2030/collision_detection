// 위험 점수와 episode 건수를 30분 단위 그래프 데이터로 병합하는 유틸리티
import type { EpisodeItem } from '../../alerts/types/event';
import type {
  RiskHistoryPoint,
  RiskTrendPoint,
} from '../types/stats';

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

function normalizeRiskScore(risk: number) {
  // backend risk는 0~1 값이므로 화면 표시용 0~100 점수로 변환
  return Math.max(0, Math.min(100, Math.round(risk * 100)));
}

function shouldShowHourlyDot(bucketStart: string) {
  // 그래프 점은 한 시간 간격으로만 표시
  return new Date(bucketStart).getMinutes() === 0;
}

export function buildRiskTrendPoints(
  riskPoints: RiskHistoryPoint[],
  episodes: EpisodeItem[],
  hours = 24,
  intervalMinutes = 30,
): RiskTrendPoint[] {
  const riskBuckets = new Map<string, { maxRisk: number }>();
  const episodeCountBuckets = new Map<string, number>();

  riskPoints.forEach((point) => {
    const key = normalizeBucketKey(point.timestamp, intervalMinutes);
    const current = riskBuckets.get(key);

    if (!current) {
      riskBuckets.set(key, { maxRisk: point.risk });
      return;
    }

    // 30분 동안의 측정 기록 중 가장 높은 risk를 위험 점수로 사용
    riskBuckets.set(key, {
      maxRisk: Math.max(current.maxRisk, point.risk),
    });
  });

  episodes.forEach((episode) => {
    // 사건이 시작된 30분 bucket에 episode 1건으로 집계
    const key = normalizeBucketKey(episode.started_at, intervalMinutes);
    episodeCountBuckets.set(key, (episodeCountBuckets.get(key) ?? 0) + 1);
  });

  return createBucketStarts(hours, intervalMinutes).map((bucketStart) => {
    const riskBucket = riskBuckets.get(bucketStart);
    const date = new Date(bucketStart);

    return {
      time: formatBucketTime(date),
      bucketStart,
      riskScoreMax: riskBucket ? normalizeRiskScore(riskBucket.maxRisk) : null,
      detectionCount: episodeCountBuckets.get(bucketStart) ?? 0,
      showDot: shouldShowHourlyDot(bucketStart),
    };
  });
}