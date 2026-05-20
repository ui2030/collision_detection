// 지게차 충돌 방지 관제 대시보드의 정적 메인 레이아웃을 구성하는 페이지
import { useState } from 'react';
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { MdForklift, MdPerson, MdSpeed } from "react-icons/md";
import { FaRegBell, FaBell, FaCog, FaShieldAlt, FaWalking } from "react-icons/fa";
import { PiSirenDuotone, PiMegaphoneDuotone, PiWarningDuotone } from "react-icons/pi";
import './DashboardPage.css';

type CameraItem = {
  id: string;
  desc: string;
  status: string;
  active?: boolean;
  offline?: boolean;
};

type LogItem = {
  type: '위험' | '경고' | '주의';
  loc: string;
  msg: string;
  time: string;
  className: string;
};

const chartData = [
  { time: '00:00', score: 34, count: 8 },
  { time: '02:00', score: 50, count: 13 },
  { time: '04:00', score: 63, count: 19 },
  { time: '06:00', score: 56, count: 15 },
  { time: '08:00', score: 61, count: 16 },
  { time: '10:00', score: 68, count: 22 },
  { time: '12:00', score: 78, count: 25 },
  { time: '14:00', score: 65, count: 19 },
  { time: '16:00', score: 57, count: 14 },
  { time: '18:00', score: 47, count: 17 },
  { time: '20:00', score: 42, count: 12 },
  { time: '22:00', score: 54, count: 16 },
  { time: '24:00', score: 61, count: 17 },
];

