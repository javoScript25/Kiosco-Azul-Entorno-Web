import { useEffect, useRef, useState } from 'react'
import { api, formatoCantidad, formatoFecha, formatoPesos } from '../api.js'
import Confirmar from '../componentes/Confirmar.jsx'

// HU-07 y HU-08: registrar una venta (buscar producto, armar el detalle, cobrar y dar el vuelto).
// La venta se puede suspender (queda en espera, sin cobrar ni descontar stock) y retomar después.
// Venta, pagos y stock se guardan juntos en el servidor (RNF-03).
const redondear = (v) => Math.round(v * 100) / 100
const PAGO_VACIO = { id_medio_pago: '', monto: '', referencia: '' }

export default function Venta() {
  const [caja, setCaja] = useState(undefined)
  const [medios, setMedios] = useState([])
  const [lineas, setLineas] = useState([]) // [{ producto, cantidad }]
  const [pagos, setPagos] = useState([PAGO_VACIO])
  const [busqueda, setBusqueda] = useState('')
  const [resultados, setResultados] = useState(null)
  const [error, setError] = useState(null)
  const [comprobante, setComprobante] = useState(null)
  const [ventasTurno, setVentasTurno] = useState([])
  const [enviando, setEnviando] = useState(false)
  const [cancelando, setCancelando] = useState(false)
  const [idSuspendida, setIdSuspendida] = useState(null) // venta retomada
  const [suspendidas, setSuspendidas] = useState([])
  const [descartando, setDescartando] = useState(null)
  const [aviso, setAviso] = useState('')
  const buscador = useRef(null)

  const cargarVentas = () => {
    api('/ventas/').then(setVentasTurno).catch(() => {})
    api('/ventas/suspendidas/').then(setSuspendidas).catch(() => {})
  }
  useEffect(() => {
    api('/cajas/actual/').then(setCaja).catch((e) => (e.status === 404 ? setCaja(null) : setError(e)))
    api('/medios-pago/').then((m) => {
      setMedios(m)
      const efectivo = m.find((x) => x.nombre === 'EFECTIVO')
      if (efectivo) setPagos([{ ...PAGO_VACIO, id_medio_pago: String(efectivo.id_medio_pago) }])
    })
    cargarVentas()
  }, [])

  const efectivoId = String(medios.find((m) => m.nombre === 'EFECTIVO')?.id_medio_pago ?? '')
  const esEfectivo = (p) => p.id_medio_pago === efectivoId
  const total = redondear(lineas.reduce((s, l) => s + Number(l.cantidad || 0) * Number(l.producto.precio_venta), 0))
  // Con un solo pago y sin monto, se cobra justo el total.
  const montoDe = (p) => (pagos.length === 1 && p.monto === '' ? total : Number(p.monto || 0))
  const noEfectivo = redondear(pagos.filter((p) => !esEfectivo(p)).reduce((s, p) => s + montoDe(p), 0))
  const efectivo = redondear(pagos.filter(esEfectivo).reduce((s, p) => s + montoDe(p), 0))
  const falta = redondear(Math.max(total - noEfectivo - efectivo, 0))
  const vuelto = redondear(Math.max(efectivo - Math.max(total - noEfectivo, 0), 0))

  function agregar(producto) {
    setComprobante(null)
    setResultados(null)
    setBusqueda('')
    setLineas((ls) => {
      const i = ls.findIndex((l) => l.producto.id_producto === producto.id_producto)
      if (i >= 0 && producto.unidad_medida === 'UNIDAD')
        return ls.map((l, j) => (j === i ? { ...l, cantidad: String(Number(l.cantidad) + 1) } : l))
      if (i >= 0) return ls
      return [...ls, { producto, cantidad: '1' }]
    })
    buscador.current?.focus()
  }

  async function buscar(e) {
    e.preventDefault()
    const q = busqueda.trim()
    if (!q) return
    setError(null)
    try {
      agregar(await api(`/productos/codigo/${encodeURIComponent(q)}/`))
      return
    } catch (err) {
      if (err.status !== 404) return setError(err)
    }
    try {
      const r = await api(`/productos/?buscar=${encodeURIComponent(q)}`)
      const lista = r.results ?? r
      if (lista.length === 1) agregar(lista[0])
      else setResultados(lista)
    } catch (err) {
      setError(err)
    }
  }

  const cambiarLinea = (i, cantidad) => setLineas((ls) => ls.map((l, j) => (j === i ? { ...l, cantidad } : l)))
  const quitarLinea = (i) => setLineas((ls) => ls.filter((_, j) => j !== i))
  const cambiarPago = (i, campo, valor) => setPagos((ps) => ps.map((p, j) => (j === i ? { ...p, [campo]: valor } : p)))

  function limpiar() {
    setIdSuspendida(null)
    setLineas([])
    setPagos([{ ...PAGO_VACIO, id_medio_pago: efectivoId }])
    setResultados(null)
    setBusqueda('')
    setCancelando(false)
    buscador.current?.focus()
  }

  async function confirmar() {
    setEnviando(true)
    setError(null)
    try {
      const venta = await api('/ventas/', {
        metodo: 'POST',
        datos: {
          lineas: lineas.map((l) => ({ id_producto: l.producto.id_producto, cantidad: l.cantidad })),
          pagos: pagos.map((p) => ({ id_medio_pago: Number(p.id_medio_pago), monto: montoDe(p), referencia: p.referencia })),
          id_suspendida: idSuspendida,
        },
      })
      setAviso('')
      setComprobante(venta)
      limpiar()
      cargarVentas()
    } catch (err) {
      setError(err)
    } finally {
      setEnviando(false)
    }
  }

  async function suspender() {
    setEnviando(true)
    setError(null)
    try {
      const venta = await api('/ventas/', {
        metodo: 'POST',
        datos: {
          lineas: lineas.map((l) => ({ id_producto: l.producto.id_producto, cantidad: l.cantidad })),
          suspender: true,
          id_suspendida: idSuspendida,
        },
      })
      setComprobante(null)
      setAviso(`Venta N.º ${venta.id_venta} suspendida por ${formatoPesos(venta.total)}. Retomala desde «Ventas en espera».`)
      limpiar()
      cargarVentas()
    } catch (err) {
      setError(err)
    } finally {
      setEnviando(false)
    }
  }

  async function retomar(venta) {
    setError(null)
    try {
      // Se trae cada producto para vender con el precio y el stock de ahora.
      const productos = await Promise.all(venta.detalles.map((d) => api(`/productos/${d.id_producto}/`)))
      setLineas(venta.detalles.map((d, i) => ({ producto: productos[i], cantidad: String(Number(d.cantidad)) })))
      setPagos([{ ...PAGO_VACIO, id_medio_pago: efectivoId }])
      setIdSuspendida(venta.id_venta)
      setComprobante(null)
      setAviso(`Retomaste la venta N.º ${venta.id_venta}. Podés agregar productos, cobrarla o volver a suspenderla.`)
      buscador.current?.focus()
    } catch (err) {
      setError(err)
    }
  }

  async function descartar(venta) {
    setDescartando(null)
    try {
      await api(`/ventas/${venta.id_venta}/`, { metodo: 'PATCH', datos: { estado: 'CANCELADA' } })
      setAviso(`Venta suspendida N.º ${venta.id_venta} cancelada.`)
      if (idSuspendida === venta.id_venta) limpiar()
      cargarVentas()
    } catch (err) {
      setError(err)
    }
  }

  if (caja === undefined) return <p className="text-secondary">Cargando…</p>
  if (caja === null)
    return (
      <div style={{ maxWidth: 560 }}>
        <p className="text-uppercase small fw-bold text-primary mb-1">2.0 Registrar venta</p>
        <h1 className="fw-bold">No hay una caja abierta</h1>
        <p className="text-secondary">Para vender, primero hay que abrir la caja del turno.</p>
        <a className="btn btn-primary" href="#/caja">Ir a abrir la caja</a>
      </div>
    )

  const puedeConfirmar = lineas.length > 0 && falta === 0 && pagos.every((p) => p.id_medio_pago) && !enviando

  return (
    <>
      <p className="text-uppercase small fw-bold text-primary mb-1">2.0 Registrar venta</p>
      <h1 className="fw-bold">{idSuspendida ? `Venta N.º ${idSuspendida} (retomada)` : 'Nueva venta'}</h1>
      {aviso && <div className="alert alert-info py-2">{aviso}</div>}

      {comprobante && (
        <div className="alert alert-success d-flex justify-content-between flex-wrap gap-2" role="status">
          <span>
            <strong>Venta N.º {comprobante.id_venta} registrada</strong> por {formatoPesos(comprobante.total)}.
          </span>
          <span className="fs-5 fw-bold">Vuelto: {formatoPesos(comprobante.vuelto)}</span>
        </div>
      )}
      {error && <div className="alert alert-danger py-2">{error.message}</div>}

      <div className="row g-4">
        <div className="col-lg-7">
          <form className="ka-tarjeta p-3 d-flex gap-2 mb-3" onSubmit={buscar}>
            <input ref={buscador} className="form-control" autoFocus aria-label="Código de barras o nombre"
              placeholder="Leé el código de barras o escribí el nombre y Enter" value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)} />
            <button className="btn btn-outline-primary">Buscar</button>
          </form>

          {resultados && (
            <div className="ka-tarjeta mb-3">
              {resultados.length === 0 ? (
                <p className="p-3 m-0 text-secondary">No encontramos productos con «{busqueda}».</p>
              ) : (
                <ul className="list-group list-group-flush">
                  {resultados.map((p) => (
                    <li key={p.id_producto} className="list-group-item list-group-item-action d-flex justify-content-between"
                      role="button" onClick={() => agregar(p)}>
                      <span>
                        <strong>{p.nombre}</strong> <small className="text-secondary">{p.codigo_barras}</small>
                        <br />
                        <small className="text-secondary">Stock: {formatoCantidad(p.cantidad_actual, p.unidad_medida)}</small>
                      </span>
                      <span className="fw-semibold align-self-center">{formatoPesos(p.precio_venta)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <div className="ka-tarjeta">
            {lineas.length === 0 ? (
              <p className="p-4 m-0 text-secondary">Todavía no hay productos en la venta.</p>
            ) : (
              <div className="table-responsive">
                <table className="table align-middle m-0">
                  <thead>
                    <tr>
                      <th>Producto</th>
                      <th style={{ width: 130 }}>Cantidad</th>
                      <th className="text-end">Precio</th>
                      <th className="text-end">Subtotal</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {lineas.map((l, i) => {
                      const kg = l.producto.unidad_medida === 'KG'
                      return (
                        <tr key={l.producto.id_producto}>
                          <td>
                            {l.producto.nombre}
                            <br />
                            <small className="text-secondary">{l.producto.codigo_barras}</small>
                          </td>
                          <td>
                            <div className="input-group input-group-sm">
                              <input type="number" className="form-control" min={kg ? '0.001' : '1'} step={kg ? '0.001' : '1'}
                                aria-label={'Cantidad de ' + l.producto.nombre} value={l.cantidad}
                                onChange={(e) => cambiarLinea(i, e.target.value)} />
                              <span className="input-group-text">{kg ? 'kg' : 'u.'}</span>
                            </div>
                          </td>
                          <td className="text-end">{formatoPesos(l.producto.precio_venta)}</td>
                          <td className="text-end fw-semibold">
                            {formatoPesos(Number(l.cantidad || 0) * Number(l.producto.precio_venta))}
                          </td>
                          <td className="text-end">
                            <button className="btn btn-sm btn-outline-danger" aria-label={'Quitar ' + l.producto.nombre}
                              onClick={() => quitarLinea(i)}>✕</button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        <div className="col-lg-5">
          <div className="ka-tarjeta p-4">
            <div className="text-secondary">Total</div>
            <div className="ka-dato mb-3">{formatoPesos(total)}</div>

            <h2 className="h6 fw-bold">Cobro</h2>
            {pagos.map((p, i) => (
              <div key={i} className="mb-2">
                <div className="d-flex gap-2">
                  <select className="form-select" aria-label="Medio de pago" value={p.id_medio_pago}
                    onChange={(e) => cambiarPago(i, 'id_medio_pago', e.target.value)}>
                    <option value="">Medio de pago…</option>
                    {medios.map((m) => (
                      <option key={m.id_medio_pago} value={m.id_medio_pago}>{m.descripcion}</option>
                    ))}
                  </select>
                  <input type="number" min="0" step="0.01" className="form-control" style={{ maxWidth: 140 }}
                    aria-label="Monto" placeholder={pagos.length === 1 ? String(total) : 'Monto'} value={p.monto}
                    onChange={(e) => cambiarPago(i, 'monto', e.target.value)} />
                  {pagos.length > 1 && (
                    <button className="btn btn-outline-secondary" aria-label="Quitar pago"
                      onClick={() => setPagos(pagos.filter((_, j) => j !== i))}>✕</button>
                  )}
                </div>
                {medios.find((m) => String(m.id_medio_pago) === p.id_medio_pago)?.nombre === 'TRANSFERENCIA' && (
                  <input className="form-control form-control-sm mt-1" placeholder="N.º de operación (opcional)"
                    value={p.referencia} onChange={(e) => cambiarPago(i, 'referencia', e.target.value)} />
                )}
              </div>
            ))}
            <button className="btn btn-link btn-sm px-0" onClick={() => setPagos([...pagos, { ...PAGO_VACIO }])}>
              + Pagar con otro medio
            </button>

            <dl className="row mt-2 mb-3">
              {falta > 0 && (
                <>
                  <dt className="col-6 text-danger">Falta cobrar</dt>
                  <dd className="col-6 text-end text-danger fw-bold">{formatoPesos(falta)}</dd>
                </>
              )}
              <dt className="col-6">Vuelto</dt>
              <dd className="col-6 text-end fs-4 fw-bold">{formatoPesos(vuelto)}</dd>
            </dl>
            <p className="small text-secondary">El vuelto se da solo sobre el efectivo. Las transferencias quedan pendientes hasta confirmarlas.</p>

            <div className="d-grid gap-2">
              <button className="btn btn-primary btn-lg" disabled={!puedeConfirmar} onClick={confirmar}>
                {enviando ? 'Guardando…' : 'Confirmar venta'}
              </button>
              <div className="d-flex gap-2">
                <button className="btn btn-outline-primary flex-fill" disabled={lineas.length === 0 || enviando} onClick={suspender}>
                  Suspender
                </button>
                <button className="btn btn-outline-danger flex-fill" disabled={lineas.length === 0} onClick={() => setCancelando(true)}>
                  Cancelar venta
                </button>
              </div>
            </div>
          </div>

          {suspendidas.length > 0 && (
            <div className="ka-tarjeta p-4 mt-4">
              <h2 className="h6 fw-bold">
                Ventas en espera <span className="badge text-bg-warning ms-1">{suspendidas.length}</span>
              </h2>
              <ul className="list-unstyled m-0">
                {suspendidas.map((v) => (
                  <li key={v.id_venta} className="d-flex flex-wrap align-items-center justify-content-between gap-2 py-2 border-top">
                    <span>
                      <strong>N.º {v.id_venta}</strong> · {formatoPesos(v.total)}
                      <span className="d-block small text-secondary">
                        {formatoFecha(v.fecha_hora)} · {v.detalles.map((d) => d.producto).join(', ')}
                      </span>
                    </span>
                    <span className="d-flex gap-2">
                      <button className="btn btn-sm btn-primary" disabled={idSuspendida === v.id_venta} onClick={() => retomar(v)}>
                        Retomar
                      </button>
                      <button className="btn btn-sm btn-outline-danger" onClick={() => setDescartando(v)}>Cancelar</button>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>

      <h2 className="h5 mt-4">Ventas de este turno</h2>
      <div className="ka-tarjeta">
        {ventasTurno.length === 0 ? (
          <p className="p-4 m-0 text-secondary">Todavía no hay ventas en esta caja.</p>
        ) : (
          <div className="table-responsive">
            <table className="table m-0">
              <thead>
                <tr><th>N.º</th><th>Hora</th><th>Vendió</th><th>Productos</th><th>Cobro</th><th className="text-end">Total</th></tr>
              </thead>
              <tbody>
                {ventasTurno.map((v) => (
                  <tr key={v.id_venta}>
                    <td>{v.id_venta}</td>
                    <td>{formatoFecha(v.fecha_hora)}</td>
                    <td>{v.usuario}</td>
                    <td>{v.detalles.map((d) => d.producto).join(', ')}</td>
                    <td>{v.pagos.map((p) => p.medio_pago.toLowerCase() + (p.estado === 'PENDIENTE' ? ' (pendiente)' : '')).join(' + ')}</td>
                    <td className="text-end fw-semibold">{formatoPesos(v.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Confirmar abierto={cancelando} titulo="¿Cancelar esta venta?" textoBoton="Sí, cancelar"
        onConfirmar={() => (idSuspendida ? descartar({ id_venta: idSuspendida }) : limpiar())}
        onCancelar={() => setCancelando(false)}>
        <p className="mb-0">
          Se quitan los {lineas.length} productos cargados y el stock no cambia.
          {idSuspendida && ` La venta suspendida N.º ${idSuspendida} queda cancelada.`}
        </p>
      </Confirmar>
      <Confirmar abierto={!!descartando} titulo="¿Cancelar la venta en espera?" textoBoton="Sí, cancelar"
        onConfirmar={() => descartar(descartando)} onCancelar={() => setDescartando(null)}>
        {descartando && (
          <p className="mb-0">
            La venta N.º {descartando.id_venta} por {formatoPesos(descartando.total)} queda cancelada. El stock no cambia.
          </p>
        )}
      </Confirmar>
    </>
  )
}
