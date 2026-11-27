import { useEffect, useState } from 'react'
import { api, descargarCsv, formatoCantidad, formatoFecha, formatoPesos } from '../api.js'

// 6.0 Generar reportes (solo la Dueña, HU-15): ventas, ganancia, más vendidos, caja y stock de un período.
const MEDIOS = { EFECTIVO: 'Efectivo', TRANSFERENCIA: 'Transferencia', DEBITO: 'Débito', CREDITO: 'Crédito', QR: 'QR' }
const iso = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
const diaCorto = (f) => new Date(f + 'T12:00').toLocaleDateString('es-AR', { weekday: 'short', day: '2-digit', month: '2-digit' })
const num = (v) => Number(v)

function rango(tipo) {
  const hoy = new Date()
  if (tipo === 'hoy') return { desde: iso(hoy), hasta: iso(hoy) }
  if (tipo === 'mes') return { desde: iso(new Date(hoy.getFullYear(), hoy.getMonth(), 1)), hasta: iso(hoy) }
  return { desde: iso(new Date(hoy.getTime() - 6 * 864e5)), hasta: iso(hoy) }
}

export default function Reportes() {
  const [filtro, setFiltro] = useState(rango('semana'))
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    setError('')
    api(`/reportes/?desde=${filtro.desde}&hasta=${filtro.hasta}`).then(setDatos).catch((e) => setError(e.message))
  }, [filtro])

  const periodo = datos ? `${formatoFechaCorta(datos.desde)} al ${formatoFechaCorta(datos.hasta)}` : ''
  const sufijo = datos ? `_${datos.desde}_a_${datos.hasta}` : ''

  return (
    <>
      <p className="text-uppercase small fw-bold text-primary mb-1">6.0 Generar reportes</p>
      <div className="d-flex justify-content-between align-items-end flex-wrap gap-2 mb-3">
        <div>
          <h1 className="fw-bold mb-0">Reportes</h1>
          {datos && <p className="text-secondary m-0">Del {periodo}</p>}
        </div>
        <div className="d-flex align-items-end gap-2 flex-wrap no-imprimir">
          <div>
            <label className="form-label small mb-0" htmlFor="desde">Desde</label>
            <input id="desde" type="date" className="form-control form-control-sm" value={filtro.desde}
              onChange={(e) => setFiltro({ ...filtro, desde: e.target.value })} />
          </div>
          <div>
            <label className="form-label small mb-0" htmlFor="hasta">Hasta</label>
            <input id="hasta" type="date" className="form-control form-control-sm" value={filtro.hasta}
              onChange={(e) => setFiltro({ ...filtro, hasta: e.target.value })} />
          </div>
          <div className="btn-group btn-group-sm">
            <button className="btn btn-outline-primary" onClick={() => setFiltro(rango('hoy'))}>Hoy</button>
            <button className="btn btn-outline-primary" onClick={() => setFiltro(rango('semana'))}>7 días</button>
            <button className="btn btn-outline-primary" onClick={() => setFiltro(rango('mes'))}>Este mes</button>
          </div>
          <button className="btn btn-primary btn-sm" onClick={() => window.print()}>Imprimir / guardar PDF</button>
        </div>
      </div>

      {error && <div className="alert alert-danger py-2">{error}</div>}
      {!datos ? (
        !error && <p className="text-secondary">Cargando…</p>
      ) : (
        <>
          <div className="row g-3 mb-4">
            <Dato titulo="Ventas" valor={datos.resumen.ventas} />
            <Dato titulo="Total vendido" valor={formatoPesos(datos.resumen.total)} />
            <Dato titulo="Ganancia" valor={formatoPesos(datos.resumen.ganancia)} destacado />
            <Dato titulo="Margen sobre ventas" valor={datos.resumen.margen.replace('.', ',') + ' %'} />
          </div>

          <Seccion titulo="Ventas y ganancia por día" vacio={datos.por_dia.length === 0}
            csv={() => descargarCsv('ventas_por_dia' + sufijo, ['Fecha', 'Ventas', 'Total', 'Costo', 'Ganancia'],
              datos.por_dia.map((d) => [d.fecha, d.ventas, num(d.total), num(d.costo), num(d.ganancia)]))}>
            <PorDia filas={datos.por_dia} />
          </Seccion>

          <div className="row g-4">
            <div className="col-lg-7">
              <Seccion titulo="Productos más vendidos" vacio={datos.mas_vendidos.length === 0}
                csv={() => descargarCsv('mas_vendidos' + sufijo, ['Producto', 'Cantidad', 'Unidad', 'Vendido', 'Ganancia'],
                  datos.mas_vendidos.map((p) => [p.producto, num(p.cantidad), p.unidad_medida, num(p.total), num(p.ganancia)]))}>
                <table className="table m-0">
                  <thead><tr><th>#</th><th>Producto</th><th className="text-end">Cantidad</th><th className="text-end">Vendido</th><th className="text-end">Ganancia</th></tr></thead>
                  <tbody>
                    {datos.mas_vendidos.map((p, i) => (
                      <tr key={p.producto}>
                        <td>{i + 1}</td><td>{p.producto}</td>
                        <td className="text-end">{formatoCantidad(p.cantidad, p.unidad_medida)}</td>
                        <td className="text-end">{formatoPesos(p.total)}</td>
                        <td className="text-end">{formatoPesos(p.ganancia)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Seccion>
            </div>
            <div className="col-lg-5">
              <Seccion titulo="Cobros por medio de pago" vacio={datos.por_medio.length === 0}
                csv={() => descargarCsv('cobros_por_medio' + sufijo, ['Medio de pago', 'Monto'],
                  datos.por_medio.map((m) => [MEDIOS[m.medio_pago] ?? m.medio_pago, num(m.monto)]))}>
                <table className="table m-0">
                  <tbody>
                    {datos.por_medio.map((m) => (
                      <tr key={m.medio_pago}>
                        <td>{MEDIOS[m.medio_pago] ?? m.medio_pago}</td>
                        <td className="text-end">{formatoPesos(m.monto)}</td>
                        <td className="text-end text-secondary small" style={{ width: 70 }}>
                          {Math.round((num(m.monto) / num(datos.resumen.total)) * 100)} %
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Seccion>
            </div>
          </div>

          <Seccion titulo="Cierres de caja" vacio={datos.cierres.length === 0}
            csv={() => descargarCsv('cierres_de_caja' + sufijo, ['Fecha y hora', 'Cerró', 'Esperado', 'Contado', 'Diferencia'],
              datos.cierres.map((c) => [formatoFecha(c.fecha_hora), c.usuario, num(c.efectivo_esperado), num(c.efectivo_contado), num(c.diferencia)]))}>
            <table className="table m-0">
              <thead><tr><th>Fecha y hora</th><th>Cerró</th><th className="text-end">Esperado</th><th className="text-end">Contado</th><th className="text-end">Diferencia</th></tr></thead>
              <tbody>
                {datos.cierres.map((c) => (
                  <tr key={c.fecha_hora}>
                    <td>{formatoFecha(c.fecha_hora)}</td><td>{c.usuario}</td>
                    <td className="text-end">{formatoPesos(c.efectivo_esperado)}</td>
                    <td className="text-end">{formatoPesos(c.efectivo_contado)}</td>
                    <td className={'text-end fw-semibold ' + (num(c.diferencia) === 0 ? 'text-success' : 'text-danger')}>
                      {formatoPesos(c.diferencia)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Seccion>

          <Seccion titulo="Stock actual (primero los que hay que reponer)" vacio={datos.stock.length === 0}
            csv={() => descargarCsv('stock', ['Código', 'Producto', 'Categoría', 'Stock', 'Mínimo', 'Unidad', 'Valor a costo', 'Reponer'],
              datos.stock.map((p) => [p.codigo_barras, p.producto, p.categoria, num(p.cantidad_actual), num(p.stock_minimo), p.unidad_medida, num(p.valor), p.alerta ? 'Sí' : 'No']))}>
            <table className="table m-0">
              <thead><tr><th>Código</th><th>Producto</th><th>Categoría</th><th className="text-end">Stock</th><th className="text-end">Mínimo</th><th className="text-end">Valor a costo</th><th></th></tr></thead>
              <tbody>
                {datos.stock.map((p) => (
                  <tr key={p.codigo_barras}>
                    <td>{p.codigo_barras}</td><td>{p.producto}</td><td>{p.categoria}</td>
                    <td className="text-end">{formatoCantidad(p.cantidad_actual, p.unidad_medida)}</td>
                    <td className="text-end">{formatoCantidad(p.stock_minimo, p.unidad_medida)}</td>
                    <td className="text-end">{formatoPesos(p.valor)}</td>
                    <td>{p.alerta && <span className="badge text-bg-warning">Reponer</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Seccion>
        </>
      )}
    </>
  )
}

const formatoFechaCorta = (f) => new Date(f + 'T12:00').toLocaleDateString('es-AR')

function Dato({ titulo, valor, destacado }) {
  return (
    <div className="col-6 col-lg-3">
      <div className={'ka-tarjeta p-3 h-100' + (destacado ? ' border-primary' : '')}>
        <div className="text-secondary small">{titulo}</div>
        <div className="ka-dato fs-3">{valor}</div>
      </div>
    </div>
  )
}

function Seccion({ titulo, csv, vacio, children }) {
  return (
    <section className="mb-4">
      <div className="d-flex justify-content-between align-items-center mb-2">
        <h2 className="h5 m-0">{titulo}</h2>
        {!vacio && (
          <button className="btn btn-sm btn-outline-secondary no-imprimir" onClick={csv}>Descargar para Excel</button>
        )}
      </div>
      <div className="ka-tarjeta">
        {vacio ? <p className="p-4 m-0 text-secondary">No hay datos en este período.</p> : <div className="table-responsive">{children}</div>}
      </div>
    </section>
  )
}

function PorDia({ filas }) {
  const max = Math.max(...filas.map((d) => num(d.total)), 1)
  return (
    <table className="table m-0">
      <thead>
        <tr><th>Día</th><th className="text-end">Ventas</th><th className="text-end">Total</th><th style={{ width: '28%' }}></th>
          <th className="text-end">Costo</th><th className="text-end">Ganancia</th></tr>
      </thead>
      <tbody>
        {filas.map((d) => (
          <tr key={d.fecha}>
            <td className="text-nowrap">{diaCorto(d.fecha)}</td>
            <td className="text-end">{d.ventas}</td>
            <td className="text-end">{formatoPesos(d.total)}</td>
            <td><div className="ka-barrita" style={{ width: (num(d.total) / max) * 100 + '%' }} /></td>
            <td className="text-end text-secondary">{formatoPesos(d.costo)}</td>
            <td className="text-end fw-semibold">{formatoPesos(d.ganancia)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
