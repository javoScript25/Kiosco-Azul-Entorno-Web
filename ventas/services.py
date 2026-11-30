"""Registro de una venta (HU-07): venta, detalle, pagos y movimientos de stock en una
sola transacción (RNF-03). La pantalla de venta llega en el Sprint 5."""

from decimal import Decimal, ROUND_HALF_UP
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from caja.models import AperturaCaja
from catalogo.models import Producto
from inventario.models import MovimientoStock
from .models import DetalleVenta, MedioPago, Pago, Venta

CENTAVO = Decimal("0.01")


def _caja_para_vender():
    apertura = (
        AperturaCaja.objects.select_for_update()
        .filter(estado=AperturaCaja.Estado.ABIERTA)
        .first()
    )
    if apertura is None:
        raise ValidationError("No hay una caja abierta: abrí la caja antes de vender.")
    return apertura


def _suspendida(id_venta):
    venta = Venta.objects.select_for_update().filter(pk=id_venta).first()
    if venta is None:
        raise ValidationError("La venta suspendida no existe.")
    if venta.estado != Venta.Estado.SUSPENDIDA:
        raise ValidationError(f"La venta N.º {venta.pk} no está suspendida (está {venta.get_estado_display().lower()}).")
    return venta


@transaction.atomic
def suspender_venta(*, usuario, lineas, id_suspendida=None):
    """Deja la venta en espera (SUSPENDIDA) para retomarla después, por ejemplo cuando el
    cliente se olvidó algo. Guarda el detalle pero no cobra ni descuenta stock: eso pasa
    recién al confirmarla. Si se vuelve a suspender una venta retomada, se actualiza la misma.
    """
    apertura = _caja_para_vender()
    if not lineas:
        raise ValidationError("La venta no tiene productos.")
    renglones = []
    for producto, cantidad in lineas:
        cantidad = Decimal(str(cantidad))
        if not producto.activo:
            raise ValidationError(f"{producto.nombre} está dado de baja.")
        if cantidad <= 0:
            raise ValidationError(f"La cantidad de {producto.nombre} tiene que ser mayor que 0.")
        if producto.unidad_medida == Producto.Unidad.UNIDAD and cantidad != cantidad.to_integral_value():
            raise ValidationError(f"{producto.nombre} se vende por unidad: la cantidad tiene que ser entera.")
        renglones.append((producto, cantidad))
    total = sum(((c * p.precio_venta).quantize(CENTAVO, ROUND_HALF_UP) for p, c in renglones), Decimal("0"))
    if id_suspendida:
        venta = _suspendida(id_suspendida)
        venta.detalles.all().delete()
        venta.total, venta.apertura_caja = total, apertura
        venta.save(update_fields=["total", "apertura_caja"])
    else:
        venta = Venta.objects.create(
            usuario=usuario, apertura_caja=apertura, total=total, estado=Venta.Estado.SUSPENDIDA
        )
    for p, cantidad in renglones:
        DetalleVenta.objects.create(
            venta=venta, producto=p, cantidad=cantidad,
            precio_unitario=p.precio_venta, costo_unitario=p.precio_costo,
        )
    return venta


@transaction.atomic
def cancelar_suspendida(*, id_venta):
    """Una venta suspendida que el cliente no se lleva queda CANCELADA (no se borra)."""
    venta = _suspendida(id_venta)
    venta.estado = Venta.Estado.CANCELADA
    venta.save(update_fields=["estado"])
    return venta


