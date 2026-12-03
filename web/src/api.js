// Cliente HTTP del frontend: timeout, reintentos acotados para GET y X-Request-ID por petición.
const AUTH_URL = import.meta.env.VITE_AUTH_URL ?? ''
const CATALOG_URL = import.meta.env.VITE_CATALOG_URL ?? ''

export class ApiError extends Error {
  constructor(status, codigo, mensaje, extra = {}, requestId = null) {
    super(mensaje)
    this.status = status
    this.codigo = codigo
    this.extra = extra
    this.requestId = requestId
  }
}

// crypto.randomUUID solo existe en contextos seguros (https/localhost); getRandomValues funciona siempre.
export function newId() {
  const b = new Uint8Array(16)
  crypto.getRandomValues(b)
  return Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('')
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const MENSAJES = {
  0: 'No pudimos conectar con la tienda. Revisa tu conexión e inténtalo de nuevo.',
  429: 'Estás haciendo demasiadas solicitudes. Espera unos segundos.',
  502: 'El servicio respondió con un error. Inténtalo de nuevo.',
  503: 'El servicio no está disponible en este momento. Inténtalo en unos segundos.',
  504: 'El servicio tardó demasiado en responder.',
}

async function request(base, path, { method = 'GET', body, token, headers = {}, timeoutMs = 8000, retries } = {}) {
  const maxRetries = retries ?? (method === 'GET' ? 2 : 0)
  const requestId = newId()
  for (let intento = 0; ; intento++) {
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), timeoutMs)
    let res
    try {
      res = await fetch(base + path, {
        method,
        signal: ctrl.signal,
        headers: {
          Accept: 'application/json',
          'X-Request-ID': requestId,
          ...(body ? { 'Content-Type': 'application/json' } : {}),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...headers,
        },
        body: body ? JSON.stringify(body) : undefined,
      })
    } catch (e) {
      clearTimeout(timer)
      if (intento < maxRetries) { await sleep(400 * 2 ** intento); continue }
      const msg = e.name === 'AbortError' ? 'La solicitud tardó demasiado. Inténtalo de nuevo.' : MENSAJES[0]
      throw new ApiError(0, 'sin_conexion', msg, {}, requestId)
    }
    clearTimeout(timer)
    if ([502, 503, 504].includes(res.status) && intento < maxRetries) {
      await sleep(400 * 2 ** intento)
      continue
    }
    let data = null
    try { data = await res.json() } catch { /* respuesta sin JSON */ }
    if (!res.ok) {
      const err = data?.error ?? {}
      const { codigo, mensaje, ...extra } = err
      let texto = mensaje || MENSAJES[res.status] || `Error inesperado (${res.status}).`
      if (res.status === 429 && res.headers.get('Retry-After')) {
        texto += ` (reintenta en ${res.headers.get('Retry-After')} s)`
      }
      throw new ApiError(res.status, codigo || `http_${res.status}`, texto, extra, res.headers.get('X-Request-ID') || requestId)
    }
    return data
  }
}

export const api = {
  login: (email, password) => request(AUTH_URL, '/api/auth/login/', { method: 'POST', body: { email, password } }),
  registro: (nombre, email, password) =>
    request(AUTH_URL, '/api/auth/registro/', { method: 'POST', body: { nombre, email, password } }),
  me: (token) => request(AUTH_URL, '/api/auth/me/', { token }),

  categorias: () => request(CATALOG_URL, '/api/catalog/categorias/'),
  productos: (params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== null))
    return request(CATALOG_URL, `/api/catalog/productos/?${qs}`)
  },
  producto: (slug) => request(CATALOG_URL, `/api/catalog/productos/${encodeURIComponent(slug)}/`),
  crearPedido: (token, items, idempotencyKey) =>
    request(CATALOG_URL, '/api/catalog/pedidos/', {
      method: 'POST', token, body: { items }, headers: { 'Idempotency-Key': idempotencyKey }, timeoutMs: 15000,
    }),
  pedidos: (token) => request(CATALOG_URL, '/api/catalog/pedidos/', { token }),
}

export const soles = new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' })
export const formatPrecio = (v) => soles.format(Number(v))
