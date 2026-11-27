"""API de los procesos 4.0 Gestionar inventario y 6.0 Generar reportes (solo la Dueña, RN-07)."""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from caja.models import ArqueoCaja
from catalogo.models import Producto
from inventario.models import MovimientoStock, RecepcionMercaderia
from inventario.services import ajustar_stock, registrar_recepcion
from ventas.models import DetalleVenta, Pago, Venta

from .permisos import EsAdministrador

dinero = lambda v: f"{(v or 0):.2f}"
ENTRADAS = (MovimientoStock.Tipo.ENTRADA, MovimientoStock.Tipo.AJUSTE_POSITIVO)


# ================================================================ 4.0 Inventario (HU-11, HU-12, HU-13)
class LineaRecepcion(serializers.Serializer):
    id_producto = serializers.IntegerField()
    cantidad = serializers.DecimalField(max_digits=10, decimal_places=3)
    costo_unitario = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class RecepcionEntrada(serializers.Serializer):
    nro_comprobante = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    observacion = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")
    lineas = LineaRecepcion(many=True, allow_empty=False,
                            error_messages={"empty": "La recepción tiene que tener al menos un producto."})


class AjusteEntrada(serializers.Serializer):
    id_producto = serializers.IntegerField()
    tipo = serializers.ChoiceField(choices=[MovimientoStock.Tipo.AJUSTE_POSITIVO, MovimientoStock.Tipo.AJUSTE_NEGATIVO])
    motivo = serializers.ChoiceField(choices=[
        MovimientoStock.Motivo.PERDIDA, MovimientoStock.Motivo.VENCIMIENTO, MovimientoStock.Motivo.ROTURA,
        MovimientoStock.Motivo.ERROR_CARGA, MovimientoStock.Motivo.CONTEO_FISICO,
    ])
    cantidad = serializers.DecimalField(max_digits=10, decimal_places=3)
    observacion = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


def _movimiento(m):
    if m.detalle_venta_id:
        origen = f"Venta N.º {m.detalle_venta.venta_id}"
    elif m.detalle_recepcion_id:
        r = m.detalle_recepcion.recepcion
        origen = f"Recepción N.º {r.pk}" + (f" (comp. {r.nro_comprobante})" if r.nro_comprobante else "")
    else:
        origen = "Ajuste"
    return {
        "id_movimiento_stock": m.pk,
        "fecha_hora": m.fecha_hora,
        "id_producto": m.producto_id,
        "producto": m.producto.nombre,
        "codigo_barras": m.producto.codigo_barras,
        "unidad_medida": m.producto.unidad_medida,
        "tipo": m.tipo,
        "tipo_texto": m.get_tipo_display(),
        "motivo": m.get_motivo_display(),
        "cantidad": f"{(m.cantidad if m.tipo in ENTRADAS else -m.cantidad):.3f}",
        "usuario": m.usuario.get_full_name() or m.usuario.username,
        "observacion": m.observacion,
        "origen": origen,
    }


class Movimientos(APIView):
    """GET /api/inventario/movimientos/?producto=<id>&tipo=<TIPO>: los últimos 100 movimientos de stock."""

    permission_classes = [EsAdministrador]

    def get(self, request):
        qs = MovimientoStock.objects.select_related(
            "producto", "usuario", "detalle_venta", "detalle_recepcion__recepcion"
        ).order_by("-fecha_hora", "-pk")
        if request.query_params.get("producto"):
            qs = qs.filter(producto_id=request.query_params["producto"])
        if request.query_params.get("tipo"):
            qs = qs.filter(tipo=request.query_params["tipo"])
        return Response([_movimiento(m) for m in qs[:100]])


class Recepciones(APIView):
    """GET /api/inventario/recepciones/: últimas recepciones. POST: registrar una recepción (HU-11)."""

    permission_classes = [EsAdministrador]

    def get(self, request):
        qs = RecepcionMercaderia.objects.select_related("usuario").prefetch_related("detalles__producto")
        return Response([
            {
                "id_recepcion": r.pk,
                "fecha_hora": r.fecha_hora,
                "nro_comprobante": r.nro_comprobante,
                "observacion": r.observacion,
                "usuario": r.usuario.get_full_name() or r.usuario.username,
                "total": dinero(sum(d.cantidad * d.costo_unitario for d in r.detalles.all())),
                "detalles": [
                    {"producto": d.producto.nombre, "unidad_medida": d.producto.unidad_medida,
                     "cantidad": f"{d.cantidad:.3f}", "costo_unitario": dinero(d.costo_unitario)}
                    for d in r.detalles.all()
                ],
            }
            for r in qs.order_by("-fecha_hora", "-pk")[:20]
        ])

    def post(self, request):
        datos = RecepcionEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        productos = Producto.objects.in_bulk([l["id_producto"] for l in d["lineas"]])
        try:
            lineas = [(productos[l["id_producto"]], l["cantidad"], l["costo_unitario"]) for l in d["lineas"]]
        except KeyError:
            raise ValidationError({"no_field_errors": ["Uno de los productos no existe."]})
        r = registrar_recepcion(usuario=request.user, lineas=lineas,
                                nro_comprobante=d["nro_comprobante"], observacion=d["observacion"])
        return Response({"id_recepcion": r.pk, "productos": len(lineas)}, status=status.HTTP_201_CREATED)


