// 카메라별 live 상태를 WebSocket DetectionFrame 메시지 기반으로 계산한다.
//
// 왜 backend 가 아니라 frontend 인가:
//   backend 가 매 frame 마다 cam_id 추출하지 않아도 frontend 가 이미 모든
//   DetectionFrame 을 받고 있다. 같은 신호를 양쪽에서 보기보단 한쪽에서만
//   계산해 backend / inference 변경을 0 으로 유지한다.
//
// 동작:
//   1. detectionStream 의 latestFrame 이 갱신될 때마다 그 cam_id 의
//      last-seen 시각을 ref 에 기록 (setState 트리거 안 함 → rerender 0).
//   2. 1초마다 setInterval 로 status 재계산해서 state 로 push.
//      매 frame 마다 setState 하면 7.5~15Hz rerender → 무거움. 1초 주기면
//      UI 갱신 5초 임계값 대비 충분히 미세.
//   3. ONLINE_THRESHOLD_MS 안에 frame 이 있었으면 online, 아니면 offline.
//
// 한계:
//   페이지 첫 로드 직후 ~1초 (첫 interval tick 전) 은 모든 카메라가
//   liveStatus 에 없음 → 호출자가 backend status (CameraInfo.status) 로 fallback.
//   WS 가 늦게 연결되면 처음 N 초 모든 카메라가 offline 으로 보일 수 있음
//   (정상 — N 초 후 정확해짐).
import { useEffect, useRef, useState } from 'react';
import type { DetectionFrame } from '../../monitoring/types/detection';
import type { CameraStatus } from '../types/camera';

// 마지막 frame 이후 이 시간 안이면 online. inference 의 PUSH_EVERY_N_FRAMES=4
// 기준 7.5Hz 푸시 (frame 간격 ~130ms) 라 5000ms 면 약 37 frame 누락 후 offline.
const ONLINE_THRESHOLD_MS = 5000;
// status 재계산 주기. 1초면 UI 반응성과 rerender 비용의 균형.
const RECOMPUTE_INTERVAL_MS = 1000;

export function useCameraLiveStatus(
  latestFrame: DetectionFrame | null,
): Record<string, CameraStatus> {
  const lastSeenRef = useRef<Record<string, number>>({});
  const [liveStatus, setLiveStatus] = useState<Record<string, CameraStatus>>({});

  // 새 frame 들어올 때마다 last-seen 갱신 (ref 만 — rerender 없음).
  // 필드명 주의: WS 원본은 cam_id 인데 detectionFrame.ts 가 camera_id 로 정규화한다.
  useEffect(() => {
    const camId = latestFrame?.camera_id;
    if (camId) {
      lastSeenRef.current[camId] = Date.now();
    }
  }, [latestFrame]);

  // 1초마다 status 재계산. 카메라 카드 N 개 만 rerender (가벼움).
  useEffect(() => {
    const tick = () => {
      const now = Date.now();
      const next: Record<string, CameraStatus> = {};
      for (const [camId, lastSeen] of Object.entries(lastSeenRef.current)) {
        next[camId] = now - lastSeen <= ONLINE_THRESHOLD_MS ? 'online' : 'offline';
      }
      setLiveStatus(next);
    };
    tick();
    const id = setInterval(tick, RECOMPUTE_INTERVAL_MS);
    return () => clearInterval(id);
  }, []);

  return liveStatus;
}
