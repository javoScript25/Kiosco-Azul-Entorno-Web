import { useState } from 'react'
import { api, formatoCantidad, formatoPesos } from '../api.js'

// Buscador de productos para recepción y ajustes: acepta el lector de código de barras o el nombre.
export default function BuscarProducto({ onElegir, etiqueta = 'Producto', mostrarCosto = false }) {
  const [texto, setTexto] = useState('')
  const [resultados, setResultados] = useState(null)
  const [error, setError] = useState('')

  function elegir(p) {
    setTexto('')
    setResultados(null)
    onElegir(p)
  }

  async function buscar(e) {
    e.preventDefault()
    const q = texto.trim()
    if (!q) return
    setError('')
    try {
      return elegir(await api(`/productos/codigo/${encodeURIComponent(q)}/`))
    } catch (err) {
      if (err.status !== 404) return setError(err.message)
    }
    try {
      const r = await api(`/productos/?buscar=${encodeURIComponent(q)}`)
      const lista = r.results ?? r
      if (lista.length === 1) elegir(lista[0])
      else setResultados(lista)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="mb-3">
      <label className="form-label fw-semibold" htmlFor="buscar-producto">{etiqueta}</label>
      <form className="d-flex gap-2" onSubmit={buscar}>
        <input id="buscar-producto" className="form-control" placeholder="Código de barras o nombre, y Enter"
          value={texto} onChange={(e) => setTexto(e.target.value)} />
        <button className="btn btn-outline-primary">Buscar</button>
      </form>
      {error && <div className="text-danger small mt-1">{error}</div>}
      {resultados && (
        <div className="border rounded mt-2 bg-white">
          {resultados.length === 0 ? (
            <p className="p-2 m-0 small text-secondary">No hay productos con «{texto}».</p>
          ) : (
            <ul className="list-group list-group-flush">
              {resultados.map((p) => (
                <li key={p.id_producto} role="button" className="list-group-item list-group-item-action small"
                  onClick={() => elegir(p)}>
                  <strong>{p.nombre}</strong> <span className="text-secondary">{p.codigo_barras}</span>
                  <span className="float-end">
                    Stock {formatoCantidad(p.cantidad_actual, p.unidad_medida)}
                    {mostrarCosto && p.precio_costo && <> · costo {formatoPesos(p.precio_costo)}</>}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
