// 좌측 카메라 목록과 카메라 관리 버튼을 표시하는 컴포넌트
import { FaCog } from 'react-icons/fa';
import { useCameras } from '../hooks/useCameras';
import type { CameraStatus } from '../types/camera';
import { toCameraListItems } from '../utils/cameraViewModel';

interface CameraListPanelProps {
  selectedCameraId: string;
  onSelectCamera: (cameraId: string) => void;
  onOpenManage: () => void;
  // 카메라별 실시간 live 상태 (WS 메시지 기반). 있으면 backend status 보다 우선 적용.
  liveStatus?: Record<string, CameraStatus>;
}

export function CameraListPanel({
  selectedCameraId,
  onSelectCamera,
  onOpenManage,
  liveStatus,
}: CameraListPanelProps) {
  const camerasQuery = useCameras();
  const cameras = camerasQuery.data?.cameras ?? [];
  const total = camerasQuery.data?.total ?? cameras.length;

  // API 카메라 목록을 기존 카드 UI에서 사용하는 화면 데이터로 변환.
  const cameraItems = toCameraListItems(cameras, selectedCameraId, liveStatus);

  return (
    <aside className="sidebar-cameras">
      <div className="camera-list-wrapper">
        <div className="sidebar-title-area">
          <h3>카메라 목록</h3>
          <span className="total-badge">전체 {total}</span>
        </div>

        <div className="camera-items-stack">
          {cameraItems.map((camera) => {
            // 오프라인 카메라는 선택하지 않도록 차단.
            const disabled = camera.statusType === 'offline';

            return (
              <button
                key={camera.id}
                type="button"
                onClick={() => !disabled && onSelectCamera(camera.id)}
                className={`camera-card ${camera.active ? 'active' : ''} ${disabled ? 'offline' : ''}`}
                disabled={disabled}
              >
                <div className="camera-card-header">
                  <span className="cam-id">
                    <span className="cam-dot" />
                    {camera.displayId}
                  </span>
                  <span className="cam-status">
                    <span>●</span> {camera.statusLabel}
                  </span>
                </div>
                <p className="camera-desc">{camera.name}</p>
              </button>
            );
          })}

          {cameraItems.length === 0 && (
            <div className="camera-card offline">
              <div className="camera-card-header">
                <span className="cam-id">
                  <span className="cam-dot" />
                  CAM --
                </span>
                <span className="cam-status">
                  <span>●</span> 대기
                </span>
              </div>
              <p className="camera-desc">등록된 카메라가 없습니다.</p>
            </div>
          )}
        </div>
      </div>

      <button className="manage-btn" type="button" onClick={onOpenManage}>
        <FaCog size={15} /> 카메라 관리
      </button>
    </aside>
  );
}
