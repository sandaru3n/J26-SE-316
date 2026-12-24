import api from '../../api/api.js'

const PROBE_TIMEOUT_MS = 4000

export const SERVICES = [
  { id: 'c1', label: 'C1 URL & Domain Analyzer' },
  { id: 'c2', label: 'C2 HTML Content & Behavior Analyzer' },
  { id: 'c3', label: 'C3 Social & Visual Analyzer' },
  { id: 'c4', label: 'C4 Code Vulnerability Auditor' },
]

export async function checkGateway() {
  try {
    const { data } = await api.get('/health', { timeout: PROBE_TIMEOUT_MS })
    return { gateway: data?.status === 'ok' ? 'online' : 'offline', database: data?.database_connected ? 'online' : 'offline' }
  } catch {
    return { gateway: 'offline', database: 'unknown' }
  }
}

export async function checkServices() {
  try {
    const { data } = await api.get('/health/services', { timeout: PROBE_TIMEOUT_MS })
    return data?.services || {}
  } catch {
    return Object.fromEntries(SERVICES.map((service) => [service.id, 'offline']))
  }
}
