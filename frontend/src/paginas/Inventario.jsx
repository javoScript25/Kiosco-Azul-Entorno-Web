import { useEffect, useState } from 'react'
import { api, formatoCantidad, formatoFecha, formatoPesos } from '../api.js'
import BuscarProducto from '../componentes/BuscarProducto.jsx'
import Campo from '../componentes/Campo.jsx'

// 4.0 Gestionar inventario (solo la Dueña): HU-11 recepción, HU-12 ajustes, HU-13 movimientos de stock.
const PESTANAS = [
  { id: 'recepcion', texto: 'Recepción de mercadería' },
  { id: 'ajuste', texto: 'Ajuste de stock' },
  { id: 'movimientos', texto: 'Movimientos' },
]

export default function Inventario() {
  const [pestana, setPestana] = useState('recepcion')
  const [alertas, setAlertas] = useState([])
  const [paraRecibir, setParaRecibir] = useState(null)

  const cargarAlertas = () => api('/stock/?solo_alertas=true').then((r) => setAlertas(r.results ?? r)).catch(() => {})
  useEffect(() => {
    cargarAlertas()
  }, [])

  return (
    <>
      <p className="text-uppercase small fw-bold text-primary mb-1">4.0 Gestionar inventario</p>
      <h1 className="fw-bold">Inventario</h1>

      {alertas.length > 0 && (
        <div className="alert alert-warning py-2">
          <strong className="me-2">Para reponer ({alertas.length}):</strong>
          {alertas.map((p) => (
            <button key={p.id_producto} className="btn btn-sm btn-light border me-1 mb-1"
              title="Agregar a la recepción" onClick={async () => {
                setPestana('recepcion')
                setParaRecibir(await api(`/productos/${p.id_producto}/`))
              }}>
              {p.nombre} · {formatoCantidad(p.cantidad_actual, p.unidad_medida)}
            </button>
          ))}
        </div>
      )}

      <ul className="nav nav-tabs ka-pestanas mb-3">
        {PESTANAS.map((p) => (
          <li className="nav-item" key={p.id}>
            <button className={'nav-link' + (pestana === p.id ? ' active' : '')} onClick={() => setPestana(p.id)}>
              {p.texto}
            </button>
          </li>
        ))}
      </ul>

      {pestana === 'recepcion' && <Recepcion agregarInicial={paraRecibir} onListo={cargarAlertas} />}
      {pestana === 'ajuste' && <Ajuste onListo={cargarAlertas} />}
      {pestana === 'movimientos' && <Movimientos />}
    </>
  )
}

