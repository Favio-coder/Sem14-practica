import { useEffect, useRef, useState } from 'react'
import { api, ApiError, formatPrecio, newId } from '../api.js'
import { navegar, useAvisar, useCarrito, useSesion } from '../store.jsx'
import { IconoBasura, IconoCanasta, IconoCerrar, IconoCheck } from './Iconos.jsx'
import { ImagenProducto, Selector } from './Producto.jsx'

export default function Carrito({ pedirAcceso }) {
  const { items, abierto, setAbierto, cambiarCantidad, quitar, vaciar, subtotal, unidades } = useCarrito()
  const { sesion, logout } = useSesion()
  const avisar = useAvisar()
  const [estado, setEstado] = useState({ fase: 'carrito' }) // carrito | enviando | exito
  const [error, setError] = useState(null)
  const idemKey = useRef(newId())

  useEffect(() => {
    if (!abierto) return
    const onKey = (e) => e.key === 'Escape' && setAbierto(false)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [abierto, setAbierto])

  // Si cambia el contenido del carrito, es un pedido distinto: nueva clave de idempotencia.
  useEffect(() => { idemKey.current = newId() }, [items])

  const cerrar = () => {
    setAbierto(false)
    if (estado.fase === 'exito') setEstado({ fase: 'carrito' })
    setError(null)
  }

  const confirmar = async () => {
    setError(null)
    if (!sesion?.token) {
      pedirAcceso('Inicia sesión o crea una cuenta para confirmar tu pedido.', { desdeCarrito: true })
      return
    }
    setEstado({ fase: 'enviando' })
    try {
      const pedido = await api.crearPedido(sesion.token, items.map((i) => ({ producto_id: i.id, cantidad: i.cantidad })), idemKey.current)
      vaciar()
      setEstado({ fase: 'exito', pedido })
      window.dispatchEvent(new Event('catalogo:actualizar'))
    } catch (e) {
      setEstado({ fase: 'carrito' })
      if (e instanceof ApiError && e.status === 401) {
        logout()
        pedirAcceso('Tu sesión expiró. Vuelve a iniciar sesión para continuar.', { desdeCarrito: true })
        return
      }
      if (e instanceof ApiError && e.codigo === 'stock_insuficiente') {
        e.extra.productos?.forEach((p) => cambiarCantidad(p.producto_id, p.stock))
        window.dispatchEvent(new Event('catalogo:actualizar'))
        setError(`${e.message} Ajustamos las cantidades al stock disponible.`)
        return
      }
      setError(e.message)
      avisar('No se pudo confirmar el pedido', 'error')
    }
  }

  if (!abierto) return null

  return (
    <div className="panel-fondo" onMouseDown={(e) => e.target === e.currentTarget && cerrar()}>
      <aside className="panel" role="dialog" aria-modal="true" aria-label="Carrito de compras">
        <header className="panel-cabecera">
          <h2><IconoCanasta /> Tu carrito {unidades > 0 && <span className="pastilla">{unidades}</span>}</h2>
          <button type="button" className="boton-icono" onClick={cerrar} aria-label="Cerrar carrito"><IconoCerrar /></button>
        </header>

        {estado.fase === 'exito' ? (
          <div className="panel-exito">
            <div className="exito-icono"><IconoCheck width={40} height={40} /></div>
            <h3>¡Pedido registrado!</h3>
            <p>Número de pedido <strong>{estado.pedido.numero}</strong></p>
            <p className="exito-total">Total: {formatPrecio(estado.pedido.total)}</p>
            <div className="alerta alerta-info">Este es un <strong>pedido de demostración</strong>: no se realizó ningún cobro ni se enviará mercadería.</div>
            <div className="panel-exito-acciones">
              <button type="button" className="boton boton-secundario" onClick={() => { cerrar(); navegar('/pedidos') }}>Ver mis pedidos</button>
              <button type="button" className="boton boton-primario" onClick={() => { cerrar(); navegar('/catalogo') }}>Seguir comprando</button>
            </div>
          </div>
        ) : items.length === 0 ? (
          <div className="vacio">
            <IconoCanasta width={56} height={56} />
            <h3>Tu carrito está vacío</h3>
            <p>Agrega productos del catálogo y aparecerán aquí.</p>
            <button type="button" className="boton boton-primario" onClick={() => { cerrar(); navegar('/catalogo') }}>Ir al catálogo</button>
          </div>
        ) : (
          <>
            <ul className="panel-lista">
              {items.map((i) => (
                <li key={i.id} className="linea">
                  <ImagenProducto src={i.imagen} alt={i.nombre} className="linea-imagen" />
                  <div className="linea-info">
                    <strong>{i.nombre}</strong>
                    <span>{i.presentacion} · {formatPrecio(i.precio)}</span>
                    <Selector compacto valor={i.cantidad} min={1} max={Math.min(i.stock, 50)} onChange={(n) => cambiarCantidad(i.id, n)} />
                  </div>
                  <div className="linea-total">
                    <strong>{formatPrecio(Number(i.precio) * i.cantidad)}</strong>
                    <button type="button" className="boton-icono boton-quitar" onClick={() => quitar(i.id)} aria-label={`Quitar ${i.nombre}`}><IconoBasura width={18} height={18} /></button>
                  </div>
                </li>
              ))}
            </ul>
            <footer className="panel-pie">
              <div className="panel-subtotal"><span>Subtotal ({unidades} {unidades === 1 ? 'producto' : 'productos'})</span><strong>{formatPrecio(subtotal)}</strong></div>
              <p className="panel-nota">Tienda de demostración: al confirmar se registra el pedido y se descuenta stock, <strong>sin pago real</strong>.</p>
              {error && <div className="alerta alerta-error" role="alert">{error}</div>}
              <button type="button" className="boton boton-primario boton-bloque boton-grande" onClick={confirmar} disabled={estado.fase === 'enviando'}>
                {estado.fase === 'enviando' && <span className="girando" aria-hidden="true" />}
                {estado.fase === 'enviando' ? 'Confirmando…' : sesion ? 'Confirmar pedido (demo)' : 'Inicia sesión para confirmar'}
              </button>
              <button type="button" className="boton boton-texto" onClick={vaciar}>Vaciar carrito</button>
            </footer>
          </>
        )}
      </aside>
    </div>
  )
}
