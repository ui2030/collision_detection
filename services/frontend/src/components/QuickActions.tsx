export function QuickActions() {
  return (
    <div className="quick-actions">
      <div className="quick-actions__title">빠른 대응</div>
      <button
        className="quick-btn quick-btn--warn"
        onClick={() => window.alert('경고 방송 전송')}
      >
        📢 경고 방송
      </button>
      <button
        className="quick-btn quick-btn--orange"
        onClick={() => window.alert('지게차 속도 제한 적용')}
      >
        🚦 지게차 속도 제한
      </button>
      <button
        className="quick-btn quick-btn--blue"
        onClick={() => window.alert('관리자 호출')}
      >
        📞 관리자 호출
      </button>
    </div>
  )
}
