// All calls to the backend live in this file.

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/api/health`)
    return response.ok
  } catch {
    return false
  }
}
