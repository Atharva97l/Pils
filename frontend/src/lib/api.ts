const configuredApiUrl = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/$/, '')

export const apiBaseUrl = !configuredApiUrl
  ? '/api'
  : configuredApiUrl.endsWith('/api')
    ? configuredApiUrl
    : `${configuredApiUrl}/api`
