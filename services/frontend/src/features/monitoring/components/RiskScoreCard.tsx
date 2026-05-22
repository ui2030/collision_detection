// 실시간 위험 점수와 최고 위험 객체 카드를 표시하는 컴포넌트
import { useStatsSummary } from '../../stats/hooks/useStatsSummary';
import { MdForklift } from 'react-icons/md';
import { useCameras } from '../../cameras/hooks/useCameras';
import {
  getRealtimeRiskViewModel,
  getTopRiskObjectViewModel,
  isSelectedCameraFrame,
} from '../utils/riskScore';
import type { DetectionFrame } from '../types/detection';

interface RiskScoreCardProps {
  selectedCameraId: string;
  latestFrame: DetectionFrame | null;
}

export function RiskScoreCard({ selectedCameraId, latestFrame: streamFrame }: RiskScoreCardProps) {
  const camerasQuery = useCameras();
  const statsSummary = useStatsSummary();
  const cameras = camerasQuery.data?.cameras ?? [];

  // 선택된 카메라 위치명을 최고 위험 객체 위치 표시값으로 사용.
  const selectedCamera = cameras.find((camera) => camera.id === selectedCameraId) ?? null;
  const locationName =
    selectedCamera?.location
    ?? selectedCamera?.location_name
    ?? selectedCamera?.name
    ?? selectedCameraId.toUpperCase();

  const topRiskCamera = statsSummary.data?.top_risk_episode?.cam_id
    ? cameras.find((camera) => camera.id === statsSummary.data?.top_risk_episode?.cam_id) ?? null
    : null;

  const topRiskLocationName =
    topRiskCamera?.location
    ?? topRiskCamera?.location_name
    ?? topRiskCamera?.name
    ?? locationName;

  const latestFrame = isSelectedCameraFrame(streamFrame, selectedCameraId)
    ? streamFrame
    : null;

  const risk = getRealtimeRiskViewModel(latestFrame);
  const topRiskObject = getTopRiskObjectViewModel(
    latestFrame,
    topRiskLocationName,
    statsSummary.data?.top_risk_episode ?? null,
  );

  return (
    <div className="risk-object-card">
      <div className="risk-score-box">
        <div className="gauge-section">
          <h4 className="section-title">실시간 위험 점수</h4>

          <div className="gauge-wrapper">
            <svg viewBox="0 0 200 130" className="gauge-svg">
              <defs>
                <linearGradient id="riskGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#22c55e" />
                  <stop offset="50%" stopColor="#facc15" />
                  <stop offset="100%" stopColor="#ef4444" />
                </linearGradient>
              </defs>

              <path
                d="M 20 100 A 80 80 0 0 1 180 100"
                fill="none"
                stroke="#1e293b"
                strokeWidth="18"
                strokeLinecap="round"
              />

              <path
                d="M 20 100 A 80 80 0 0 1 180 100"
                fill="none"
                stroke="url(#riskGrad)"
                strokeWidth="18"
                strokeLinecap="round"
                strokeDasharray="251.2"
                strokeDashoffset={risk.gaugeOffset}
              />

              <text x="20" y="125" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">0</text>
              <text x="31" y="32.5" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">25</text>
              <text x="100" y="9.5" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">50</text>
              <text x="173" y="32.5" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">75</text>
              <text x="180" y="125" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">100</text>
            </svg>

            <div className="gauge-text-center">
              <p className="score-num">
                {risk.score} <span className="score-max">/100</span>
              </p>
              <span className="status-badge-high">{risk.statusLabel}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="top-danger-object">
        <h4 className="section-title">최고 위험 객체</h4>

        <div className="object-info">
          <div className="object-info-left">
            <span className="object-icon">
              <MdForklift color="orange" className="responsive-forklift-icon" />
            </span>

            <div>
              <p className="object-name">{topRiskObject.name}</p>
              <p className="object-time">
                {topRiskObject.location} <br />
                {topRiskObject.time}
              </p>
            </div>
          </div>

          <p className="object-score">
            {topRiskObject.score}
            <span className="score-max">/100</span>
          </p>
        </div>
      </div>
    </div>
  );
}