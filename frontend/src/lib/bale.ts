/**
 * Safe Bale WebApp SDK wrapper.
 * Inspects window.Bale?.WebApp without throwing if the Mini App API is unavailable
 * (e.g. running outside Bale in a regular browser for development).
 */

export function getTenantSlugFromUrl(): string {
  try {
    const search = window.location.search || ''
    const params = new URLSearchParams(search)
    const tenant = params.get('tenant')
    return tenant || 'default'
  } catch {
    return 'default'
  }
}

/**
 * Returns the raw initData string from the Bale WebApp, or null if unavailable.
 */
export function getBaleInitData(): string | null {
  try {
    const webApp = (window as any).Bale?.WebApp
    return webApp?.initData ?? null
  } catch {
    return null
  }
}

/**
 * Initializes the Bale WebApp if present: calls ready() and expand().
 * Safe to call even outside the Mini App environment.
 */
export function initBaleWebApp(): void {
  try {
    const webApp = (window as any).Bale?.WebApp
    if (webApp?.ready) webApp.ready()
    if (webApp?.expand) webApp.expand()
  } catch {
    // silently swallow — running outside Mini App
  }
}

/**
 * Checks whether the app is currently running inside a Bale Mini App.
 */
export function isBaleEnvironment(): boolean {
  try {
    return !!(window?.Bale?.WebApp)
  } catch {
    return false
  }
}
