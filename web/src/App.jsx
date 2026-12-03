import { useEffect, useRef, useState } from 'react'
import Carrito from './components/Carrito.jsx'
import { IconoCanasta, IconoCarrito, IconoUsuario } from './components/Iconos.jsx'
import { ModalAcceso, ModalProducto } from './components/Modales.jsx'
import { Buscador, Catalogo, Inicio, Pedidos } from './paginas.jsx'
import { AvisosProvider, CarritoProvider, SesionProvider, useCarrito, useRuta, useSesion } from './store.jsx'

function Cabecera({ ruta, pedirAcceso }) {
  const { unidades, setAbierto } = useCarrito()
  const { sesion, logout } = useSesion()
  const [menu, setMenu] = useState(false)
  const menuRef = useRef(null)
  useEffect(() => {
    if (!menu) return
    const fuera = (e) => !menuRef.current?.contains(e.target) && setMenu(false)
    document.addEventListener('mousedown', fuera)
    return () => document.removeEventListener('mousedown', fuera)
  }, [menu])

  return (
    <header className="cabecera">
      <div className="franja">Tienda de demostración · Los pedidos no generan cobros reales</div>
      <div className="contenedor cabecera-fila">
        <a href="#/" className="logo" aria-label="La Alacena, inicio">
          <span className="logo-icono"><IconoCanasta width={26} height={26} /></span>
          <span className="logo-texto"><strong>La Alacena</strong><small>abarrotes y más</small></span>
        </a>
        <div className="cabecera-buscador"><Buscador inicial={ruta.path === '/catalogo' ? ruta.params.q ?? '' : ''} /></div>
        <nav className="cabecera-nav" aria-label="Principal">
          <a href="#/" className={ruta.path === '/' ? 'activo' : ''}>Inicio</a>
          <a href="#/catalogo" className={ruta.path === '/catalogo' ? 'activo' : ''}>Catálogo</a>
          <a href="#/pedidos" className={ruta.path === '/pedidos' ? 'activo' : ''}>Mis pedidos</a>
        </nav>
        <div className="cabecera-acciones">
          {sesion ? (
            <div className="usuario" ref={menuRef}>
              <button type="button" className="boton-icono usuario-boton" onClick={() => setMenu((m) => !m)} aria-expanded={menu}>
                <span className="avatar">{sesion.usuario?.nombre?.[0]?.toUpperCase() ?? 'U'}</span>
                <span className="usuario-nombre">Hola, {sesion.usuario?.nombre?.split(' ')[0]}</span>
              </button>
              {menu && (
                <div className="usuario-menu">
                  <p>{sesion.usuario?.email}</p>
                  <a href="#/pedidos" onClick={() => setMenu(false)}>Mis pedidos</a>
                  <button type="button" onClick={() => { logout(); setMenu(false) }}>Cerrar sesión</button>
                </div>
              )}
            </div>
          ) : (
            <button type="button" className="boton-icono acceso-boton" onClick={() => pedirAcceso()}>
              <IconoUsuario /><span>Ingresar</span>
            </button>
          )}
          <button type="button" className="boton-carrito" onClick={() => setAbierto(true)} aria-label={`Abrir carrito, ${unidades} productos`}>
            <IconoCarrito />
            <span className="boton-carrito-texto">Carrito</span>
            {unidades > 0 && <span className="contador">{unidades}</span>}
          </button>
        </div>
      </div>
      <div className="contenedor cabecera-buscador-movil"><Buscador inicial={ruta.path === '/catalogo' ? ruta.params.q ?? '' : ''} /></div>
    </header>
  )
}

function Pie() {
  return (
    <footer className="pie">
      <div className="contenedor pie-fila">
        <div>
          <strong>La Alacena</strong>
          <p>Proyecto académico de microservicios (auth-service + catalog-service + web) desplegado en Kubernetes.</p>
        </div>
        <div>
          <p>Tienda de demostración: no se procesan pagos ni envíos reales.</p>
          <p><a href="/img/CREDITOS.md" target="_blank" rel="noreferrer">Créditos de imágenes (Wikimedia Commons)</a></p>
        </div>
      </div>
    </footer>
  )
}

function Tienda() {
  const ruta = useRuta()
  const [productoVisto, setProductoVisto] = useState(null)
  const [acceso, setAcceso] = useState(null) // { motivo, desdeCarrito }
  const { setAbierto } = useCarrito()

  const pedirAcceso = (motivo, { desdeCarrito = false } = {}) => {
    setAcceso({ motivo, desdeCarrito })
    if (desdeCarrito) setAbierto(false)
  }

  let pagina
  if (ruta.path === '/catalogo') pagina = <Catalogo params={ruta.params} onVer={setProductoVisto} />
  else if (ruta.path === '/pedidos') pagina = <Pedidos pedirAcceso={pedirAcceso} />
  else pagina = <Inicio onVer={setProductoVisto} />

  return (
    <>
      <Cabecera ruta={ruta} pedirAcceso={pedirAcceso} />
      <main id="contenido">{pagina}</main>
      <Pie />
      <Carrito pedirAcceso={pedirAcceso} />
      {productoVisto && <ModalProducto producto={productoVisto} onCerrar={() => setProductoVisto(null)} />}
      {acceso && (
        <ModalAcceso motivo={acceso.motivo} onCerrar={(ok) => {
          const { desdeCarrito } = acceso
          setAcceso(null)
          if (ok && desdeCarrito) setAbierto(true)
        }} />
      )}
    </>
  )
}

export default function App() {
  return (
    <AvisosProvider>
      <SesionProvider>
        <CarritoProvider>
          <Tienda />
        </CarritoProvider>
      </SesionProvider>
    </AvisosProvider>
  )
}
