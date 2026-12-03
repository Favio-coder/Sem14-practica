import { useState } from 'react'
import { formatPrecio } from '../api.js'
import { useAvisar, useCarrito } from '../store.jsx'
import { IconoMas, IconoMenos } from './Iconos.jsx'

const FALLBACK = '/img/fallback-producto.svg'

// Imagen local del producto; si falla (archivo ausente/corrupto) se muestra un fallback local.
export function ImagenProducto({ src, alt, className = '', eager = false }) {
  const [error, setError] = useState(false)
  return (
    <img
      className={className}
      src={error || !src ? FALLBACK : src}
      alt={alt}
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
      width="800"
      height="600"
      onError={() => setError(true)}
    />
  )
}

export function Stock({ stock }) {
  if (stock <= 0) return <span className="stock stock-agotado">Agotado</span>
  if (stock <= 5) return <span className="stock stock-bajo">¡Últimas {stock} unidades!</span>
  return <span className="stock stock-ok">{stock} en stock</span>
}

export function Selector({ valor, min = 1, max, onChange, compacto = false }) {
  return (
    <div className={`selector ${compacto ? 'selector-compacto' : ''}`} role="group" aria-label="Cantidad">
      <button type="button" onClick={() => onChange(valor - 1)} disabled={valor <= min} aria-label="Quitar uno"><IconoMenos width={16} height={16} /></button>
      <span aria-live="polite">{valor}</span>
      <button type="button" onClick={() => onChange(valor + 1)} disabled={valor >= max} aria-label="Agregar uno"><IconoMas width={16} height={16} /></button>
    </div>
  )
}

export function TarjetaProducto({ producto: p, onVer }) {
  const { items, agregar, cambiarCantidad } = useCarrito()
  const avisar = useAvisar()
  const enCarrito = items.find((i) => i.id === p.id)
  const descuento = p.precio_anterior ? Math.round((1 - Number(p.precio) / Number(p.precio_anterior)) * 100) : 0

  return (
    <article className={`tarjeta ${!p.disponible ? 'tarjeta-agotada' : ''}`}>
      <button type="button" className="tarjeta-imagen" onClick={() => onVer?.(p)} aria-label={`Ver detalle de ${p.nombre}`}>
        <ImagenProducto src={p.imagen} alt={p.nombre} />
        {descuento > 0 && <span className="etiqueta-oferta">-{descuento}%</span>}
        {!p.disponible && <span className="etiqueta-agotado">Agotado</span>}
      </button>
      <div className="tarjeta-cuerpo">
        <span className="tarjeta-categoria">{p.categoria?.nombre}</span>
        <h3 className="tarjeta-nombre">
          <button type="button" onClick={() => onVer?.(p)}>{p.nombre}</button>
        </h3>
        <span className="tarjeta-presentacion">{p.presentacion}</span>
        <div className="tarjeta-precio">
          <strong>{formatPrecio(p.precio)}</strong>
          {p.precio_anterior && <s>{formatPrecio(p.precio_anterior)}</s>}
        </div>
        <Stock stock={p.stock} />
        <div className="tarjeta-accion">
          {enCarrito ? (
            <Selector valor={enCarrito.cantidad} min={0} max={Math.min(p.stock, 50)}
              onChange={(n) => cambiarCantidad(p.id, n)} />
          ) : (
            <button type="button" className="boton boton-primario boton-bloque" disabled={!p.disponible}
              onClick={() => { agregar(p); avisar(`${p.nombre} agregado al carrito`) }}>
              {p.disponible ? 'Agregar' : 'Sin stock'}
            </button>
          )}
        </div>
      </div>
    </article>
  )
}

export function TarjetaEsqueleto() {
  return (
    <div className="tarjeta tarjeta-esqueleto" aria-hidden="true">
      <div className="esq esq-imagen" />
      <div className="tarjeta-cuerpo">
        <div className="esq esq-linea corta" />
        <div className="esq esq-linea" />
        <div className="esq esq-linea media" />
        <div className="esq esq-boton" />
      </div>
    </div>
  )
}

export function Grilla({ productos, cargando, onVer, esqueletos = 8 }) {
  return (
    <div className="grilla" aria-busy={cargando}>
      {cargando
        ? Array.from({ length: esqueletos }, (_, i) => <TarjetaEsqueleto key={i} />)
        : productos.map((p) => <TarjetaProducto key={p.id} producto={p} onVer={onVer} />)}
    </div>
  )
}
