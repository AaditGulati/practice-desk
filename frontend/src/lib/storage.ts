const FIRM_KEY = 'pd.active_firm_id'
const CLIENT_KEY = 'pd.active_client_id'

export function getStoredFirmId(): string | null {
  try {
    return localStorage.getItem(FIRM_KEY)
  } catch {
    return null
  }
}

export function getStoredClientId(): string | null {
  try {
    return localStorage.getItem(CLIENT_KEY)
  } catch {
    return null
  }
}

export function setStoredFirmId(id: string | null) {
  try {
    if (id) localStorage.setItem(FIRM_KEY, id)
    else localStorage.removeItem(FIRM_KEY)
  } catch {
    /* ignore */
  }
}

export function setStoredClientId(id: string | null) {
  try {
    if (id) localStorage.setItem(CLIENT_KEY, id)
    else localStorage.removeItem(CLIENT_KEY)
  } catch {
    /* ignore */
  }
}
