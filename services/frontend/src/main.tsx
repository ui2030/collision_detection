// React 앱의 진입점.
// index.html 의 <div id="root"> 를 찾아서 React 트리를 마운트.
// React 18+ 에서는 createRoot API 사용 (구버전 ReactDOM.render 는 deprecated).

import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

ReactDOM.createRoot(document.getElementById('root')!).render(
  // StrictMode: 개발 시에만 동작. 잠재적 문제(side-effect 두 번 실행 등)를 조기에 노출.
  // prod 빌드에선 자동 제거됨.
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
