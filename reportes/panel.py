"""Datos reales para los gráficos de la pantalla de inicio (estilo AdminLTE 4).

- Ventas de los últimos 7 días contra los 7 días anteriores (gráfico de área).
- Los productos más vendidos de la semana, con una mini línea (sparkline) de
  las unidades vendidas por día y el estado de su stock.
"""
from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from . import modelos as m
from .utiles import limites, lista_de_dias

DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
MONTO = ExpressionWrapper(F("cantidad") * F("precio_unitario"), output_field=DecimalField(max_digits=22, decimal_places=5))


def _total_por_dia(desde, hasta):
    ini, fin = limites(desde, hasta)
    filas = (
        m.Venta.objects.filter(estado=m.CONFIRMADA, fecha_hora__gte=ini, fecha_hora__lt=fin)
        .annotate(dia=TruncDate("fecha_hora")).values("dia").annotate(suma=Sum("total"))
    )
    return {f["dia"]: float(f["suma"] or 0) for f in filas}


def _estado_stock(producto):
    if producto.cantidad_actual <= 0:
        return "Sin stock", "danger"
    if producto.cantidad_actual <= producto.stock_minimo:
        return "Reponer", "warning"
    return "Con stock", "success"


def panel_de_inicio(hoy=None, cuantos=6):
    hoy = hoy or timezone.localdate()
    dias = lista_de_dias(hoy - timedelta(days=6), hoy)
    dias_ant = [d - timedelta(days=7) for d in dias]
    esta = _total_por_dia(dias[0], dias[-1])
    pasada = _total_por_dia(dias_ant[0], dias_ant[-1])

    ini, fin = limites(dias[0], dias[-1])
    lineas = m.DetalleVenta.objects.filter(
        venta__estado=m.CONFIRMADA, venta__fecha_hora__gte=ini, venta__fecha_hora__lt=fin
    )
    top = list(
        lineas.values("producto_id").annotate(mm=Sum(MONTO)).order_by("-mm")[:cuantos]
    )
    ids = [f["producto_id"] for f in top]
    productos = {p.pk: p for p in m.Producto.objects.filter(pk__in=ids).select_related("categoria")}
    diario = {}
    for f in (
        lineas.filter(producto_id__in=ids)
        .annotate(dia=TruncDate("venta__fecha_hora")).values("producto_id", "dia").annotate(q=Sum("cantidad"))
    ):
        diario[(f["producto_id"], f["dia"])] = float(f["q"] or 0)

    mas_vendidos = []
    for i, f in enumerate(top):
        p = productos[f["producto_id"]]
        estado, color = _estado_stock(p)
        mas_vendidos.append({
            "id": f"sparkline-{i}",
            "producto": p,
            "monto": f["mm"] or Decimal("0"),
            "estado": estado,
            "color": color,
            "serie": [diario.get((p.pk, d), 0.0) for d in dias],
        })

    return {
        "hay_ventas": bool(esta or pasada),
        "total_semana": Decimal(str(sum(esta.values()))),
        "mas_vendidos": mas_vendidos,
        "grafico": {
            "etiquetas": [f"{DIAS_SEMANA[d.weekday()]} {d:%d/%m}" for d in dias],
            "esta": [esta.get(d, 0.0) for d in dias],
            "pasada": [pasada.get(d, 0.0) for d in dias_ant],
            "sparklines": {v["id"]: v["serie"] for v in mas_vendidos},
        },
    }
