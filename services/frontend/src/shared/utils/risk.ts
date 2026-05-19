// 위험 점수와 위험 단계 변환을 담당하는 유틸리티
import type { RiskLevel } from '../../features/stats/types/stats';

export type RiskStatus = 'normal' | 'caution' | 'warning' | 'danger';

export interface RiskThresholds {
  caution: number;
  warning?: number;
  danger: number;
}

export const DEFAULT_RISK_THRESHOLDS: RiskThresholds = {
  caution: 30,
  warning: 60,
  danger: 80,
};

export function toRiskScorePercent(risk: number | null | undefined) {
  // WebSocket risk는 0~1 값이므로 화면 표시용 0~100 점수로 변환
  if (risk === null || risk === undefined) {
    return null;
  }

  return Math.round(risk * 100);
}

export function getRiskStatus(
  score: number | null | undefined,
  thresholds = DEFAULT_RISK_THRESHOLDS,
): RiskStatus {
  // 점수가 없거나 주의 기준 미만이면 정상 처리
  if (score === null || score === undefined || score < thresholds.caution) {
    return 'normal';
  }

  // 가장 높은 단계부터 검사해야 위험일 때 주의/경고가 같이 뜨지 않음
  if (score >= thresholds.danger) {
    return 'danger';
  }

  // warning 구간이 빠진 2단계 threshold도 처리
  if (thresholds.warning !== undefined && score >= thresholds.warning) {
    return 'warning';
  }

  return 'caution';
}

export function getRiskLevel(
  score: number | null | undefined,
  thresholds = DEFAULT_RISK_THRESHOLDS,
): RiskLevel | null {
  const status = getRiskStatus(score, thresholds);

  // 화면과 API에서 쓰는 한글 위험 단계로 변환
  if (status === 'danger') {
    return '위험';
  }

  if (status === 'warning') {
    return '경고';
  }

  if (status === 'caution') {
    return '주의';
  }

  return null;
}