function DashboardPage() {
  const [selectedCam, setSelectedCam] = useState<string>('CAM 01');

  const cameraList: CameraItem[] = [
    { id: 'CAM 01', desc: '1층 자재 창고 입구', status: '실시간' },
    { id: 'CAM 02', desc: '1층 자재 구역', status: '실시간' },
    { id: 'CAM 03', desc: '2층 포장 구역', status: '실시간' },
    { id: 'CAM 04', desc: '2층 출하 구역', status: '오프라인', offline: true },
    { id: 'CAM 05', desc: '외부 하역장', status: '실시간' },
  ];

  const logs: LogItem[] = [
    { type: '위험', loc: 'CAM 01 1F 입구-북측', msg: '지게차-사람 근접 감지', time: '14:32:28', className: 'log-danger' },
    { type: '경고', loc: 'CAM 02 1F 중앙 통로', msg: '지게차-지게차 근접 감지', time: '14:30:15', className: 'log-warning' },
    { type: '주의', loc: 'CAM 05 2F 벽 통로', msg: '보행자 구역 진입 감지', time: '14:28:41', className: 'log-info' },
    { type: '경고', loc: 'CAM 03 1F 출하장', msg: '지정 속도 초과 감지', time: '14:25:07', className: 'log-warning' },
  ];

  return (
    <div className="dashboard-container">
      <header className="dashboard-header">
        <div className="header-logo">
          <span className="logo-icon"><FaShieldAlt size={16}/></span>
          <h1>지게차 충돌 방지 모니터링 시스템</h1>
        </div>
        <div className="header-info">
          <span className="server-time">2025-05-20 14:32:45</span>
          <span className="header-icon header-bell"><FaRegBell size={18}/></span>
          <div className="user-profile">
            <span className='header-icon header-person'><MdPerson size={20}/></span>
            <span className="user-name">운영자</span>
            <span className="dropdown-arrow">▼</span>
          </div>
        </div>
      </header>

      <section className="dashboard-body-top">
        <aside className="sidebar-cameras">
          <div className="camera-list-wrapper">
            <div className="sidebar-title-area">
              <h3>카메라 목록</h3>
              <span className="total-badge">전체 12</span>
            </div>
            <div className="camera-items-stack">
              {cameraList.map((cam) => (
                <button
                  key={cam.id}
                  type="button"
                  onClick={() => !cam.offline && setSelectedCam(cam.id)}
                  className={`camera-card ${cam.id === selectedCam ? 'active' : ''} ${cam.offline ? 'offline' : ''}`}
                >
                  <div className="camera-card-header">
                    <span className="cam-id"><span className="cam-dot" />{cam.id}</span>
                    <span className="cam-status"><span>●</span> {cam.status}</span>
                  </div>
                  <p className="camera-desc">{cam.desc}</p>
                </button>
              ))}
            </div>
          </div>
          <button className="manage-btn" type="button"><FaCog size={15}/> 카메라 관리</button>
        </aside>

        <main className="main-video-stream">
          <div className="video-header">
            <div className="video-title">
              <span>1F 입구-북측</span>
              <span className="live-badge">● LIVE</span>
            </div>
            <span className="video-specs">1920 x 1080&nbsp;&nbsp;|&nbsp;&nbsp;H.264</span>
          </div>

          <div className="video-screen-area">
            <div className="video-placeholder-bg" />
            <div className="video-dim-layer" />

            <div className="bbox bbox-person">
              <span className="bbox-label"><FaWalking size={15}/> 사람</span>
            </div>

            <div className="bbox bbox-forklift">
              <span className="bbox-label"><MdForklift size={16} /> 지게차</span>
            </div>

            <div className="danger-zone-beam" />

            <div className="alert-overlay-banner">
              <div className="alert-icon"><PiSirenDuotone size={24} color='#fff8d2'/></div>
              충돌 위험 감지
            </div>
          </div>
        </main>

        <section className="sidebar-widgets">

          <div className="metric-card alert-card">
            <span className="metric-icon"><FaBell color='#f3ef10'/></span>
            <div className="alert-summary-content">
              <p className="metric-label">오늘 알림 수</p>
              <p className="metric-value value-amber">37 <span className="unit">건</span></p>
              <div className="metric-sub-stats">
                <span className="sub-red">위험 3</span>
                <span>|</span>
                <span className="sub-amber">경고 24</span>
                <span>|</span>
                <span>주의 10</span>
              </div>
            </div>
          </div>

          <div className="metric-card incident-card">
            <span className="metric-icon"><PiSirenDuotone color='red'/></span>
            <div className="metric-body">
              <p className="metric-label">실 사고 건수</p>
              <p className="metric-value value-red">5 <span className="unit">건</span></p>
              <button className="history-link" type="button"><a href="#" className="hover-underline-ltr">오늘 발생한 사고 이력 &gt;</a></button>
            </div>
          </div>
          
          <div className="risk-object-card">
            <div className="risk-score-box">
              <div className="gauge-section">
                <h4 className="section-title">실시간 위험 점수</h4>
                <div className="gauge-wrapper">

                  {/* viewBox "0 0 200 130"로 자체 고정 비율(비례 좌표계)을 생성 */}
                  <svg viewBox="0 0 200 130" className="gauge-svg">
                    <defs>
                      {/* 해결 1: 색상 지정 문제 완벽 해결 (여기서 색상과 영역 비율 마음대로 조절 가능) */}
                      <linearGradient id="riskGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                        <stop offset="0%" stopColor="#22c55e" />   {/* 0점~ 구역: 초록 */}
                        <stop offset="50%" stopColor="#facc15" />  {/* 중간 구역: 노랑 */}
                        <stop offset="100%" stopColor="#ef4444" /> {/* 100점 구역: 빨강 */}
                      </linearGradient>
                    </defs>

                    {/* 배경 회색 트랙 */}
                    <path
                      d="M 20 100 A 80 80 0 0 1 180 100"
                      fill="none"
                      stroke="#1e293b"
                      strokeWidth="18"
                      strokeLinecap="round"
                    />

                    {/* 컬러 게이지 트랙 */}
                    {/* 팁: React 상태(State)와 연동할 때 
                        점수가 N점이라면 strokeDashoffset을 `251.2 * (1 - (N / 100))` 로 설정하면 게이지가 움직입니다. */}
                    <path
                      d="M 20 100 A 80 80 0 0 1 180 100"
                      fill="none"
                      stroke="url(#riskGrad)"
                      strokeWidth="18"
                      strokeLinecap="round"
                      strokeDasharray="251.2" /* 전체 궤도 길이: 2 * π * 80 * (180/360) = 약 251.2 */
                      strokeDashoffset="62.8" /* 75점 예시: 251.2 * (1 - 0.75) = 62.8 */
                    />

                    {/* 해결 2: SVG 좌표계 내부에 텍스트를 박제하여 해상도가 변해도 게이지 궤도 주변에 절대 고정 */}
                    <text x="20" y="125" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">0</text>
                    <text x="31" y="32.5" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">25</text>
                    <text x="100" y="9.5" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">50</text>
                    <text x="173" y="32.5" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">75</text>
                    <text x="180" y="125" fill="#8fa6c6" fontSize="12" textAnchor="middle" fontWeight="700">100</text>
                  </svg>
                  
                  <div className="gauge-text-center">
                    <p className="score-num">75 <span className="score-max">/100</span></p>
                    <span className="status-badge-high">높음</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="top-danger-object">
              <h4 className="section-title">최고 위험 객체</h4>
              <div className="object-info">
                <div className="object-info-left">
                  <span className="object-icon"><MdForklift color='orange' className='responsive-forklift-icon'/></span>
                  <div>
                    <p className="object-label">최고 위험 객체</p>
                    <p className="object-name">지게차</p>
                    <p className="object-time">1층 입구-북측 | 14:32:40</p>
                  </div>
                </div>
                <p className="object-score">92<span className="score-max">/100</span></p>
              </div>
            </div>
          </div>
        </section>
      </section>

      <section className="dashboard-body-bottom">
        <div className="panel-box trend-panel">
          <div className="panel-heading-row">
            <h4 className="section-title">시간대별 위험 추세</h4>
            <div className="chart-legend">
              <span className="legend-score">위험 점수</span>
              <span className="legend-count">위험 감지 건수</span>
            </div>
          </div>
          <div className="chart-container">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 12, right: 18, bottom: 4, left: -20 }}>
                <XAxis dataKey="time" stroke="#7f94b4" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis stroke="#7f94b4" fontSize={11} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1a30', borderColor: '#334155', color: '#fff' }} />
                <Line type="monotone" dataKey="score" stroke="#ef4444" strokeWidth={3} dot={{ r: 3 }} name="위험 점수" />
                <Line type="monotone" dataKey="count" stroke="#eab308" strokeWidth={2.5} dot={{ r: 3 }} name="위험 감지 건수" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel-box recent-alert-panel">
          <h4 className="section-title">최근 알림</h4>
          <div className="log-list-scroll">
            {logs.map((log) => (
              <div key={`${log.loc}-${log.time}`} className="log-row">
                <span className={`log-type-col ${log.className}`}><PiWarningDuotone size={14} color='#ffbb00'/> {log.type}</span>
                <span className="log-loc-col">{log.loc}</span>
                <span className="log-msg-col">{log.msg}</span>
                <span className="log-time-col">{log.time}</span>
              </div>
            ))}
          </div>
          <button className="view-all-btn" type="button"><a href="#" className="hover-underline-ltr">전체 알림 보기 &gt;</a></button>
        </div>

        <div className="panel-box actions-panel">
          <h4 className="section-title">단계별 대응</h4>
          <div className="step-action-grid">
            <div className="step-card card-step1">
              <span className="step-badge badge-step1">1단계</span>
              <span className="step-icon"><PiMegaphoneDuotone color='#ffffff'/></span>
              <p className="step-title">긴급 방송</p>
              <p className="step-desc">현장 경고 및 방송 송출</p>
            </div>
            <div className="step-card card-step2">
              <span className="step-badge badge-step2">2단계</span>
              <span className="step-icon"><MdSpeed color='#ffffff' /></span>
              <p className="step-title">지게차 속도 제한</p>
              <p className="step-desc">지게차 최고 속도 제한</p>
            </div>
            <div className="step-card card-step3">
              <span className="step-badge badge-step3">3단계</span>
              <span className="step-icon"><MdPerson color='#ffffff' /></span>
              <p className="step-title">관리자 호출</p>
              <p className="step-desc">관리자에게 긴급 알림</p>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

export default DashboardPage;
