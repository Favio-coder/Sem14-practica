import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, ApiError } from './api.js'

// ---------------- Sesión ----------------
// El JWT se guarda en sessionStorage (se borra al cerrar la pestaña). Nunca se imprime en consola.
const SesionCtx = createContext(null)
const KEY_SESION = 'alacena.sesion'

export function SesionProvider({ children }) {
  const [sesion, setSesion] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(KEY_SESION)) } catch { return null }
  })
  const [verificando, setVerificando] = useState(Boolean(sesion))

  const guardar = useCallback((s) => {
    setSesion(s)
    if (s) sessionStorage.setItem(KEY_SESION, JSON.stringify(s))
    else sessionStorage.removeItem(KEY_SESION)
  }, [])

  // Al cargar, se valida el token con auth-service (/me). Si ya no sirve, se cierra la sesión.
  useEffect(() => {
    if (!sesion?.token) return
    let vivo = true
    api.me(sesion.token)
      .then((d) => vivo && guardar({ ...sesion, usuario: d.usuario }))
      .catch((e) => { if (vivo && e instanceof ApiError && e.status === 401) guardar(null) })
      .finally(() => vivo && setVerificando(false))
    return () => { vivo = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const login = useCallback(async (email, password) => {
    const d = await api.login(email, password)
    guardar({ token: d.token, usuario: d.usuario, expira: Date.now() + d.expires_in * 1000 })
    return d.usuario
  }, [guardar])

  const registro = useCallback(async (nombre, email, password) => {
    const d = await api.registro(nombre, email, password)
    guardar({ token: d.token, usuario: d.usuario, expira: Date.now() + d.expires_in * 1000 })
    return d.usuario
  }, [guardar])

  const logout = useCallback(() => guardar(null), [guardar])

  const value = useMemo(() => ({ sesion, verificando, login, registro, logout }),
    [sesion, verificando, login, registro, logout])
  return <SesionCtx.Provider value={value}>{children}</SesionCtx.Provider>
}

export const useSesion = () => useContext(SesionCtx)

// ---------------- Carrito ----------------
const CarritoCtx = createContext(null)
const KEY_CARRITO = 'alacena.carrito'

export function CarritoProvider({ children }) {
  const [items, setItems] = useState(() => {
    try { return JSON.parse(localStorage.getItem(KEY_CARRITO)) ?? [] } catch { return [] }
  })
  const [abierto, setAbierto] = useState(false)

  useEffect(() => { localStorage.setItem(KEY_CARRITO, JSON.stringify(items)) }, [items])

  const agregar = useCallback((p, cantidad = 1) => {
    setItems((prev) => {
      const actual = prev.find((i) => i.id === p.id)
      const max = Math.min(p.stock, 50)
      if (actual) {
        return prev.map((i) => (i.id === p.id ? { ...i, stock: p.stock, cantidad: Math.min(i.cantidad + cantidad, max) } : i))
      }
      return [...prev, {
        id: p.id, slug: p.slug, nombre: p.nombre, precio: p.precio, imagen: p.imagen,
        presentacion: p.presentacion, stock: p.stock, categoria: p.categoria?.slug, cantidad: Math.min(cantidad, max),
      }]
    })
  }, [])

  const cambiarCantidad = useCallback((id, cantidad) => {
    setItems((prev) => prev
      .map((i) => (i.id === id ? { ...i, cantidad: Math.max(0, Math.min(cantidad, i.stock, 50)) } : i))
      .filter((i) => i.cantidad > 0))
  }, [])

  const quitar = useCallback((id) => setItems((prev) => prev.filter((i) => i.id !== id)), [])
  const vaciar = useCallback(() => setItems([]), [])

  const resumen = useMemo(() => {
    const unidades = items.reduce((a, i) => a + i.cantidad, 0)
    const subtotal = items.reduce((a, i) => a + Number(i.precio) * i.cantidad, 0)
    return { unidades, subtotal }
  }, [items])

  const value = useMemo(() => ({ items, abierto, setAbierto, agregar, cambiarCantidad, quitar, vaciar, ...resumen }),
    [items, abierto, agregar, cambiarCantidad, quitar, vaciar, resumen])
  return <CarritoCtx.Provider value={value}>{children}</CarritoCtx.Provider>
}

export const useCarrito = () => useContext(CarritoCtx)

// ---------------- Avisos (toasts) ----------------
const AvisosCtx = createContext(null)

export function AvisosProvider({ children }) {
  const [avisos, setAvisos] = useState([])
  const avisar = useCallback((texto, tipo = 'ok') => {
    const id = Math.random().toString(36).slice(2)
    setAvisos((a) => [...a, { id, texto, tipo }])
    setTimeout(() => setAvisos((a) => a.filter((x) => x.id !== id)), 3500)
  }, [])
  return (
    <AvisosCtx.Provider value={avisar}>
      {children}
      <div className="avisos" role="status" aria-live="polite">
        {avisos.map((a) => <div key={a.id} className={`aviso aviso-${a.tipo}`}>{a.texto}</div>)}
      </div>
    </AvisosCtx.Provider>
  )
}

export const useAvisar = () => useContext(AvisosCtx)

// ---------------- Rutas por hash ----------------
export function useRuta() {
  const leer = () => {
    const raw = window.location.hash.replace(/^#/, '') || '/'
    const [path, qs = ''] = raw.split('?')
    return { path, params: Object.fromEntries(new URLSearchParams(qs)) }
  }
  const [ruta, setRuta] = useState(leer)
  useEffect(() => {
    const on = () => { setRuta(leer()); window.scrollTo({ top: 0, behavior: 'instant' }) }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return ruta
}

export function navegar(path, params = {}) {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== null))
  const s = qs.toString()
  window.location.hash = s ? `${path}?${s}` : path
}
