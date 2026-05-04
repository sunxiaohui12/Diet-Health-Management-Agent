const API_BASE = import.meta.env.VITE_API_BASE || ''

async function parseResponse(response) {
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.detail || `请求失败：${response.status}`)
  }
  return data
}

export async function fetchProfile(userId) {
  return parseResponse(await fetch(`${API_BASE}/api/users/${encodeURIComponent(userId)}/profile`))
}

export async function runHealth(payload) {
  return parseResponse(
    await fetch(`${API_BASE}/api/health/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export async function uploadFood({ userId, mealType, image, quantity = 1 }) {
  const form = new FormData()
  form.append('user_id', userId)
  form.append('meal_type', mealType)
  form.append('quantity', String(quantity))
  form.append('image', image)
  return parseResponse(
    await fetch(`${API_BASE}/api/food/upload`, {
      method: 'POST',
      body: form,
    }),
  )
}

export async function fetchDailySummary(userId, date) {
  const params = new URLSearchParams({ user_id: userId })
  if (date) params.set('date', date)
  return parseResponse(await fetch(`${API_BASE}/api/daily-summary?${params}`))
}

export async function fetchDailyFeedback(userId, date) {
  const params = new URLSearchParams({ user_id: userId })
  if (date) params.set('date', date)
  return parseResponse(await fetch(`${API_BASE}/api/daily-feedback?${params}`))
}
