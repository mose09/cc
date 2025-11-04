export const API_BASE = (import.meta as any).env.VITE_API_BASE || 'http://localhost:8000'

export async function apiFetch(path: string, init: RequestInit = {}) {
  const key = localStorage.getItem('apiKey') || ''
  const headers = new Headers(init.headers || {})
  if(key) {
    headers.set('X-API-Key', key.trim())
    console.log('Using API Key:', key.trim())
  } else {
    console.warn('No API Key found in localStorage')
  }
  return fetch(`${API_BASE}${path}`, { ...init, headers })
}
