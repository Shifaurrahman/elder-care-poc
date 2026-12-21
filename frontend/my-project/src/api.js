export const API = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export async function api(path, options = {}) {
  const token = localStorage.getItem('token')
  const isForm = options.body instanceof FormData

  let res
  try {
    res = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        ...(isForm ? {} : { 'Content-Type': 'application/json' }),
        'ngrok-skip-browser-warning': 'true',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    })
  } catch {
    throw new Error("Can't reach the server. Please try again.")
  }

  // Expired or invalid session: clear it and go back to sign-in.
  // The token check stops a wrong-password login from reloading the page.
  if (res.status === 401 && token) {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    window.location.reload()
    throw new Error('Your session has expired. Please sign in again.')
  }

  const data = await res.json().catch(() => null)

  if (!res.ok) {
    let message = 'Something went wrong'
    if (typeof data?.detail === 'string') {
      message = data.detail
    } else if (Array.isArray(data?.detail) && data.detail[0]) {
      message = data.detail[0].msg.replace('Value error, ', '')
    }
    throw new Error(message)
  }

  return data
}