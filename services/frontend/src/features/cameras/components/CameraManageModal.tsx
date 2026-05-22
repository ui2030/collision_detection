// 카메라 추가, 수정, 삭제 UI를 제공하는 관리 모달 컴포넌트
import { useCameras } from '../hooks/useCameras';
import { formatCameraDisplayId, getCameraStatusLabel } from '../utils/cameraViewModel';

interface CameraManageModalProps {
  open: boolean;
  onClose: () => void;
}

export function CameraManageModal({ open, onClose }: CameraManageModalProps) {
  const camerasQuery = useCameras();
  const cameras = camerasQuery.data?.cameras ?? [];

  if (!open) {
    return null;
  }

  return (
    <div className="dashboard-modal-backdrop" role="presentation" onClick={onClose}>
      <section
        className="dashboard-modal camera-manage-modal"
        role="dialog"
        aria-modal="true"
        aria-label="카메라 관리"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="dashboard-modal-header">
          <div>
            <h3>카메라 관리</h3>
            <p>카메라 추가, 수정, 삭제 기능은 API 연결 전 UI만 제공합니다.</p>
          </div>
          <button className="dashboard-modal-close" type="button" onClick={onClose}>
            닫기
          </button>
        </div>

        <div className="dashboard-modal-body">
          <div className="modal-action-row">
            <button type="button">카메라 추가</button>
            <button type="button">선택 수정</button>
            <button type="button">선택 삭제</button>
          </div>

          <div className="modal-table-wrap">
            <table className="dashboard-modal-table">
              <thead>
                <tr>
                  <th>표시 ID</th>
                  <th>카메라명</th>
                  <th>상태</th>
                  <th>스트림</th>
                </tr>
              </thead>
              <tbody>
                {cameras.map((camera) => (
                  <tr key={camera.id}>
                    <td>{formatCameraDisplayId(camera.id)}</td>
                    <td>{camera.location ?? camera.location_name ?? camera.name}</td>
                    <td>{getCameraStatusLabel(camera.status)}</td>
                    <td>{camera.stream_url}</td>
                  </tr>
                ))}

                {cameras.length === 0 && (
                  <tr>
                    <td colSpan={4}>등록된 카메라가 없습니다.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}