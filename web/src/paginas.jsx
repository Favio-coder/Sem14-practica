import { useCallback, useEffect, useState } from 'react'
import { api, formatPrecio } from './api.js'
import { IconoAlerta, IconoBuscar, IconoCamion, IconoEscudo, IconoHoja, IconoPaquete } from './components/Iconos.jsx'
import { Grilla } from './components/Producto.jsx'
import { navegar, useSesion } from './store.jsx'

// Imagen representativa de cada categoría (archivos locales).
export const IMAGEN_CATEGORIA = {
  'frutas-verduras': '/img/productos/palta-fuerte.webp',
  abarrotes: '/img/productos/arroz-extra.webp',
  'menestras-granos': '/img/productos/quinua-blanca.webp',
  'lacteos-huevos': '/img/productos/huevos-pardos.webp',
  panaderia: '/img/productos/pan-frances.webp',
  bebidas: '/img/productos/cafe-molido.webp',
  'snacks-dulces': '/img/productos/chocolate-bitter.webp',
}

// Hook genérico de carga con estados cargando / error / datos y opción de reintento.
export function useCarga(fn, deps) {
  const [estado, setEstado] = useState({ cargando: true, error: null, datos: null })
  const [intento, setIntento] = useState(0)
  const recargar = useCallback(() => setIntento((n) => n + 1), [])
  useEffect(() => {
    let vivo = true
    setEstado((e) => ({ ...e, cargando: true, error: null }))
    fn().then(
      (datos) => vivo && setEstado({ cargando: false, error: null, datos }),
      (error) => vivo && setEstado({ cargando: false, error, datos: null }),
    )
    return () => { vivo = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, intento])
  // El catálogo se refresca cuando un pedido cambia el stock.
  useEffect(() => {
    window.addEventListener('catalogo:actualizar', recargar)
    return () => window.removeEventListener('catalogo:actualizar', recargar)
  }, [recargar])
  return { ...estado, recargar }
}

export function ErrorCarga({ error, onReintentar }) {
  return (
    <div className="estado estado-error" role="alert">
      <IconoAlerta width={44} height={44} />
      <h3>No pudimos cargar esta sección</h3>
      <p>{error?.message}</p>
      {error?.requestId && <p className="estado-id">ID de solicitud: <code>{error.requestId}</code></p>}
      <button type="button" className="boton boton-primario" onClick={onReintentar}>Reintentar</button>
    </div>
  )
}

export function Buscador({ inicial = '', grande = false, autoFocus = false }) {
  const [q, setQ] = useState(inicial)
  useEffect(() => setQ(inicial), [inicial])
  return (
    <form className={`buscador ${grande ? 'buscador-grande' : ''}`} role="search"
      onSubmit={(e) => { e.preventDefault(); navegar('/catalogo', { q: q.trim() }) }}>
      <IconoBuscar className="buscador-icono" />
      <input type="search" value={q} onChange={(e) => setQ(e.target.value)} maxLength={80} autoFocus={autoFocus}
        placeholder="Busca arroz, palta, leche, café…" aria-label="Buscar productos" />
      <button type="submit" className="boton boton-primario">Buscar</button>
    </form>
  )
}

export function Inicio({ onVer }) {
  const cats = useCarga(() => api.categorias(), [])
  const destacados = useCarga(() => api.productos({ destacado: 1, por_pagina: 10 }), [])
  const ofertas = useCarga(() => api.productos({ ofertas: 1, por_pagina: 4, orden: 'precio_asc' }), [])

  return (
    <>
      <section className="hero">
        <div className="hero-fondo" />
        <div className="contenedor hero-contenido">
          <span className="hero-sello">Abarrotes del barrio, ahora en línea</span>
          <h1>Todo para tu despensa, <span>fresco y a buen precio</span></h1>
          <p>Frutas de chacra, granos andinos, lácteos y pan del día. Arma tu canasta en minutos.</p>
          <Buscador grande />
          <ul className="hero-beneficios">
            <li><IconoHoja /> Productos frescos cada día</li>
            <li><IconoPaquete /> Más de 40 productos</li>
            <li><IconoEscudo /> Sesión segura con JWT</li>
          </ul>
        </div>
      </section>

      <section className="contenedor seccion">
        <div className="seccion-cabecera">
          <h2>Compra por categoría</h2>
          <a href="#/catalogo" className="enlace">Ver todo el catálogo →</a>
        </div>
        {cats.error ? <ErrorCarga error={cats.error} onReintentar={cats.recargar} /> : (
          <div className="categorias">
            {(cats.cargando ? Array.from({ length: 7 }, (_, i) => ({ slug: `esq-${i}` })) : cats.datos.resultados).map((c) => (
              c.nombre ? (
                <a key={c.slug} className="categoria" href={`#/catalogo?categoria=${c.slug}`}>
                  <img src={IMAGEN_CATEGORIA[c.slug] ?? '/img/fallback-producto.svg'} alt="" loading="lazy" />
                  <span className="categoria-nombre">{c.nombre}</span>
                  <span className="categoria-total">{c.total_productos} productos</span>
                </a>
              ) : <div key={c.slug} className="categoria esq" aria-hidden="true" />
            ))}
          </div>
        )}
      </section>

      <section className="contenedor seccion">
        <div className="seccion-cabecera">
          <h2>Destacados de la semana</h2>
          <a href="#/catalogo" className="enlace">Ver más →</a>
        </div>
        {destacados.error ? <ErrorCarga error={destacados.error} onReintentar={destacados.recargar} />
          : <Grilla productos={destacados.datos?.resultados ?? []} cargando={destacados.cargando} onVer={onVer} />}
      </section>

      <section className="contenedor seccion">
        <div className="banner-ofertas">
          <div>
            <span className="hero-sello">Ofertas</span>
            <h2>Precios rebajados esta semana</h2>
            <p>Aprovecha descuentos en productos seleccionados mientras dure el stock.</p>
            <a className="boton boton-claro" href="#/catalogo?ofertas=1">Ver todas las ofertas</a>
          </div>
          <ul className="ofertas-lista">
            {(ofertas.datos?.resultados ?? []).map((p) => (
              <li key={p.id}>
                <button type="button" onClick={() => onVer(p)}>
                  <img src={p.imagen} alt="" loading="lazy" />
                  <span>{p.nombre}</span>
                  <strong>{formatPrecio(p.precio)}</strong>
                  <s>{formatPrecio(p.precio_anterior)}</s>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="contenedor seccion beneficios">
        <div><IconoCamion /><h3>Recojo o despacho (demo)</h3><p>Flujo de pedido de demostración: no se realizan cobros ni envíos reales.</p></div>
        <div><IconoHoja /><h3>Directo del mercado</h3><p>Frutas y verduras seleccionadas cada mañana.</p></div>
        <div><IconoEscudo /><h3>Tus datos protegidos</h3><p>Contraseñas cifradas y sesión con token firmado.</p></div>
      </section>
    </>
  )
}

const ORDENES = [
  ['relevancia', 'Destacados primero'],
  ['precio_asc', 'Precio: menor a mayor'],
  ['precio_desc', 'Precio: mayor a menor'],
  ['nombre', 'Nombre (A-Z)'],
]

export function Catalogo({ params, onVer }) {
  const { q = '', categoria = '', orden = 'relevancia', ofertas = '' } = params
  const pagina = Number(params.pagina) || 1
  const cats = useCarga(() => api.categorias(), [])
  const prods = useCarga(
    () => api.productos({ q, categoria, orden, ofertas, pagina, por_pagina: 12 }),
    [q, categoria, orden, ofertas, pagina],
  )
  const ir = (cambios) => navegar('/catalogo', { q, categoria, orden: orden === 'relevancia' ? '' : orden, ofertas, ...cambios })
  const catActual = cats.datos?.resultados.find((c) => c.slug === categoria)

  return (
    <div className="contenedor catalogo">
      <aside className="filtros" aria-label="Filtros">
        <h2>Categorías</h2>
        <ul>
          <li><button type="button" className={!categoria && !ofertas ? 'activo' : ''} onClick={() => ir({ categoria: '', ofertas: '', pagina: '' })}>Todas</button></li>
          <li><button type="button" className={ofertas ? 'activo' : ''} onClick={() => ir({ ofertas: ofertas ? '' : '1', pagina: '' })}>Ofertas</button></li>
          {(cats.datos?.resultados ?? []).map((c) => (
            <li key={c.slug}>
              <button type="button" className={categoria === c.slug ? 'activo' : ''} onClick={() => ir({ categoria: c.slug, pagina: '' })}>
                {c.nombre} <span>{c.total_productos}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section className="catalogo-principal">
        <div className="catalogo-cabecera">
          <div>
            <h1>{catActual?.nombre ?? (ofertas ? 'Ofertas' : 'Catálogo de abarrotes')}</h1>
            <p className="catalogo-sub">
              {catActual?.descripcion ?? 'Todo lo que necesitas para tu despensa.'}
              {q && <> · Resultados para <strong>“{q}”</strong> <button type="button" className="boton-texto" onClick={() => ir({ q: '', pagina: '' })}>quitar búsqueda</button></>}
            </p>
          </div>
          <label className="orden">
            <span>Ordenar</span>
            <select value={orden} onChange={(e) => ir({ orden: e.target.value, pagina: '' })}>
              {ORDENES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
            </select>
          </label>
        </div>

        <div className="chips" role="list">
          <button type="button" className={`chip ${!categoria ? 'activo' : ''}`} onClick={() => ir({ categoria: '', pagina: '' })}>Todas</button>
          {(cats.datos?.resultados ?? []).map((c) => (
            <button type="button" key={c.slug} className={`chip ${categoria === c.slug ? 'activo' : ''}`} onClick={() => ir({ categoria: c.slug, pagina: '' })}>{c.nombre}</button>
          ))}
        </div>

        {!prods.cargando && prods.datos && <p className="catalogo-total">{prods.datos.total} {prods.datos.total === 1 ? 'producto' : 'productos'}</p>}

        {prods.error ? <ErrorCarga error={prods.error} onReintentar={prods.recargar} />
          : !prods.cargando && prods.datos?.total === 0 ? (
            <div className="estado">
              <IconoBuscar width={44} height={44} />
              <h3>No encontramos productos{q ? ` para “${q}”` : ''}</h3>
              <p>Prueba con otra palabra (por ejemplo “arroz” o “leche”) o revisa otra categoría.</p>
              <button type="button" className="boton boton-secundario" onClick={() => navegar('/catalogo')}>Ver todo el catálogo</button>
            </div>
          ) : (
            <Grilla productos={prods.datos?.resultados ?? []} cargando={prods.cargando} onVer={onVer} esqueletos={12} />
          )}

        {prods.datos?.paginas > 1 && (
          <nav className="paginacion" aria-label="Paginación">
            <button type="button" className="boton boton-secundario" disabled={pagina <= 1} onClick={() => ir({ pagina: pagina - 1 })}>← Anterior</button>
            {Array.from({ length: prods.datos.paginas }, (_, i) => i + 1).map((n) => (
              <button type="button" key={n} className={`pagina ${n === pagina ? 'activo' : ''}`} onClick={() => ir({ pagina: n })} aria-current={n === pagina ? 'page' : undefined}>{n}</button>
            ))}
            <button type="button" className="boton boton-secundario" disabled={pagina >= prods.datos.paginas} onClick={() => ir({ pagina: pagina + 1 })}>Siguiente →</button>
          </nav>
        )}
      </section>
    </div>
  )
}

export function Pedidos({ pedirAcceso }) {
  const { sesion, verificando } = useSesion()
  const token = sesion?.token
  const pedidos = useCarga(() => (token ? api.pedidos(token) : Promise.resolve(null)), [token])

  if (!token) {
    return (
      <div className="contenedor seccion">
        <div className="estado">
          <IconoEscudo width={44} height={44} />
          <h3>Inicia sesión para ver tus pedidos</h3>
          <p>Esta sección está protegida: el catálogo exige un JWT válido.</p>
          <button type="button" className="boton boton-primario" onClick={() => pedirAcceso('Inicia sesión para ver tus pedidos.')}>Iniciar sesión</button>
        </div>
      </div>
    )
  }
  return (
    <div className="contenedor seccion">
      <h1>Mis pedidos</h1>
      <p className="catalogo-sub">Pedidos de demostración de {sesion.usuario?.nombre}. Ninguno generó cobros.</p>
      {pedidos.error ? <ErrorCarga error={pedidos.error} onReintentar={pedidos.recargar} />
        : pedidos.cargando || verificando ? <div className="estado"><span className="girando grande" aria-label="Cargando" /></div>
          : pedidos.datos?.resultados.length === 0 ? (
            <div className="estado">
              <IconoPaquete width={44} height={44} />
              <h3>Aún no tienes pedidos</h3>
              <p>Cuando confirmes un carrito, aparecerá aquí.</p>
              <a className="boton boton-primario" href="#/catalogo">Ir a comprar</a>
            </div>
          ) : (
            <ul className="pedidos">
              {pedidos.datos.resultados.map((p) => (
                <li key={p.numero} className="pedido">
                  <header>
                    <div><strong>{p.numero}</strong><span>{new Date(p.creado).toLocaleString('es-PE')}</span></div>
                    <span className="pastilla pastilla-demo">Demostración</span>
                    <strong className="pedido-total">{formatPrecio(p.total)}</strong>
                  </header>
                  <ul>
                    {p.items.map((i) => <li key={i.producto_id}>{i.cantidad} × {i.nombre} <span>{formatPrecio(i.subtotal)}</span></li>)}
                  </ul>
                </li>
              ))}
            </ul>
          )}
    </div>
  )
}
