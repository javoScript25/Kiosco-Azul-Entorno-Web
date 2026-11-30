import { useEffect, useRef } from 'react'

// Ventana de confirmación antes de una acción que cambia datos (dar de baja, cerrar la caja...).
// Uso: <Confirmar abierto={…} titulo="…" onConfirmar={…} onCancelar={…}>texto</Confirmar>
export default function Confirmar({ abierto, titulo, textoBoton = 'Confirmar', peligro = true, enfocarCancelar = true, onConfirmar, onCancelar, children }) {
  const cancelar = useRef(null)

  useEffect(() => {
    if (!abierto) return
    if (enfocarCancelar) cancelar.current?.focus()
    const tecla = (e) => e.key === 'Escape' && onCancelar()
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [abierto, onCancelar, enfocarCancelar])

  if (!abierto) return null
  return (
    <>
      <div className="modal d-block" role="dialog" aria-modal="true" aria-labelledby="confirmar-titulo" onClick={onCancelar}>
        <div className="modal-dialog modal-dialog-centered" onClick={(e) => e.stopPropagation()}>
          <div className="modal-content">
            <div className="modal-header">
              <h2 className="modal-title h5" id="confirmar-titulo">{titulo}</h2>
              <button type="button" className="btn-close" aria-label="Cerrar" onClick={onCancelar} />
            </div>
            <div className="modal-body">{children}</div>
            <div className="modal-footer">
              <button type="button" className="btn btn-outline-secondary" ref={cancelar} onClick={onCancelar}>
                Cancelar
              </button>
              <button type="button" className={'btn ' + (peligro ? 'btn-danger' : 'btn-primary')} onClick={onConfirmar}>
                {textoBoton}
              </button>
            </div>
          </div>
        </div>
      </div>
      <div className="modal-backdrop show" />
    </>
  )
}
