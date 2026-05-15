import { useCameras } from '../hooks/useSystem'

interface Props {
  selectedCam: string
  onSelect: (id: string) => void
}

export function CameraListPanel({ selectedCam, onSelect }: Props) {
  const { data, loading } = useCameras()

  return (
    <div className="cam-list">
      <div className="cam-list__header">카메라 목록</div>
      {loading && !data && (
        <div className="loading-msg" style={{ padding: '8px 10px' }}>로딩 중…</div>
      )}
      {data?.cameras.map(cam => (
        <button
          key={cam.id}
          className={`cam-list__item${cam.id === selectedCam ? ' cam-list__item--active' : ''}`}
          onClick={() => onSelect(cam.id)}
        >
          <div className="cam-list__cam-row">
            <span className={`cam-list__dot cam-list__dot--${cam.status}`} />
            <span className="cam-list__name">{cam.name}</span>
          </div>
          <span className={`cam-list__status cam-list__status--${cam.status}`}>
            {cam.status === 'online' ? '● 온라인' : '○ 오프라인'}
          </span>
        </button>
      ))}
    </div>
  )
}