class Ajustes(APIView):
    """POST /api/inventario/ajustes/: ajuste de stock con motivo (HU-12)."""

    permission_classes = [EsAdministrador]

    def post(self, request):
        datos = AjusteEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        producto = Producto.objects.filter(pk=d.pop("id_producto")).first()
        if producto is None:
            raise ValidationError({"id_producto": ["Elegí un producto."]})
        m = ajustar_stock(usuario=request.user, producto=producto, **d)
        m = MovimientoStock.objects.select_related("producto", "usuario").get(pk=m.pk)
        return Response(_movimiento(m), status=status.HTTP_201_CREATED)


# ================================================================ 6.0 Reportes (HU-15)
def _fecha(texto, nombre, por_defecto):
    if not texto:
        return por_defecto
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise ValidationError({nombre: ["Fecha inválida (AAAA-MM-DD)."]})


class Reportes(APIView):
    """GET /api/reportes/?desde=AAAA-MM-DD&hasta=AAAA-MM-DD (por defecto, los últimos 7 días).

    Ventas y ganancia por día, cobros por medio de pago, productos más vendidos,
    cierres de caja y stock con alertas. La ganancia usa el costo guardado en cada
    línea de venta, así un cambio de precio posterior no la altera.
    """

    permission_classes = [EsAdministrador]

    def get(self, request):
        hoy = timezone.localdate()
        hasta = _fecha(request.query_params.get("hasta"), "hasta", hoy)
        desde = _fecha(request.query_params.get("desde"), "desde", hasta - timedelta(days=6))
        if desde > hasta:
            raise ValidationError({"desde": ["La fecha «desde» tiene que ser anterior a «hasta»."]})

        ventas = Venta.objects.filter(
            estado=Venta.Estado.CONFIRMADA, fecha_hora__date__gte=desde, fecha_hora__date__lte=hasta
        )
        detalles = DetalleVenta.objects.filter(venta__in=ventas)
        monto = ExpressionWrapper(F("cantidad") * F("precio_unitario"), output_field=DecimalField())
        costo = ExpressionWrapper(F("cantidad") * F("costo_unitario"), output_field=DecimalField())

        costo_por_dia = {
            f["dia"]: f["c"]
            for f in detalles.annotate(dia=TruncDate("venta__fecha_hora")).values("dia").annotate(c=Sum(costo))
        }
        por_dia = []
        for f in ventas.annotate(dia=TruncDate("fecha_hora")).values("dia").annotate(
            n=Count("pk"), total=Sum("total")
        ).order_by("dia"):
            c = costo_por_dia.get(f["dia"]) or Decimal(0)
            por_dia.append({"fecha": f["dia"], "ventas": f["n"], "total": dinero(f["total"]),
                            "costo": dinero(c), "ganancia": dinero(f["total"] - c)})

        tot = ventas.aggregate(n=Count("pk"), total=Sum("total"))
        costo_total = detalles.aggregate(c=Sum(costo))["c"] or Decimal(0)
        total = tot["total"] or Decimal(0)

        por_medio = [
            {"medio_pago": f["medio_pago__nombre"], "monto": dinero(f["m"])}
            for f in Pago.objects.filter(venta__in=ventas).exclude(estado=Pago.Estado.RECHAZADO)
            .values("medio_pago__nombre").annotate(m=Sum("monto")).order_by("-m")
        ]
        mas_vendidos = [
            {"producto": f["producto__nombre"], "unidad_medida": f["producto__unidad_medida"],
             "cantidad": f"{f['cant']:.3f}", "total": dinero(f["monto"]), "ganancia": dinero(f["monto"] - f["costo"])}
            for f in detalles.values("producto__nombre", "producto__unidad_medida")
            .annotate(cant=Sum("cantidad"), monto=Sum(monto), costo=Sum(costo)).order_by("-monto")[:10]
        ]
        cierres = [
            {"fecha_hora": a.fecha_hora, "usuario": a.usuario.get_full_name() or a.usuario.username,
             "efectivo_esperado": dinero(a.efectivo_esperado), "efectivo_contado": dinero(a.efectivo_contado),
             "diferencia": dinero(a.diferencia)}
            for a in ArqueoCaja.objects.filter(
                tipo=ArqueoCaja.Tipo.CIERRE, fecha_hora__date__gte=desde, fecha_hora__date__lte=hasta
            ).select_related("usuario").order_by("-fecha_hora")
        ]
        stock = [
            {"codigo_barras": p.codigo_barras, "producto": p.nombre, "categoria": p.categoria.nombre,
             "unidad_medida": p.unidad_medida, "cantidad_actual": f"{p.cantidad_actual:.3f}",
             "stock_minimo": f"{p.stock_minimo:.3f}", "valor": dinero(p.cantidad_actual * p.precio_costo),
             "alerta": p.cantidad_actual <= p.stock_minimo}
            for p in Producto.objects.filter(activo=True).select_related("categoria").order_by("nombre")
        ]
        stock.sort(key=lambda p: not p["alerta"])
        return Response({
            "desde": desde, "hasta": hasta,
            "resumen": {
                "ventas": tot["n"], "total": dinero(total), "costo": dinero(costo_total),
                "ganancia": dinero(total - costo_total),
                "margen": f"{((total - costo_total) / total * 100) if total else 0:.1f}",
            },
            "por_dia": por_dia, "por_medio": por_medio, "mas_vendidos": mas_vendidos,
            "cierres": cierres, "stock": stock,
        })
