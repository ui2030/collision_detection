// 위험 점수와 감지 건수를 30분 단위 그래프 데이터로 병합하는 유틸리티
import type {
  DetectionCountBucket,
  RiskHistoryPoint,
  RiskTrendPoint,
} from '../types/stats';

function floorToInterval(date: Date, intervalMinutes: number) {
  // Date를 30분 같은 bucket 시작 시각으로 내림 처리
  const intervalMs = intervalMinutes * 60 * 1000;
  return new Date(Math.floor(date.getTime() / intervalMs) * intervalMs);
}

function formatBucketTime(date: Date) {
  // 그래프 tooltip에는 날짜보다 시각 중심으로 표시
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
    // ISO 문자열을 key로 사용해서 risk와 count 데이터를 같은 bucket에 병합
    bucketStarts.push(new Date(time).toISOString());
  }

  return bucketStarts;
}

function normalizeBucketKey(value: string, intervalMinutes: number) {
  // backend가 내려준 시각을 프론트 bucket 기준으로 다시 맞춤
  return floorToInterval(new Date(value), intervalMinutes).toISOString();
}

export function buildRiskTrendPoints(
  riskPoints: RiskHistoryPoint[],
  countBuckets: DetectionCountBucket[],
  hours = 24,
  intervalMinutes = 30,
): RiskTrendPoint[] {
  const riskBuckets = new Map<string, { sum: number; count: number }>();
  const countBucketMap = new Map<string, number>();

  riskPoints.forEach((point) => {
    const key = normalizeBucketKey(point.timestamp, intervalMinutes);
    const current = riskBuckets.get(key) ?? { sum: 0, count: 0 };

    // risk는 0~1 값이므로 그래프용 평균 산출 후 0~100으로 변환
    riskBuckets.set(key, {
      sum: current.sum + point.risk,
      count: current.count + 1,
    });
  });

  countBuckets.forEach((bucket) => {
    const key = normalizeBucketKey(bucket.bucket_start, intervalMinutes);

    // 같은 bucket이 중복으로 내려와도 합산되도록 처리
    countBucketMap.set(key, (countBucketMap.get(key) ?? 0) + bucket.count);
  });

  return createBucketStarts(hours, intervalMinutes).map((bucketStart) => {
    const riskBucket = riskBuckets.get(bucketStart);
    const date = new Date(bucketStart);

    return {
      time: formatBucketTime(date),
      bucketStart,
      riskScoreAvg: riskBucket ? Math.round((riskBucket.sum / riskBucket.count) * 100) : null,
      detectionCount: countBucketMap.get(bucketStart) ?? 0,
    };
  });
}
