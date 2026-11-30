import { useEffect, useState } from 'react'
import { api, formatoFecha, formatoPesos } from '../api.js'
import Campo from '../componentes/Campo.jsx'
import Confirmar from '../componentes/Confirmar.jsx'

// HU-06 abrir caja · HU-09 ingresos, egresos y retiros · HU-10 arqueo y cierre · HU-11 planilla del turno.
// 3.3 confirmar transferencias (RN-06). La contraseña se pide al entrar a la caja y otra vez al cerrarla.
const MEDIOS = { EFECTIVO: 'Efectivo', TRANSFERENCIA: 'Transferencia', DEBITO: 'Débito', CREDITO: 'Crédito', QR: 'QR' }
const TIPOS = { INGRESO: 'Ingreso', EGRESO: 'Gasto', RETIRO: 'Retiro' }

export default function Caja() {
  const [verificada, setVerificada] = useState(undefined)

  useEffect(() => {
    api('/cajas/verificar/').then((r) => setVerificada(r.verificada)).catch(() => setVerificada(false))
  }, [])

  if (verificada === undefined) return <p className="text-secondary">Cargando…</p>
  if (!verificada) return <PedirClave onVerificada={() => setVerificada(true)} />
  return <CajaVerificada onCerrada={() => setVerificada(false)} />
}

function PedirClave({ onVerificada }) {
  const [clave, setClave] = useState('')
  const [error, setError] = useState(null)
  const [enviando, setEnviando] = useState(false)

  async function verificar(e) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    try {
      await api('/cajas/verificar/', { metodo: 'POST', datos: { password: clave } })
      onVerificada()
    } catch (err) {
      // Cinco contraseñas mal: el servidor cierra la sesión y se vuelve al login.
      if (err.status === 401) window.location.reload()
      setError(err)
      setClave('')
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div style={{ maxWidth: 480 }}>
      <p className="text-uppercase small fw-bold text-primary mb-1">3.0 Caja</p>
      <h1 className="fw-bold">Entrar a la caja</h1>
      <p className="text-secondary">La caja maneja dinero: confirmá que sos vos con tu contraseña.</p>
      <form className="ka-tarjeta p-4" onSubmit={verificar}>
        {error && !error.campos?.password && <div className="alert alert-danger py-2">{error.message}</div>}
        <Campo etiqueta="Contraseña" nombre="password" type="password" autoComplete="current-password" autoFocus
          value={clave} onChange={(e) => setClave(e.target.value)} errores={error?.campos} />
        <button className="btn btn-primary" disabled={!clave || enviando}>
          {enviando ? 'Verificando…' : 'Entrar a la caja'}
        </button>
      </form>
    </div>
  )
}

function CajaVerificada({ onCerrada }) {
  const [caja, setCaja] = useState(undefined)
  const [planilla, setPlanilla] = useState(null) // { arqueo, caja } después del cierre
  const [error, setError] = useState(null)
  const [aviso, setAviso] = useState('')

  const cargar = () =>
    api('/cajas/actual/').then(setCaja).catch((e) => (e.status === 404 ? setCaja(null) : setError(e)))
  useEffect(() => {
    cargar()
  }, [])

  if (caja === undefined) return <p className="text-secondary">Cargando…</p>
  if (planilla) return <Planilla datos={planilla} onNueva={onCerrada} />
  if (!caja) return <AbrirCaja onAbierta={setCaja} />

  return (
    <>
      <p className="text-uppercase small fw-bold text-primary mb-1">3.0 Caja</p>
      <h1 className="fw-bold">Caja abierta</h1>
      {aviso && <div className="alert alert-info py-2">{aviso}</div>}
      {error && <div className="alert alert-danger py-2">{error.message}</div>}

      <div className="row g-4">
        <div className="col-lg-6">
          <Resumen caja={caja} />
          <Transferencias onCambio={(p) => {
            setAviso(`Transferencia de ${formatoPesos(p.monto)} (venta N.º ${p.id_venta}) ${p.estado === 'CONFIRMADO' ? 'confirmada' : 'rechazada'}.`)
            cargar()
          }} />
        </div>
        <div className="col-lg-6">
          <Movimiento onListo={(m) => { setAviso(`${TIPOS[m.tipo]} de ${formatoPesos(m.monto)} registrado.`); cargar() }} />
          <Arqueo caja={caja}
            onParcial={(r) => { setAviso(`Arqueo parcial: diferencia ${formatoPesos(r.arqueo.diferencia)}.`); setCaja(r.caja) }}
            onCierre={setPlanilla} />
        </div>
      </div>
    </>
  )
}

