import { useState } from 'react'
import { fetchProfile, runHealth } from '../api.js'
import MarkdownBlock from './MarkdownBlock.jsx'

const defaults = {
  user_id: '001',
  name: '',
  gender: '女',
  age: 24,
  height_cm: 172,
  weight_kg: 64,
  waist_cm: '',
  hip_cm: '',
  shoulder_cm: '',
  thigh_cm: '',
  calf_cm: '',
  activity_level: '轻活动',
  goal: '减脂',
  target_weight_kg: 58,
  diet_preferences: '高蛋白,偏甜',
  food_restrictions: '香菜,动物肝脏',
  budget_level: '低',
}

function splitList(value) {
  return String(value || '')
    .split(/[,，]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function optionalNumber(value) {
  return value === '' || value === null || value === undefined ? null : Number(value)
}

function buildPayload(form) {
  return {
    user_id: form.user_id,
    name: form.name,
    gender: form.gender,
    age: Number(form.age),
    height_cm: Number(form.height_cm),
    weight_kg: Number(form.weight_kg),
    waist_cm: optionalNumber(form.waist_cm),
    hip_cm: optionalNumber(form.hip_cm),
    shoulder_cm: optionalNumber(form.shoulder_cm),
    thigh_cm: optionalNumber(form.thigh_cm),
    calf_cm: optionalNumber(form.calf_cm),
    activity_level: form.activity_level,
    goal: form.goal,
    target_weight_kg: optionalNumber(form.target_weight_kg),
    diet_preferences: splitList(form.diet_preferences),
    food_restrictions: splitList(form.food_restrictions),
    budget_level: form.budget_level,
  }
}

function metricCard(label, value, hint) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value || '-'}</strong>
      {hint && <small>{hint}</small>}
    </div>
  )
}

export default function HealthPanel({ currentUserId, onUserIdChange, onResult }) {
  const [form, setForm] = useState({ ...defaults, user_id: currentUserId || defaults.user_id })
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  function update(key, value) {
    setForm((prev) => ({ ...prev, [key]: value }))
    if (key === 'user_id') onUserIdChange(value)
  }

  async function loadProfile() {
    setError('')
    try {
      const data = await fetchProfile(form.user_id)
      if (!data.profile) {
        setError('未找到历史画像，可直接填写后生成。')
        return
      }
      const p = data.profile
      setForm({
        ...defaults,
        ...p,
        waist_cm: p.waist_cm ?? '',
        hip_cm: p.hip_cm ?? '',
        shoulder_cm: p.shoulder_cm ?? '',
        thigh_cm: p.thigh_cm ?? '',
        calf_cm: p.calf_cm ?? '',
        target_weight_kg: p.target_weight_kg ?? '',
        diet_preferences: (p.diet_preferences || []).join(','),
        food_restrictions: (p.food_restrictions || []).join(','),
      })
      onUserIdChange(p.user_id)
    } catch (err) {
      setError(err.message)
    }
  }

  async function submit(event) {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      const data = await runHealth({
        profile: buildPayload(form),
        record_weight: true,
      })
      setResult(data)
      onResult(data)
      onUserIdChange(data.user_id)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const health = result?.health_evaluation
  const bodyShape = health?.body_shape || {}
  const weightChange = health?.weight_change

  return (
    <section className="grid two">
      <form className="card formGrid" onSubmit={submit}>
        <div className="sectionTitle">
          <h2>身体健康状况评估</h2>
          <p>输入画像后调用 LangGraph 生成健康评估、报告和饮食建议。</p>
        </div>

        <label>
          用户 ID
          <input value={form.user_id} onChange={(e) => update('user_id', e.target.value)} />
        </label>
        <button type="button" className="secondary" onClick={loadProfile}>
          读取历史画像
        </button>

        <label>
          姓名
          <input value={form.name} onChange={(e) => update('name', e.target.value)} />
        </label>
        <label>
          性别
          <select value={form.gender} onChange={(e) => update('gender', e.target.value)}>
            <option>女</option>
            <option>男</option>
          </select>
        </label>
        <label>
          年龄
          <input type="number" value={form.age} onChange={(e) => update('age', e.target.value)} />
        </label>
        <label>
          身高 cm
          <input type="number" value={form.height_cm} onChange={(e) => update('height_cm', e.target.value)} />
        </label>
        <label>
          当前体重 kg
          <input type="number" step="0.1" value={form.weight_kg} onChange={(e) => update('weight_kg', e.target.value)} />
        </label>
        <label>
          目标体重 kg
          <input type="number" step="0.1" value={form.target_weight_kg} onChange={(e) => update('target_weight_kg', e.target.value)} />
        </label>
        <label>
          活动水平
          <select value={form.activity_level} onChange={(e) => update('activity_level', e.target.value)}>
            <option>久坐</option>
            <option>轻活动</option>
            <option>中等活动</option>
            <option>高活动</option>
            <option>非常高活动</option>
          </select>
        </label>
        <label>
          目标
          <select value={form.goal} onChange={(e) => update('goal', e.target.value)}>
            <option>减脂</option>
            <option>维持</option>
            <option>塑形</option>
          </select>
        </label>
        <label>
          预算
          <select value={form.budget_level} onChange={(e) => update('budget_level', e.target.value)}>
            <option>低</option>
            <option>中</option>
            <option>高</option>
          </select>
        </label>
        <label>
          腰围 cm
          <input type="number" step="0.1" value={form.waist_cm} onChange={(e) => update('waist_cm', e.target.value)} />
        </label>
        <label>
          臀围 cm
          <input type="number" step="0.1" value={form.hip_cm} onChange={(e) => update('hip_cm', e.target.value)} />
        </label>
        <label>
          肩围 cm
          <input type="number" step="0.1" value={form.shoulder_cm} onChange={(e) => update('shoulder_cm', e.target.value)} />
        </label>
        <label className="wide">
          饮食偏好
          <input value={form.diet_preferences} onChange={(e) => update('diet_preferences', e.target.value)} />
        </label>
        <label className="wide">
          饮食限制
          <input value={form.food_restrictions} onChange={(e) => update('food_restrictions', e.target.value)} />
        </label>

        <button className="primary wide" disabled={loading}>
          {loading ? '生成中...' : '生成健康评估与饮食建议'}
        </button>
        {error && <p className="error wide">{error}</p>}
      </form>

      <div className="stack">
        <section className="card">
          <div className="sectionTitle">
            <h2>健康摘要</h2>
            <p>规则计算结果和体型分析。</p>
          </div>
          {health ? (
            <div className="metrics">
              {metricCard('BMI', `${health.bmi?.bmi} ${health.bmi?.category || ''}`, health.bmi?.explanation)}
              {metricCard('BMR', `${health.bmr} kcal`)}
              {metricCard('TDEE', `${health.tdee} kcal`)}
              {metricCard('建议热量', `${health.daily_calorie_target?.calorie_min}-${health.daily_calorie_target?.calorie_max} kcal`)}
              {metricCard('体型', bodyShape.shape_type, bodyShape.shape_reason)}
              {weightChange && metricCard('体重变化', weightChange.summary)}
            </div>
          ) : (
            <p className="empty">生成后将在这里展示健康指标。</p>
          )}
        </section>

        <section className="card report">
          <div className="sectionTitle">
            <h2>健康报告</h2>
            <p>由真实 LLM 基于结构化评估生成。</p>
          </div>
          <MarkdownBlock emptyText="暂无报告">{result?.health_report}</MarkdownBlock>
        </section>
      </div>
    </section>
  )
}