function Recepcion({ agregarInicial, onListo }) {
  const [comprobante, setComprobante] = useState('')
  const [observacion, setObservacion] = useState('')
  const [lineas, setLineas] = useState([])
  const [recepciones, setRecepciones] = useState([])
  const [error, setError] = useState(null)
  const [aviso, setAviso] = useState('')

  const cargar = () => api('/inventario/recepciones/').then(setRecepciones).catch(setError)
  useEffect(() => {
    cargar()
  }, [])
  useEffect(() => {
    if (agregarInicial) agregar(agregarInicial)
  }, [agregarInicial])

  function agregar(p) {
    setAviso('')
    setLineas((ls) =>
      ls.some((l) => l.producto.id_producto === p.id_producto)
        ? ls
        : [...ls, { producto: p, cantidad: '', costo_unitario: p.precio_costo ?? '' }],
    )
  }
  const cambiar = (i, campo, valor) => setLineas((ls) => ls.map((l, j) => (j === i ? { ...l, [campo]: valor } : l)))
  const total = lineas.reduce((s, l) => s + Number(l.cantidad || 0) * Number(l.costo_unitario || 0), 0)

  async function guardar() {
    setError(null)
    try {
      const r = await api('/inventario/recepciones/', {
        metodo: 'POST',
        datos: {
          nro_comprobante: comprobante,
          observacion,
          lineas: lineas.map((l) => ({ id_producto: l.producto.id_producto, cantidad: l.cantidad, costo_unitario: l.costo_unitario })),
        },
      })
      setAviso(`Recepción N.º ${r.id_recepcion} registrada: se sumó el stock de ${r.productos} producto(s).`)
      setLineas([])
      setComprobante('')
      setObservacion('')
      cargar()
      onListo()
    } catch (err) {
      setError(err)
    }
  }

  const completa = lineas.length > 0 && lineas.every((l) => Number(l.cantidad) > 0 && l.costo_unitario !== '')
  return (
    <>
      {aviso && <div className="alert alert-success py-2">{aviso}</div>}
      {error && <div className="alert alert-danger py-2">{error.message}</div>}
      <div className="ka-tarjeta p-4 mb-4">
        <p className="small text-secondary">Cargá lo que trajo el preventista, tal como figura en la factura o el remito.</p>
        <div className="row g-3">
          <div className="col-md-4">
            <Campo etiqueta="N.º de factura o remito" nombre="nro_comprobante" placeholder="0001-00012345" maxLength={30}
              value={comprobante} onChange={(e) => setComprobante(e.target.value)} errores={error?.campos} />
          </div>
          <div className="col-md-8">
            <Campo etiqueta="Observación (opcional)" nombre="observacion" placeholder="Ej.: preventista de bebidas"
              value={observacion} onChange={(e) => setObservacion(e.target.value)} errores={error?.campos} />
          </div>
        </div>
        <BuscarProducto etiqueta="Agregar producto" onElegir={agregar} mostrarCosto />
        {lineas.length > 0 && (
          <div className="table-responsive">
            <table className="table align-middle">
              <thead>
                <tr><th>Producto</th><th>Stock actual</th><th style={{ width: 150 }}>Cantidad recibida</th>
                  <th style={{ width: 150 }}>Costo unitario ($)</th><th className="text-end">Subtotal</th><th></th></tr>
              </thead>
              <tbody>
                {lineas.map((l, i) => (
                  <tr key={l.producto.id_producto}>
                    <td>{l.producto.nombre}<br /><small className="text-secondary">{l.producto.codigo_barras}</small></td>
                    <td>{formatoCantidad(l.producto.cantidad_actual, l.producto.unidad_medida)}</td>
                    <td>
                      <input type="number" min="0" step={l.producto.unidad_medida === 'KG' ? '0.001' : '1'}
                        className="form-control form-control-sm" aria-label={'Cantidad de ' + l.producto.nombre}
                        value={l.cantidad} onChange={(e) => cambiar(i, 'cantidad', e.target.value)} />
                    </td>
                    <td>
                      <input type="number" min="0" step="0.01" className="form-control form-control-sm"
                        aria-label={'Costo de ' + l.producto.nombre} value={l.costo_unitario}
                        onChange={(e) => cambiar(i, 'costo_unitario', e.target.value)} />
                    </td>
                    <td className="text-end">{formatoPesos(Number(l.cantidad || 0) * Number(l.costo_unitario || 0))}</td>
                    <td className="text-end">
                      <button className="btn btn-sm btn-outline-danger" aria-label={'Quitar ' + l.producto.nombre}
                        onClick={() => setLineas(lineas.filter((_, j) => j !== i))}>✕</button>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr><th colSpan={4}>Total de la recepción</th><th className="text-end">{formatoPesos(total)}</th><th></th></tr>
              </tfoot>
            </table>
          </div>
        )}
        <button className="btn btn-primary" disabled={!completa} onClick={guardar}>Registrar recepción</button>
      </div>

      <h2 className="h5">Últimas recepciones</h2>
      <div className="ka-tarjeta">
        {recepciones.length === 0 ? (
          <p className="p-4 m-0 text-secondary">Todavía no hay recepciones registradas.</p>
        ) : (
          <div className="table-responsive">
            <table className="table m-0">
              <thead><tr><th>N.º</th><th>Fecha</th><th>Comprobante</th><th>Productos</th><th>Registró</th><th className="text-end">Total</th></tr></thead>
              <tbody>
                {recepciones.map((r) => (
                  <tr key={r.id_recepcion}>
                    <td>{r.id_recepcion}</td>
                    <td>{formatoFecha(r.fecha_hora)}</td>
                    <td>{r.nro_comprobante || '—'}</td>
                    <td>{r.detalles.map((d) => `${d.producto} (${formatoCantidad(d.cantidad, d.unidad_medida)})`).join(', ')}</td>
                    <td>{r.usuario}</td>
                    <td className="text-end">{formatoPesos(r.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}

function Ajuste({ onListo }) {
  const vacio = { tipo: 'AJUSTE_NEGATIVO', motivo: 'ROTURA', cantidad: '', observacion: '' }
  const [producto, setProducto] = useState(null)
  const [form, setForm] = useState(vacio)
  const [error, setError] = useState(null)
  const [aviso, setAviso] = useState('')
  const poner = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  async function guardar(e) {
    e.preventDefault()
    setError(null)
    try {
      const m = await api('/inventario/ajustes/', { metodo: 'POST', datos: { ...form, id_producto: producto.id_producto } })
      setProducto(await api(`/productos/${producto.id_producto}/`))
      setAviso(`Ajuste registrado: ${m.producto} ${m.cantidad > 0 ? '+' : ''}${formatoCantidad(m.cantidad, m.unidad_medida)} (${m.motivo.toLowerCase()}).`)
      setForm(vacio)
      onListo()
    } catch (err) {
      setError(err)
    }
  }

  return (
    <div className="ka-tarjeta p-4" style={{ maxWidth: 720 }}>
      <p className="small text-secondary">
        Para corregir el stock cuando no coincide con lo que hay: roturas, vencimientos, pérdidas, errores de carga o un conteo
        físico. Cada ajuste queda registrado con su motivo y tu usuario.
      </p>
      {aviso && <div className="alert alert-success py-2">{aviso}</div>}
      {error && !Object.keys(error.campos).length && <div className="alert alert-danger py-2">{error.message}</div>}
      <BuscarProducto etiqueta="Producto a ajustar" onElegir={(p) => { setProducto(p); setAviso('') }} />
      {producto && (
        <form onSubmit={guardar}>
          <p className="fs-5">
            <strong>{producto.nombre}</strong> · stock actual {formatoCantidad(producto.cantidad_actual, producto.unidad_medida)}
          </p>
          <div className="row g-2">
            <div className="col-md-4">
              <Campo etiqueta="Tipo" nombre="tipo" value={form.tipo} onChange={poner('tipo')} errores={error?.campos}>
                <option value="AJUSTE_NEGATIVO">Restar stock</option>
                <option value="AJUSTE_POSITIVO">Sumar stock</option>
              </Campo>
            </div>
            <div className="col-md-4">
              <Campo etiqueta="Motivo" nombre="motivo" value={form.motivo} onChange={poner('motivo')} errores={error?.campos}>
                <option value="ROTURA">Rotura</option>
                <option value="VENCIMIENTO">Vencimiento</option>
                <option value="PERDIDA">Pérdida</option>
                <option value="ERROR_CARGA">Error de carga</option>
                <option value="CONTEO_FISICO">Conteo físico</option>
              </Campo>
            </div>
            <div className="col-md-4">
              <Campo etiqueta={'Cantidad (' + (producto.unidad_medida === 'KG' ? 'kg' : 'u.') + ')'} nombre="cantidad"
                type="number" min="0" step={producto.unidad_medida === 'KG' ? '0.001' : '1'} value={form.cantidad}
                onChange={poner('cantidad')} errores={error?.campos} />
            </div>
          </div>
          <Campo etiqueta="Observación (opcional)" nombre="observacion" placeholder="Ej.: se rompieron 2 botellas al acomodar"
            value={form.observacion} onChange={poner('observacion')} errores={error?.campos} />
          <button className="btn btn-primary" disabled={!form.cantidad}>Registrar ajuste</button>
        </form>
      )}
    </div>
  )
}

function Movimientos() {
  const [tipo, setTipo] = useState('')
  const [movimientos, setMovimientos] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api('/inventario/movimientos/' + (tipo ? `?tipo=${tipo}` : '')).then(setMovimientos).catch((e) => setError(e.message))
  }, [tipo])

  return (
    <>
      <div className="d-flex align-items-center gap-2 mb-3">
        <label htmlFor="filtro-tipo" className="fw-semibold">Mostrar</label>
        <select id="filtro-tipo" className="form-select w-auto" value={tipo} onChange={(e) => setTipo(e.target.value)}>
          <option value="">Todos los movimientos</option>
          <option value="ENTRADA">Entradas por recepción</option>
          <option value="SALIDA_VENTA">Salidas por venta</option>
          <option value="AJUSTE_POSITIVO">Ajustes positivos</option>
          <option value="AJUSTE_NEGATIVO">Ajustes negativos</option>
        </select>
        <span className="text-secondary small">Últimos 100</span>
      </div>
      {error && <div className="alert alert-danger py-2">{error}</div>}
      <div className="ka-tarjeta">
        {movimientos === null ? (
          <p className="p-4 m-0 text-secondary">Cargando…</p>
        ) : movimientos.length === 0 ? (
          <p className="p-4 m-0 text-secondary">No hay movimientos.</p>
        ) : (
          <div className="table-responsive">
            <table className="table m-0">
              <thead><tr><th>Fecha</th><th>Producto</th><th>Movimiento</th><th className="text-end">Cantidad</th><th>Origen</th><th>Usuario</th></tr></thead>
              <tbody>
                {movimientos.map((m) => (
                  <tr key={m.id_movimiento_stock}>
                    <td className="text-nowrap">{formatoFecha(m.fecha_hora)}</td>
                    <td>{m.producto}<br /><small className="text-secondary">{m.codigo_barras}</small></td>
                    <td>{m.tipo_texto}<br /><small className="text-secondary">{m.motivo}{m.observacion && ` · ${m.observacion}`}</small></td>
                    <td className={'text-end fw-semibold ' + (Number(m.cantidad) > 0 ? 'text-success' : 'text-danger')}>
                      {Number(m.cantidad) > 0 ? '+' : ''}{formatoCantidad(m.cantidad, m.unidad_medida)}
                    </td>
                    <td>{m.origen}</td>
                    <td>{m.usuario}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}