function AbrirCaja({ onAbierta }) {
  const [monto, setMonto] = useState('')
  const [error, setError] = useState(null)
  const [enviando, setEnviando] = useState(false)

  async function abrir(e) {
    e.preventDefault()
    setEnviando(true)
    setError(null)
    try {
      onAbierta(await api('/cajas/', { metodo: 'POST', datos: { monto_inicial: monto } }))
    } catch (err) {
      setError(err)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div style={{ maxWidth: 560 }}>
      <p className="text-uppercase small fw-bold text-primary mb-1">3.0 Caja</p>
      <h1 className="fw-bold">Abrir caja</h1>
      <p className="text-secondary">Contá el efectivo con el que empieza el turno y cargalo.</p>
      <form className="ka-tarjeta p-4" onSubmit={abrir}>
        {error && !error.campos?.monto_inicial && <div className="alert alert-danger py-2">{error.message}</div>}
        <Campo etiqueta="Monto inicial ($)" nombre="monto_inicial" type="number" min="0" step="0.01" placeholder="20000"
          autoFocus value={monto} onChange={(e) => setMonto(e.target.value)} errores={error?.campos} />
        <button className="btn btn-primary" disabled={monto === '' || enviando}>
          {enviando ? 'Abriendo…' : 'Abrir caja'}
        </button>
      </form>
    </div>
  )
}

const cobroEfectivo = (r) =>
  r.cobros.filter((c) => c.medio_pago === 'EFECTIVO').reduce((s, c) => s + Number(c.monto), 0)

function Resumen({ caja }) {
  const r = caja.resumen
  return (
    <div className="ka-tarjeta p-4">
      <dl className="row m-0">
        <dt className="col-7">Abierta por</dt>
        <dd className="col-5 text-end">{caja.usuario}</dd>
        <dt className="col-7">Desde</dt>
        <dd className="col-5 text-end">{formatoFecha(caja.fecha_hora_apertura)}</dd>
        <dt className="col-7">Ventas del turno</dt>
        <dd className="col-5 text-end">{r.cantidad_ventas} · {formatoPesos(r.total_vendido)}</dd>
      </dl>
      <hr />
      <h2 className="h6 fw-bold">Efectivo de la caja</h2>
      <dl className="row m-0">
        <dt className="col-7 fw-normal">Monto inicial</dt>
        <dd className="col-5 text-end">{formatoPesos(caja.monto_inicial)}</dd>
        <dt className="col-7 fw-normal">+ Cobros en efectivo</dt>
        <dd className="col-5 text-end">{formatoPesos(cobroEfectivo(r))}</dd>
        <dt className="col-7 fw-normal">+ Ingresos</dt>
        <dd className="col-5 text-end">{formatoPesos(r.ingresos)}</dd>
        <dt className="col-7 fw-normal">− Gastos</dt>
        <dd className="col-5 text-end">{formatoPesos(r.egresos)}</dd>
        <dt className="col-7 fw-normal">− Retiros</dt>
        <dd className="col-5 text-end">{formatoPesos(r.retiros)}</dd>
        <dt className="col-7 border-top pt-2">Efectivo esperado</dt>
        <dd className="col-5 text-end border-top pt-2 fs-5 fw-bold">{formatoPesos(caja.efectivo_esperado)}</dd>
      </dl>
      <hr />
      <h2 className="h6 fw-bold">Otros medios de pago</h2>
      <Cobros resumen={r} sinEfectivo />
      {caja.movimientos.length > 0 && (
        <>
          <hr />
          <h2 className="h6 fw-bold">Movimientos</h2>
          <ul className="list-unstyled small m-0">
            {caja.movimientos.map((m) => (
              <li key={m.id_movimiento_caja} className="d-flex justify-content-between gap-2">
                <span>{TIPOS[m.tipo]} · {m.concepto} <span className="text-secondary">({m.usuario})</span></span>
                <span className="text-nowrap">{m.tipo === 'INGRESO' ? '+' : '−'} {formatoPesos(m.monto)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

function Cobros({ resumen, sinEfectivo }) {
  const filas = resumen.cobros.filter((c) => !(sinEfectivo && c.medio_pago === 'EFECTIVO'))
  if (filas.length === 0) return <p className="small text-secondary m-0">Sin cobros con estos medios.</p>
  return (
    <ul className="list-unstyled small m-0">
      {filas.map((c) => (
        <li key={c.medio_pago + c.estado} className="d-flex justify-content-between">
          <span>
            {MEDIOS[c.medio_pago] ?? c.medio_pago}
            {c.estado !== 'CONFIRMADO' && <span className="badge text-bg-warning ms-2">{c.estado.toLowerCase()}</span>}
          </span>
          <span>{formatoPesos(c.monto)}</span>
        </li>
      ))}
    </ul>
  )
}

function Movimiento({ onListo }) {
  const [form, setForm] = useState({ tipo: 'EGRESO', monto: '', concepto: '' })
  const [error, setError] = useState(null)

  async function guardar(e) {
    e.preventDefault()
    setError(null)
    try {
      onListo(await api('/cajas/movimientos/', { metodo: 'POST', datos: form }))
      setForm({ tipo: form.tipo, monto: '', concepto: '' })
    } catch (err) {
      setError(err)
    }
  }

  const poner = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <form className="ka-tarjeta p-4 mb-4" onSubmit={guardar}>
      <h2 className="h5 fw-bold">Ingreso, gasto o retiro</h2>
      {error && !Object.keys(error.campos).length && <div className="alert alert-danger py-2">{error.message}</div>}
      <div className="row g-2">
        <div className="col-sm-5">
          <Campo etiqueta="Tipo" nombre="tipo" value={form.tipo} onChange={poner('tipo')} errores={error?.campos}>
            <option value="EGRESO">Gasto</option>
            <option value="RETIRO">Retiro de efectivo</option>
            <option value="INGRESO">Ingreso de efectivo</option>
          </Campo>
        </div>
        <div className="col-sm-7">
          <Campo etiqueta="Monto ($)" nombre="monto" type="number" min="0" step="0.01" value={form.monto}
            onChange={poner('monto')} errores={error?.campos} />
        </div>
      </div>
      <Campo etiqueta="Concepto" nombre="concepto" placeholder="Ej.: pago al preventista de bebidas" value={form.concepto}
        onChange={poner('concepto')} errores={error?.campos} />
      <button className="btn btn-outline-primary" disabled={!form.monto}>Registrar</button>
    </form>
  )
}

function Arqueo({ caja, onParcial, onCierre }) {
  const [contado, setContado] = useState('')
  const [error, setError] = useState(null)
  const [confirmando, setConfirmando] = useState(false)
  const [clave, setClave] = useState('')
  const [errorClave, setErrorClave] = useState('')
  const diferencia = contado === '' ? null : Number(contado) - Number(caja.efectivo_esperado)

  async function arquear(tipo) {
    setError(null)
    setErrorClave('')
    const datos = { tipo, efectivo_contado: contado }
    if (tipo === 'CIERRE') datos.password = clave
    try {
      const r = await api('/cajas/arqueos/', { metodo: 'POST', datos })
      setConfirmando(false)
      setContado('')
      setClave('')
      if (tipo === 'CIERRE') onCierre(r)
      else onParcial(r)
    } catch (err) {
      if (tipo === 'CIERRE' && err.campos?.password) {
        setErrorClave(err.campos.password) // la ventana queda abierta para reintentar
        setClave('')
        return
      }
      setConfirmando(false)
      setError(err)
    }
  }
  const cancelarCierre = () => { setConfirmando(false); setClave(''); setErrorClave('') }

  return (
    <div className="ka-tarjeta p-4">
      <h2 className="h5 fw-bold">Arqueo y cierre</h2>
      <p className="small text-secondary">
        Contá el efectivo que hay en la caja. El arqueo parcial es solo un control; el cierre termina el turno.
      </p>
      {error && <div className="alert alert-danger py-2">{error.message}</div>}
      <Campo etiqueta="Efectivo contado ($)" nombre="efectivo_contado" type="number" min="0" step="0.01" value={contado}
        onChange={(e) => setContado(e.target.value)} errores={error?.campos} />
      {diferencia !== null && (
        <p className={'fw-semibold ' + (diferencia === 0 ? 'text-success' : 'text-danger')}>
          {diferencia === 0
            ? 'La caja coincide.'
            : `Diferencia: ${formatoPesos(diferencia)} (${diferencia > 0 ? 'sobrante' : 'faltante'})`}
        </p>
      )}
      <div className="d-flex gap-2 flex-wrap">
        <button className="btn btn-outline-primary" disabled={contado === ''} onClick={() => arquear('PARCIAL')}>
          Arqueo parcial
        </button>
        <button className="btn btn-primary" disabled={contado === ''} onClick={() => setConfirmando(true)}>
          Cerrar caja
        </button>
      </div>
      {caja.arqueos.length > 0 && (
        <ul className="list-unstyled small mt-3 mb-0">
          {caja.arqueos.map((a) => (
            <li key={a.id_arqueo}>
              {formatoFecha(a.fecha_hora)} · arqueo {a.tipo.toLowerCase()} de {a.usuario}: diferencia{' '}
              {formatoPesos(a.diferencia)}
            </li>
          ))}
        </ul>
      )}
      <Confirmar abierto={confirmando} titulo="¿Cerrar la caja?" textoBoton="Sí, cerrar la caja" peligro={false}
        enfocarCancelar={false} onConfirmar={() => arquear('CIERRE')} onCancelar={cancelarCierre}>
        <p className="mb-2">
          Efectivo contado: <strong>{formatoPesos(contado)}</strong> · esperado: {formatoPesos(caja.efectivo_esperado)}.
        </p>
        <p className="text-secondary small">Después del cierre no se pueden registrar más ventas en este turno.</p>
        <Campo etiqueta="Tu contraseña, para confirmar el cierre" nombre="password_cierre" type="password"
          autoComplete="current-password" autoFocus value={clave} onChange={(e) => setClave(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && clave && arquear('CIERRE')}
          errores={errorClave ? { password_cierre: errorClave } : null} />
      </Confirmar>
    </div>
  )
}

function Planilla({ datos, onNueva }) {
  const { arqueo, caja } = datos
  const r = caja.resumen
  const dif = Number(arqueo.diferencia)
  return (
    <div style={{ maxWidth: 640 }}>
      <p className="text-uppercase small fw-bold text-primary mb-1">3.0 Caja</p>
      <h1 className="fw-bold">Planilla de cierre</h1>
      <div className="ka-tarjeta p-4">
        <p className="text-secondary">
          Caja N.º {caja.id_apertura_caja} · abierta {formatoFecha(caja.fecha_hora_apertura)} por {caja.usuario} · cerrada{' '}
          {formatoFecha(arqueo.fecha_hora)} por {arqueo.usuario}
        </p>
        <dl className="row">
          <dt className="col-7">Ventas</dt>
          <dd className="col-5 text-end">{r.cantidad_ventas} · {formatoPesos(r.total_vendido)}</dd>
          <dt className="col-7 fw-normal">Monto inicial</dt>
          <dd className="col-5 text-end">{formatoPesos(caja.monto_inicial)}</dd>
          <dt className="col-7 fw-normal">Ingresos</dt>
          <dd className="col-5 text-end">{formatoPesos(r.ingresos)}</dd>
          <dt className="col-7 fw-normal">Gastos</dt>
          <dd className="col-5 text-end">{formatoPesos(r.egresos)}</dd>
          <dt className="col-7 fw-normal">Retiros</dt>
          <dd className="col-5 text-end">{formatoPesos(r.retiros)}</dd>
          <dt className="col-7 border-top pt-2">Efectivo esperado</dt>
          <dd className="col-5 text-end border-top pt-2">{formatoPesos(arqueo.efectivo_esperado)}</dd>
          <dt className="col-7">Efectivo contado</dt>
          <dd className="col-5 text-end">{formatoPesos(arqueo.efectivo_contado)}</dd>
          <dt className="col-7">Diferencia</dt>
          <dd className={'col-5 text-end fs-5 fw-bold ' + (dif === 0 ? 'text-success' : 'text-danger')}>
            {formatoPesos(dif)}
          </dd>
        </dl>
        <h2 className="h6 fw-bold">Cobros por medio de pago</h2>
        <Cobros resumen={r} />
      </div>
      <div className="d-flex gap-2 mt-3 flex-wrap">
        <button className="btn btn-outline-primary" onClick={() => window.print()}>Imprimir planilla</button>
        <button className="btn btn-primary" onClick={onNueva}>Abrir la caja del próximo turno</button>
      </div>
    </div>
  )
}

function Transferencias({ onCambio }) {
  const [pagos, setPagos] = useState(null)
  const [error, setError] = useState(null)
  const [rechazando, setRechazando] = useState(null)

  const cargar = () => api('/pagos/').then(setPagos).catch(setError)
  useEffect(() => {
    cargar()
  }, [])

  async function resolver(pago, estado) {
    setRechazando(null)
    setError(null)
    try {
      onCambio(await api(`/pagos/${pago.id_pago}/`, { metodo: 'PATCH', datos: { estado } }))
      cargar()
    } catch (err) {
      setError(err)
      cargar()
    }
  }

  if (pagos === null) return null
  const pendientes = pagos.filter((p) => p.estado === 'PENDIENTE')
  const resueltos = pagos.filter((p) => p.estado !== 'PENDIENTE').slice(0, 5)
  return (
    <div className="ka-tarjeta p-4 mt-4">
      <h2 className="h5 fw-bold">
        Transferencias por confirmar
        {pendientes.length > 0 && <span className="badge text-bg-warning ms-2">{pendientes.length}</span>}
      </h2>
      <p className="small text-secondary">
        Revisá en el celular que la plata haya llegado. Confirmada, la transferencia cuenta como cobrada; rechazada, cobrá
        la venta de otra forma.
      </p>
      {error && <div className="alert alert-danger py-2">{error.message}</div>}
      {pendientes.length === 0 ? (
        <p className="small text-success fw-semibold mb-0">No hay transferencias pendientes.</p>
      ) : (
        <ul className="list-unstyled m-0">
          {pendientes.map((p) => (
            <li key={p.id_pago} className="d-flex flex-wrap align-items-center justify-content-between gap-2 py-2 border-top">
              <span>
                <strong>{formatoPesos(p.monto)}</strong> · venta N.º {p.id_venta}
                <span className="d-block small text-secondary">
                  {formatoFecha(p.fecha_hora)} · {p.referencia ? `op. ${p.referencia}` : 'sin referencia'} · vendió {p.vendio}
                </span>
              </span>
              <span className="d-flex gap-2">
                <button className="btn btn-sm btn-primary" onClick={() => resolver(p, 'CONFIRMADO')}>Confirmar</button>
                <button className="btn btn-sm btn-outline-danger" onClick={() => setRechazando(p)}>Rechazar</button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {resueltos.length > 0 && (
        <>
          <h3 className="h6 fw-bold mt-3">Últimas resueltas</h3>
          <ul className="list-unstyled small m-0">
            {resueltos.map((p) => (
              <li key={p.id_pago} className="d-flex justify-content-between gap-2">
                <span>Venta N.º {p.id_venta}{p.referencia && ` · op. ${p.referencia}`}</span>
                <span className="text-nowrap">
                  {formatoPesos(p.monto)}{' '}
                  <span className={'badge ' + (p.estado === 'CONFIRMADO' ? 'text-bg-success' : 'text-bg-danger')}>
                    {p.estado.toLowerCase()}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <Confirmar abierto={!!rechazando} titulo="¿Rechazar la transferencia?" textoBoton="Sí, rechazar"
        onConfirmar={() => resolver(rechazando, 'RECHAZADO')} onCancelar={() => setRechazando(null)}>
        {rechazando && (
          <p className="mb-0">
            La transferencia de <strong>{formatoPesos(rechazando.monto)}</strong> de la venta N.º {rechazando.id_venta} queda
            como no cobrada. Si el cliente paga de otra forma, registralo como ingreso de caja.
          </p>
        )}
      </Confirmar>
    </div>
  )
}
