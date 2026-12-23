import type { AnalyzeResponse, DictionaryResponse } from './types'

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8002'
).replace(/\/+$/, '')

export interface AuthUser {
  id: string
  username: string
  role: 'admin' | 'user'
  is_active: boolean
  created_at?: string
  updated_at?: string
}

async function readError(response: Response): Promise<string> {
  try {
    const data = await response.json()
    if (typeof data?.detail === 'string') return data.detail
    if (data?.detail) return JSON.stringify(data.detail)
  } catch {
    /* ignore non-json errors */
  }
  return `Ошибка сервера (${response.status})`
}

export async function login(
  username: string,
  password: string,
): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.detail || 'Не удалось войти')
  }
  return data.user as AuthUser
}

export async function register(
  username: string,
  password: string,
): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/auth/register`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.detail || 'Не удалось зарегистрироваться')
  }
  return data.user as AuthUser
}

export async function listUsers(): Promise<AuthUser[]> {
  const response = await fetch(`${API_BASE_URL}/api/admin/users`, {
    credentials: 'include',
  })
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as AuthUser[]
}

export async function createUser(payload: {
  username: string
  password: string
  role: 'admin' | 'user'
  is_active: boolean
}): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/admin/users`, {
    ...jsonInit('POST', payload),
    credentials: 'include',
  })
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as AuthUser
}

export async function updateUser(
  id: string,
  payload: {
    role?: 'admin' | 'user'
    is_active?: boolean
    password?: string
  },
): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/admin/users/${id}`, {
    ...jsonInit('PATCH', payload),
    credentials: 'include',
  })
  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as AuthUser
}

export async function deleteUser(id: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/admin/users/${id}`, {
    method: 'DELETE',
    credentials: 'include',
  })
  if (!response.ok) throw new Error(await readError(response))
}

export async function currentUser(): Promise<AuthUser> {
  const response = await fetch(`${API_BASE_URL}/api/auth/me`, {
    credentials: 'include',
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.detail || 'Требуется вход')
  }
  return data.user as AuthUser
}

export async function logout(): Promise<void> {
  await fetch(`${API_BASE_URL}/api/auth/logout`, {
    method: 'POST',
    credentials: 'include',
  })
}

export async function analyzeDocument(
  file: File,
  signal?: AbortSignal,
): Promise<AnalyzeResponse> {
  const formData = new FormData()
  formData.append('file', file)

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/documents/analyze`, {
      method: 'POST',
      body: formData,
      credentials: 'include',
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new Error(
      `Не удалось связаться с сервером (${API_BASE_URL}). Проверьте, что бэкенд запущен.`,
    )
  }

  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as AnalyzeResponse
}

async function dictionaryRequest(
  path: string,
  init?: RequestInit,
): Promise<DictionaryResponse> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: 'include',
    })
  } catch {
    throw new Error(
      `Не удалось связаться с сервером (${API_BASE_URL}). Проверьте, что бэкенд запущен.`,
    )
  }

  if (!response.ok) throw new Error(await readError(response))
  return (await response.json()) as DictionaryResponse
}

function jsonInit(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }
}

export function fetchDictionary(): Promise<DictionaryResponse> {
  return dictionaryRequest('/api/v1/dictionary')
}

export function reloadDictionary(): Promise<DictionaryResponse> {
  return dictionaryRequest('/api/v1/dictionary/reload', { method: 'POST' })
}

export function addDictionaryEntry(
  category: string,
  phrase: string,
): Promise<DictionaryResponse> {
  return dictionaryRequest(
    '/api/v1/dictionary/entries',
    jsonInit('POST', { category, phrase }),
  )
}

export function updateDictionaryEntry(
  category: string,
  oldPhrase: string,
  newPhrase: string,
): Promise<DictionaryResponse> {
  return dictionaryRequest(
    '/api/v1/dictionary/entries',
    jsonInit('PUT', { category, old_phrase: oldPhrase, new_phrase: newPhrase }),
  )
}

export function deleteDictionaryEntry(
  category: string,
  phrase: string,
): Promise<DictionaryResponse> {
  const params = new URLSearchParams({ category, phrase })
  return dictionaryRequest(`/api/v1/dictionary/entries?${params.toString()}`, {
    method: 'DELETE',
  })
}

export function replaceDictionary(
  dictionary: Record<string, string[]>,
): Promise<DictionaryResponse> {
  return dictionaryRequest(
    '/api/v1/dictionary',
    jsonInit('PUT', { dictionary }),
  )
}

export async function pingApi(timeoutMs = 4000): Promise<boolean> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${API_BASE_URL}/`, { signal: controller.signal })
    return response.ok
  } catch {
    return false
  } finally {
    clearTimeout(timer)
  }
}
