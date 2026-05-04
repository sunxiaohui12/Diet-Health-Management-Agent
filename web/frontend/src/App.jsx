import { useState } from 'react'
import DailyFoodPanel from './components/DailyFoodPanel.jsx'
import DietPlanPanel from './components/DietPlanPanel.jsx'
import HealthPanel from './components/HealthPanel.jsx'

const tabs = [
  { id: 'health', label: '健康评估' },
  { id: 'diet', label: '饮食建议' },
  { id: 'daily', label: '每日饮食' },
]

export default function App() {
  const [activeTab, setActiveTab] = useState('health')
  const [agentResult, setAgentResult] = useState(null)
  const [currentUserId, setCurrentUserId] = useState('001')

  return (
    <main className="shell">
      <header className="hero">
        <div>
          <p className="eyebrow">Diet Manage Agent</p>
          <h1>健康评估、饮食建议与每日饮食记录</h1>
          <p className="heroText">连接现有 LangGraph、Memory 和本地 Qwen2.5-VL 图片识别模块。</p>
        </div>
        <div className="userBadge">当前用户：{currentUserId || '未设置'}</div>
      </header>

      <nav className="tabs">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            className={activeTab === tab.id ? 'tab active' : 'tab'}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {activeTab === 'health' && (
        <HealthPanel
          currentUserId={currentUserId}
          onUserIdChange={setCurrentUserId}
          onResult={setAgentResult}
        />
      )}
      {activeTab === 'diet' && <DietPlanPanel result={agentResult} />}
      {activeTab === 'daily' && <DailyFoodPanel currentUserId={currentUserId} onUserIdChange={setCurrentUserId} />}
    </main>
  )
}
