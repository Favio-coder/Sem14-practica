import { useEffect, useRef, useState } from 'react'
import { ApiError, formatPrecio } from '../api.js'
import { useAvisar, useCarrito, useSesion } from '../store.jsx'
import { IconoCerrar } from './Iconos.jsx'
import { ImagenProducto, Selector, Stock } from './Producto.jsx'

export function Modal({ titulo, onCerrar, children, ancho = 'normal' }) {
  const ref = useRef(null)
  useEffect(() => {
    const prev = document.activeElement
    ref.current?.focus()
    const onKey = (e) => e.key === 'Escape' && onCerrar()
    document.addEventListener('keydown', onKey)
    document.body.classList.add('sin-scroll')
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.classList.remove('sin-scroll')
      prev?.focus?.()
    }
  }, [onCerrar])
  return (
    <div className="modal-fondo" onMouseDown={(e) => e.target === e.currentTarget && onCerrar()}>
      <div className={`modal modal-${ancho}`} role="dialog" aria-modal="true" aria-label={titulo} tabIndex={-1} ref={ref}>
        <button type="button" className="modal-cerrar" onClick={onCerrar} aria-label="Cerrar"><IconoCerrar /></button>
        {children}
      </div>
    </div>
  )
}

export function ModalAcceso({ onCerrar, motivo, modoInicial = 'login' }) {
  const { login, registro } = useSesion()
  const avisar = useAvisar()
  const [modo, setModo] = useState(modoInicial)
  const [form, setForm] = useState({ nombre: '', email: '', password: '' })
  const [errores, setErrores] = useState({})
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const validar = () => {
    const e = {}
    if (modo === 'registro' && form.nombre.trim().length < 2) e.nombre = 'Ingresa tu nombre.'
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) e.email = 'Ingresa un email válido.'
    if (modo === 'registro' && form.password.length < 8) e.password = 'Mínimo 8 caracteres.'
    if (modo === 'login' && !form.password) e.password = 'Ingresa tu contraseña.'
    setErrores(e)
    return Object.keys(e).length === 0
  }

  const enviar = async (ev) => {
    ev.preventDefault()
    setError('')
    if (!validar()) return
    setEnviando(true)
    try {
      const u = modo === 'login'
        ? await login(form.email.trim(), form.password)
        : await registro(form.nombre.trim(), form.email.trim(), form.password)
      avisar(modo === 'login' ? `¡Hola de nuevo, ${u.nombre.split(' ')[0]}!` : `¡Bienvenido/a, ${u.nombre.split(' ')[0]}! Tu cuenta fue creada.`)
      onCerrar(true)
    } catch (e) {
      if (e instanceof ApiError && e.extra?.campos) setErrores(e.extra.campos)
      setError(e.message)
    } finally {
      setEnviando(false)
    }
  }

  const cambiar = (m) => { setModo(m); setErrores({}); setError('') }

  return (
    <Modal titulo={modo === 'login' ? 'Iniciar sesión' : 'Crear cuenta'} onCerrar={() => onCerrar(false)} ancho="angosto">
      <div className="acceso">
        <h2>{modo === 'login' ? 'Inicia sesión' : 'Crea tu cuenta'}</h2>
        {motivo && <p className="acceso-motivo">{motivo}</p>}
        <div className="pestanas" role="tablist">
          <button type="button" role="tab" aria-selected={modo === 'login'} onClick={() => cambiar('login')}>Ingresar</button>
          <button type="button" role="tab" aria-selected={modo === 'registro'} onClick={() => cambiar('registro')}>Registrarme</button>
        </div>
        <form onSubmit={enviar} noValidate>
          {modo === 'registro' && (
            <label className="campo">
              <span>Nombre completo</span>
              <input value={form.nombre} onChange={set('nombre')} autoComplete="name" placeholder="Ej.: Ana Quispe" aria-invalid={!!errores.nombre} />
              {errores.nombre && <small className="campo-error">{errores.nombre}</small>}
            </label>
          )}
          <label className="campo">
            <span>Email</span>
            <input type="email" value={form.email} onChange={set('email')} autoComplete="email" placeholder="tucorreo@ejemplo.com" aria-invalid={!!errores.email} />
            {errores.email && <small className="campo-error">{errores.email}</small>}
          </label>
          <label className="campo">
            <span>Contraseña</span>
            <input type="password" value={form.password} onChange={set('password')}
              autoComplete={modo === 'login' ? 'current-password' : 'new-password'}
              placeholder={modo === 'registro' ? 'Mínimo 8 caracteres' : '••••••••'} aria-invalid={!!errores.password} />
            {errores.password && <small className="campo-error">{errores.password}</small>}
          </label>
          {error && <div className="alerta alerta-error" role="alert">{error}</div>}
          <button className="boton boton-primario boton-bloque boton-grande" disabled={enviando}>
            {enviando ? <span className="girando" aria-hidden="true" /> : null}
            {enviando ? 'Procesando…' : modo === 'login' ? 'Ingresar' : 'Crear cuenta'}
          </button>
        </form>
        <p className="acceso-nota">Tu sesión usa un token JWT firmado por el servicio de autenticación.</p>
      </div>
    </Modal>
  )
}

export function ModalProducto({ producto: p, onCerrar }) {
  const { items, agregar } = useCarrito()
  const avisar = useAvisar()
  const enCarrito = items.find((i) => i.id === p.id)?.cantidad ?? 0
  const max = Math.max(0, Math.min(p.stock, 50) - enCarrito)
  const [cantidad, setCantidad] = useState(max > 0 ? 1 : 0)

  return (
    <Modal titulo={p.nombre} onCerrar={onCerrar} ancho="ancho">
      <div className="detalle">
        <div className="detalle-imagen"><ImagenProducto src={p.imagen} alt={p.nombre} eager /></div>
        <div className="detalle-info">
          <span className="tarjeta-categoria">{p.categoria?.nombre}</span>
          <h2>{p.nombre}</h2>
          <p className="detalle-presentacion">{p.presentacion}</p>
          <div className="tarjeta-precio detalle-precio">
            <strong>{formatPrecio(p.precio)}</strong>
            {p.precio_anterior && <s>{formatPrecio(p.precio_anterior)}</s>}
          </div>
          <Stock stock={p.stock} />
          <p className="detalle-descripcion">{p.descripcion}</p>
          {enCarrito > 0 && <p className="detalle-encarrito">Ya tienes {enCarrito} en tu carrito.</p>}
          <div className="detalle-accion">
            <Selector valor={cantidad} min={max > 0 ? 1 : 0} max={max} onChange={setCantidad} />
            <button type="button" className="boton boton-primario boton-grande" disabled={max === 0 || cantidad === 0}
              onClick={() => { agregar(p, cantidad); avisar(`${cantidad} × ${p.nombre} agregado al carrito`); onCerrar() }}>
              {p.stock <= 0 ? 'Agotado' : max === 0 ? 'Máximo en carrito' : `Agregar · ${formatPrecio(Number(p.precio) * cantidad)}`}
            </button>
          </div>
        </div>
      </div>
    </Modal>
  )
}
