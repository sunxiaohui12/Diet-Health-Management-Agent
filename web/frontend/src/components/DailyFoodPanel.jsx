import { useEffect, useState } from 'react'
import { fetchDailyFeedback, fetchDailySummary, uploadFood } from '../api.js'
import MarkdownBlock from './MarkdownBlock.jsx'

const today = new Date().toISOString().slice(0, 10)
const mealOptions = [
  ['breakfast', '早餐'],
  ['lunch', '午餐'],
  ['dinner', '晚餐'],
  ['snack', '加餐'],
]

function MealTotals({ totals }) {
  const entries = Object.values(totals || {})
  if (!entries.length) return <p className="empty">今天还没有饮食记录。</p>
  return (
    <div className="mealCards compact">
      {entries.map((meal) => (
        <article className="mealCard" key={meal.meal_type}>
          <div className="mealHead">
            <h3>{meal.meal_type_label}</h3>
            <span>{meal.calories} kcal</span>
          </div>
          <p>
            P {meal.protein_g}g · C {meal.carbs_g}g · F {meal.fat_g}g
          </p>
          <ul>
            {(meal.items || []).map((item) => (
              <li key={`${item.created_at}-${item.food_name}`}>
                <strong>{item.food_name}</strong>
                <span>{item.kcal} kcal</span>
              </li>
            ))}
          </ul>
        </article>
      ))}
    </div>
  )
}

export default function DailyFoodPanel({ currentUserId, onUserIdChange }) {
  const [userId, setUserId] = useState(currentUserId || '001')
  const [date, setDate] = useState(today)
  const [mealType, setMealType] = useState('lunch')
  const [image, setImage] = useState(null)
  const [uploadResult, setUploadResult] = useState(null)
  const [summary, setSummary] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setUserId(currentUserId || '001')
  }, [currentUserId])

  async function refresh() {
    if (!userId) return
    setError('')
    try {
      const [summaryData, feedbackData] = await Promise.all([
        fetchDailySummary(userId, date),
        fetchDailyFeedback(userId, date),
      ])
      setSummary(summaryData.summary)
      setFeedback(feedbackData)
      onUserIdChange(userId)
    } catch (err) {
      setError(err.message)
    }
  }

  async function submit(event) {
    event.preventDefault()
    if (!image) {
      setError('请先选择一张食物图片。')
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await uploadFood({ userId, mealType, image })
      setUploadResult(data)
      setSummary(data.daily_summary)
      const feedbackData = await fetchDailyFeedback(userId, date)
      setFeedback(feedbackData)
      onUserIdChange(userId)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="grid two">
      <form className="card formGrid" onSubmit={submit}>
        <div className="sectionTitle wide">
          <h2>每日饮食上传</h2>
          <p>选择餐次并上传图片，系统会识别食物、估算热量并写入 Agent memory。</p>
        </div>
        <label>
          用户 ID
          <input value={userId} onChange={(e) => setUserId(e.target.value)} />
        </label>
        <label>
          日期
          <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label>
          餐次
          <select value={mealType} onChange={(e) => setMealType(e.target.value)}>
            {mealOptions.map(([value, label]) => (
              <option value={value} key={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="wide">
          食物图片
          <input type="file" accept="image/*" onChange={(e) => setImage(e.target.files?.[0] || null)} />
        </label>
        <button className="primary wide" disabled={loading}>
          {loading ? '识别中...' : '上传并记录'}
        </button>
        <button type="button" className="secondary wide" onClick={refresh}>
          刷新当日汇总与反馈
        </button>
        {error && <p className="error wide">{error}</p>}
      </form>

      <div className="stack">
        <section className="card">
          <div className="sectionTitle">
            <h2>本次识别结果</h2>
            <p>来自本地 Qwen2.5-VL 与营养库估算。</p>
          </div>
          {uploadResult ? (
            <div className="resultBox">
              {uploadResult.image_path && <img src={uploadResult.image_path} alt="uploaded food" />}
              <div>
                <p>餐次：{uploadResult.meal_type_label}</p>
                <p>
                  识别食物：<strong>{uploadResult.recognition.food_name}</strong>
                </p>
                <p>置信度：{Math.round((uploadResult.recognition.confidence || 0) * 100)}%</p>
                <p>
                  估算：{uploadResult.estimate.estimated_kcal} kcal · P {uploadResult.estimate.estimated_protein_g}g · C{' '}
                  {uploadResult.estimate.estimated_carbs_g}g · F {uploadResult.estimate.estimated_fat_g}g
                </p>
              </div>
            </div>
          ) : (
            <p className="empty">上传后将在这里展示识别和热量估算结果。</p>
          )}
        </section>

        <section className="card">
          <div className="sectionTitle">
            <h2>当日按餐次汇总</h2>
            <p>基于 memory 中当天的图片饮食记录。</p>
          </div>
          {summary && (
            <div className="macroStrip">
              <div>
                <span>实际热量</span>
                <strong>{summary.actual_calories} kcal</strong>
              </div>
              <div>
                <span>目标热量</span>
                <strong>{summary.target_calories || '-'} kcal</strong>
              </div>
              <div>
                <span>蛋白质</span>
                <strong>{summary.actual_protein_g} g</strong>
              </div>
            </div>
          )}
          <MealTotals totals={summary?.meal_totals} />
        </section>

        <section className="card report">
          <div className="sectionTitle">
            <h2>当日反馈</h2>
            <p>基于餐次记录、目标热量和策略调整模块。</p>
          </div>
          <MarkdownBlock emptyText="暂无反馈">{feedback?.feedback_text}</MarkdownBlock>
        </section>
      </div>
    </section>
  )
}