@transaction.atomic
def registrar_venta(*, usuario, lineas, pagos, id_suspendida=None):
    """lineas: lista de (producto, cantidad). pagos: lista de (medio_pago, monto, referencia).

    Devuelve (venta, vuelto). Si algo no cumple las reglas no se guarda nada.
    Con id_suspendida se confirma una venta que estaba SUSPENDIDA (se retoma con su número).
    """
    apertura = (
        AperturaCaja.objects.select_for_update()
        .filter(estado=AperturaCaja.Estado.ABIERTA)
        .first()
    )
    if apertura is None:
        raise ValidationError("No hay una caja abierta: abrí la caja antes de vender.")
    if not lineas:
        raise ValidationError("La venta no tiene productos.")

    # Se bloquean los productos en orden para evitar ventas simultáneas sobre el mismo stock.
    ids = sorted({p.pk for p, _ in lineas})
    productos = {p.pk: p for p in Producto.objects.select_for_update().filter(pk__in=ids).order_by("pk")}
    renglones, total = [], Decimal("0")
    for producto, cantidad in lineas:
        p = productos[producto.pk]
        cantidad = Decimal(str(cantidad))
        if not p.activo:
            raise ValidationError(f"{p.nombre} está dado de baja.")
        if cantidad <= 0:
            raise ValidationError(f"La cantidad de {p.nombre} tiene que ser mayor que 0.")
        if p.unidad_medida == Producto.Unidad.UNIDAD and cantidad != cantidad.to_integral_value():
            raise ValidationError(f"{p.nombre} se vende por unidad: la cantidad tiene que ser entera.")
        if cantidad > p.cantidad_actual:
            raise ValidationError(
                f"No hay stock suficiente de {p.nombre} (quedan {p.cantidad_actual})."
            )
        p.cantidad_actual -= cantidad  # reserva dentro de la transacción
        subtotal = (cantidad * p.precio_venta).quantize(CENTAVO, ROUND_HALF_UP)
        total += subtotal
        renglones.append((p, cantidad))

    no_efectivo = sum(
        (Decimal(str(m)) for mp, m, _ in pagos if mp.nombre != MedioPago.Nombre.EFECTIVO),
        Decimal("0"),
    )
    efectivo_entregado = sum(
        (Decimal(str(m)) for mp, m, _ in pagos if mp.nombre == MedioPago.Nombre.EFECTIVO),
        Decimal("0"),
    )
    if any(Decimal(str(m)) <= 0 for _, m, _ in pagos):
        raise ValidationError("Cada pago tiene que ser mayor que 0.")
    if no_efectivo > total:
        raise ValidationError("Los pagos con tarjeta, QR o transferencia superan el total.")
    if no_efectivo + efectivo_entregado < total:
        raise ValidationError(
            f"Los pagos no cubren el total de $ {total}. Falta $ {total - no_efectivo - efectivo_entregado}."
        )

    if id_suspendida:
        venta = _suspendida(id_suspendida)
        venta.detalles.all().delete()  # el detalle definitivo es el que se confirma ahora
        venta.usuario, venta.apertura_caja, venta.total = usuario, apertura, total
        venta.estado, venta.fecha_hora = Venta.Estado.CONFIRMADA, timezone.now()
        venta.save()
    else:
        venta = Venta.objects.create(
            usuario=usuario, apertura_caja=apertura, total=total, estado=Venta.Estado.CONFIRMADA
        )
    for p, cantidad in renglones:
        detalle = DetalleVenta.objects.create(
            venta=venta,
            producto=p,
            cantidad=cantidad,
            precio_unitario=p.precio_venta,
            costo_unitario=p.precio_costo,
        )
        p.save(update_fields=["cantidad_actual", "actualizado"])
        MovimientoStock.objects.create(
            producto=p,
            usuario=usuario,
            tipo=MovimientoStock.Tipo.SALIDA_VENTA,
            motivo=MovimientoStock.Motivo.VENTA,
            cantidad=cantidad,
            detalle_venta=detalle,
        )

    efectivo_aplicado = total - no_efectivo
    for medio, monto, referencia in pagos:
        monto = Decimal(str(monto))
        if medio.nombre == MedioPago.Nombre.EFECTIVO:
            continue
        estado = (
            Pago.Estado.PENDIENTE
            if medio.nombre == MedioPago.Nombre.TRANSFERENCIA
            else Pago.Estado.CONFIRMADO
        )
        Pago.objects.create(
            venta=venta, medio_pago=medio, monto=monto, referencia=referencia or "", estado=estado
        )
    if efectivo_aplicado > 0:
        Pago.objects.create(
            venta=venta,
            medio_pago=MedioPago.objects.get(nombre=MedioPago.Nombre.EFECTIVO),
            monto=efectivo_aplicado,
        )
    vuelto = efectivo_entregado - max(efectivo_aplicado, Decimal("0"))
    return venta, vuelto


@transaction.atomic
def resolver_transferencia(*, id_pago, estado):
    """3.3 Confirmar pago por transferencia (RN-06).

    Solo un pago PENDIENTE puede pasar a CONFIRMADO (se verificó el comprobante) o a
    RECHAZADO (la plata no llegó). Una vez resuelto ya no cambia.
    """
    if estado not in (Pago.Estado.CONFIRMADO, Pago.Estado.RECHAZADO):
        raise ValidationError("El estado tiene que ser CONFIRMADO o RECHAZADO.")
    pago = Pago.objects.select_for_update().select_related("medio_pago", "venta").filter(pk=id_pago).first()
    if pago is None:
        raise ValidationError("El pago no existe.")
    if pago.estado != Pago.Estado.PENDIENTE:
        raise ValidationError(f"Ese pago ya está {pago.get_estado_display().lower()}: no se puede cambiar.")
    pago.estado = estado
    pago.save(update_fields=["estado"])
    return pago
