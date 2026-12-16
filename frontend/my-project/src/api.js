const API = 'http://localhost:8000'

export async function api(path, options = {}) {
  const token = localStorage.getItem('token')

  const res = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })

  const data = await res.json().catch(() => null)

  if (!res.ok) {
    let message = 'Something went wrong'
    if (data?.detail) {
      if (typeof data.detail === 'string') {
        message = data.detail
      } else if (Array.isArray(data.detail) && data.detail[0]) {
        message = data.detail[0].msg.replace('Value error, ', '')
      }
    }
    throw new Error(message)
  }

  return data
}