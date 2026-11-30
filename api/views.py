"""Endpoints de la API REST de Kiosco Azul (prefijo /api/). Ver el contrato en el documento."""

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from caja.models import MovimientoCaja
from caja.services import abrir_caja, arquear, caja_abierta, registrar_movimiento
from catalogo.models import Categoria, Producto
from catalogo.services import (
    cambiar_estado_categoria,
    cambiar_estado_producto,
    registrar_cambio_de_precio,
)
from cuentas.models import Usuario
from cuentas.services import quedaria_sin_administrador
from ventas.models import MedioPago, Pago, Venta
from ventas.services import cancelar_suspendida, registrar_venta, resolver_transferencia, suspender_venta
from . import serializers as s
from .permisos import CLAVE_CAJA, CajaVerificada, EsAdministrador, LecturaOAdministrador


def datos_de_sesion(usuario):
    return {
        "id_usuario": usuario.pk,
        "nombre_usuario": usuario.username,
        "nombre": usuario.get_full_name() or usuario.username,
        "rol": usuario.rol,
    }


# ================================================================ 1.0 Acceso
@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Entrega el token CSRF que el frontend envía en el encabezado X-CSRFToken."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrf": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        datos = s.SesionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        usuario = authenticate(
            request._request,
            username=datos.validated_data["nombre_usuario"].strip().lower(),
            password=datos.validated_data["password"],
        )
        if getattr(request._request, "axes_locked_out", False):
            return Response(
                {"error": "bloqueado", "mensaje": "Demasiados intentos fallidos. Esperá 15 minutos o pedile a la Dueña que te desbloquee."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if usuario is None:
            return Response(
                {"error": "credenciales_invalidas", "mensaje": "Usuario o contraseña incorrectos."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        login(request._request, usuario)
        return Response(datos_de_sesion(usuario))


class LogoutView(APIView):
    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class YoView(APIView):
    def get(self, request):
        return Response(datos_de_sesion(request.user))


class UsuarioLista(generics.ListCreateAPIView):
    permission_classes = [EsAdministrador]
    serializer_class = s.UsuarioSerializer
    queryset = Usuario.objects.exclude(estado=Usuario.Estado.PENDIENTE).order_by("username")

    def perform_create(self, serializer):
        datos = serializer.validated_data
        clave = datos.pop("password")
        activo = datos.pop("is_active", True)
        usuario = Usuario(**datos, is_active=activo,
                          estado=Usuario.Estado.APROBADO if activo else Usuario.Estado.PENDIENTE)
        usuario.set_password(clave)
        usuario.save()
        serializer.instance = usuario


class UsuarioDetalle(generics.RetrieveUpdateAPIView):
    permission_classes = [EsAdministrador]
    serializer_class = s.UsuarioSerializer
    queryset = Usuario.objects.all()
    http_method_names = ["get", "patch", "options"]

    @transaction.atomic
    def perform_update(self, serializer):
        usuario = serializer.instance
        datos = serializer.validated_data
        rol = datos.get("rol", usuario.rol)
        activo = datos.get("is_active", usuario.is_active)
        if quedaria_sin_administrador(usuario, rol=rol, activo=activo):
            raise ValidationError("No se puede desactivar ni quitarle el rol al último ADMINISTRADOR activo.")
        clave = datos.pop("password", None)
        if activo:
            datos["estado"] = Usuario.Estado.APROBADO
        usuario = serializer.save()
        if clave:
            usuario.set_password(clave)
            usuario.save(update_fields=["password"])


# ================================================================ 5.0 Catálogo
class CategoriaLista(generics.ListCreateAPIView):
    permission_classes = [LecturaOAdministrador]
    serializer_class = s.CategoriaSerializer

    def get_queryset(self):
        qs = Categoria.objects.all()
        return qs if self.request.user.es_administrador else qs.filter(activa=True)


class CategoriaDetalle(generics.RetrieveUpdateAPIView):
    permission_classes = [LecturaOAdministrador]
    serializer_class = s.CategoriaSerializer
    queryset = Categoria.objects.all()
    http_method_names = ["get", "patch", "options"]

    @transaction.atomic
    def perform_update(self, serializer):
        activa = serializer.validated_data.pop("activa", None)
        categoria = serializer.save()
        if activa is not None and activa != categoria.activa:
            cambiar_estado_categoria(categoria_id=categoria.pk, activa=activa)


class Paginacion(PageNumberPagination):
    page_size = 20
    page_size_query_param = "por_pagina"
    max_page_size = 100


def productos_visibles(request):
    qs = Producto.objects.select_related("categoria")
    if not (request.user.es_administrador and request.query_params.get("inactivos") == "true"):
        qs = qs.filter(activo=True)
    return qs


class ProductoLista(generics.ListCreateAPIView):
    """GET /api/productos/?buscar=&categoria=&solo_alertas=true&inactivos=true (HU-05, HU-14)."""

    permission_classes = [LecturaOAdministrador]
    serializer_class = s.ProductoSerializer
    pagination_class = Paginacion

    def get_queryset(self):
        qs = productos_visibles(self.request)
        p = self.request.query_params
        buscar = p.get("buscar", "").strip()[:100]
        if buscar:
            qs = qs.filter(
                Q(nombre__icontains=buscar) | Q(codigo_barras__icontains=buscar) | Q(categoria__nombre__icontains=buscar)
            )
        if p.get("categoria", "").isdigit():
            qs = qs.filter(categoria_id=int(p["categoria"]))
        if p.get("solo_alertas") == "true":
            qs = qs.filter(cantidad_actual__lte=F("stock_minimo"))
        return qs.order_by("nombre", "pk")

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user, actualizado_por=self.request.user, cantidad_actual=0)


class ProductoPorCodigo(APIView):
    """GET /api/productos/codigo/{codigo}/: lo que usa el lector de código de barras (HU-05)."""

    def get(self, request, codigo):
        producto = Producto.objects.select_related("categoria").filter(
            codigo_barras__iexact=codigo.strip(), activo=True
        ).first()
        if producto is None:
            return Response({"error": "no_encontrado", "mensaje": "Producto no encontrado."}, status=404)
        return Response(s.ProductoSerializer(producto, context={"request": request}).data)


class ProductoDetalle(generics.RetrieveUpdateAPIView):
    permission_classes = [LecturaOAdministrador]
    serializer_class = s.ProductoSerializer
    http_method_names = ["get", "patch", "options"]

    def get_queryset(self):
        qs = Producto.objects.select_related("categoria")
        return qs if self.request.user.es_administrador else qs.filter(activo=True)

    @transaction.atomic
    def perform_update(self, serializer):
        producto = serializer.instance
        costo, venta = producto.precio_costo, producto.precio_venta
        activo = serializer.validated_data.pop("activo", None)
        producto = serializer.save(actualizado_por=self.request.user)
        registrar_cambio_de_precio(producto=producto, costo_anterior=costo, venta_anterior=venta,
                                   usuario=self.request.user)
        if activo is not None and activo != producto.activo:
            cambiar_estado_producto(producto_id=producto.pk, activo=activo, usuario=self.request.user)
            producto.refresh_from_db()


class HistorialPrecios(generics.ListAPIView):
    permission_classes = [EsAdministrador]
    serializer_class = s.HistorialPrecioSerializer

    def get_queryset(self):
        producto = get_object_or_404(Producto, pk=self.kwargs["pk"])
        return producto.historial_precios.select_related("usuario")


class StockLista(generics.ListAPIView):
    """GET /api/stock/?solo_alertas=true: stock y alertas para la Dueña y la Empleada (HU-14)."""

    serializer_class = s.StockSerializer

    def get_queryset(self):
        qs = Producto.objects.filter(activo=True).select_related("categoria").order_by("nombre")
        if self.request.query_params.get("solo_alertas") == "true":
            qs = qs.filter(cantidad_actual__lte=F("stock_minimo"))
        return qs


# ================================================================ 2.0 y 3.0
class MedioPagoLista(generics.ListAPIView):
    serializer_class = s.MedioPagoSerializer
    queryset = MedioPago.objects.filter(activo=True)


INTENTOS_CAJA = "caja_intentos"
MAX_INTENTOS_CAJA = 5


class CajaVerificar(APIView):
    """Contraseña al entrar al módulo de caja.

    GET  /api/cajas/verificar/ -> {"verificada": true|false}
    POST /api/cajas/verificar/ {"password": "..."} -> 200 si es la del usuario de la sesión.
    Tras cinco contraseñas mal puestas se cierra la sesión (igual que el bloqueo del login).
    """

    def get(self, request):
        return Response({"verificada": request.session.get(CLAVE_CAJA) == request.user.pk})

    def post(self, request):
        datos = s.ClaveEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        if request.user.check_password(datos.validated_data["password"]):
            request.session[CLAVE_CAJA] = request.user.pk
            request.session.pop(INTENTOS_CAJA, None)
            return Response({"verificada": True})
        intentos = request.session.get(INTENTOS_CAJA, 0) + 1
        if intentos >= MAX_INTENTOS_CAJA:
            logout(request)
            return Response({"error": "sin_sesion",
                             "mensaje": "Cinco contraseñas incorrectas: se cerró la sesión por seguridad."},
                            status=status.HTTP_401_UNAUTHORIZED)
        request.session[INTENTOS_CAJA] = intentos
        raise ValidationError({"password": [f"La contraseña no es correcta. Te quedan {MAX_INTENTOS_CAJA - intentos} intento(s)."]})


class CajaAbrir(APIView):
    """POST /api/cajas/ {"monto_inicial": 20000} (HU-06)."""

    permission_classes = [CajaVerificada]

    def post(self, request):
        datos = s.AperturaCajaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        caja = abrir_caja(usuario=request.user, monto_inicial=datos.validated_data["monto_inicial"])
        return Response(datos_de_caja(caja), status=status.HTTP_201_CREATED)


class CajaActual(APIView):
    """GET /api/cajas/actual/: la caja ABIERTA o 404 si no hay ninguna."""

    def get(self, request):
        caja = caja_abierta()
        if caja is None:
            return Response({"error": "sin_caja", "mensaje": "No hay una caja abierta."}, status=404)
        return Response(datos_de_caja(caja))


def resumen_de_caja(caja):
    """Lo que muestra la pantalla de caja y la planilla de cierre (HU-10, HU-11)."""
    ventas = caja.ventas.filter(estado=Venta.Estado.CONFIRMADA)
    totales = ventas.aggregate(n=Count("pk"), total=Sum("total"))
    cobros = (
        Pago.objects.filter(venta__in=ventas)
        .values("medio_pago__nombre", "estado")
        .annotate(monto=Sum("monto"))
        .order_by("medio_pago__nombre", "estado")
    )
    mov = {f["tipo"]: f["s"] for f in caja.movimientos.values("tipo").annotate(s=Sum("monto"))}
    dinero = lambda v: f"{(v or 0):.2f}"
    return {
        "cantidad_ventas": totales["n"],
        "total_vendido": dinero(totales["total"]),
        "cobros": [
            {"medio_pago": c["medio_pago__nombre"], "estado": c["estado"], "monto": dinero(c["monto"])}
            for c in cobros
        ],
        "ingresos": dinero(mov.get(MovimientoCaja.Tipo.INGRESO)),
        "egresos": dinero(mov.get(MovimientoCaja.Tipo.EGRESO)),
        "retiros": dinero(mov.get(MovimientoCaja.Tipo.RETIRO)),
    }


def datos_de_caja(caja):
    datos = s.AperturaCajaSerializer(caja).data
    datos["resumen"] = resumen_de_caja(caja)
    datos["movimientos"] = s.MovimientoCajaSerializer(caja.movimientos.select_related("usuario"), many=True).data
    datos["arqueos"] = s.ArqueoSerializer(caja.arqueos.select_related("usuario"), many=True).data
    return datos


class CajaMovimientos(APIView):
    """POST /api/cajas/movimientos/ {"tipo": "EGRESO", "monto": 5000, "concepto": "..."} (HU-09)."""

    permission_classes = [CajaVerificada]

    def post(self, request):
        datos = s.MovimientoCajaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        mov = registrar_movimiento(usuario=request.user, **datos.validated_data)
        return Response(s.MovimientoCajaSerializer(mov).data, status=status.HTTP_201_CREATED)


class CajaArqueos(APIView):
    """POST /api/cajas/arqueos/ {"tipo": "PARCIAL" | "CIERRE", "efectivo_contado": 17500} (HU-10).

    El CIERRE deja la caja CERRADA y devuelve la planilla del turno (HU-11). Para cerrar
    se vuelve a pedir la contraseña ("password"), y después hay que verificarla de nuevo
    para volver a entrar a la caja.
    """

    permission_classes = [CajaVerificada]

    def post(self, request):
        datos = s.ArqueoEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        clave = datos.validated_data.pop("password", "")
        cierre = datos.validated_data["tipo"] == "CIERRE"
        if cierre and not request.user.check_password(clave or ""):
            raise ValidationError({"password": ["Para cerrar la caja ingresá tu contraseña correcta."]})
        arqueo = arquear(usuario=request.user, **datos.validated_data)
        if cierre:
            request.session.pop(CLAVE_CAJA, None)
        caja = arqueo.apertura_caja
        caja.refresh_from_db()
        return Response({"arqueo": s.ArqueoSerializer(arqueo).data, "caja": datos_de_caja(caja)},
                        status=status.HTTP_201_CREATED)


class TransferenciaLista(APIView):
    """GET /api/pagos/?estado=PENDIENTE: pagos por transferencia (3.3, RN-06).

    Sin filtro devuelve los pendientes y los últimos resueltos.
    """

    permission_classes = [CajaVerificada]

    def get(self, request):
        pagos = Pago.objects.filter(medio_pago__nombre=MedioPago.Nombre.TRANSFERENCIA).select_related(
            "venta__usuario")
        estado = request.query_params.get("estado")
        if estado:
            pagos = pagos.filter(estado=estado.upper())
        pendientes = pagos.filter(estado=Pago.Estado.PENDIENTE).order_by("fecha_hora", "pk")
        resueltos = pagos.exclude(estado=Pago.Estado.PENDIENTE).order_by("-fecha_hora", "-pk")[:10]
        return Response(s.TransferenciaSerializer([*pendientes, *resueltos], many=True).data)


class TransferenciaDetalle(APIView):
    """PATCH /api/pagos/{id}/ {"estado": "CONFIRMADO" | "RECHAZADO"}: confirmar o rechazar."""

    permission_classes = [CajaVerificada]

    def patch(self, request, pk):
        datos = s.TransferenciaEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        get_object_or_404(Pago, pk=pk, medio_pago__nombre=MedioPago.Nombre.TRANSFERENCIA)
        pago = resolver_transferencia(id_pago=pk, estado=datos.validated_data["estado"])
        return Response(s.TransferenciaSerializer(pago).data)


class VentaLista(APIView):
    """GET /api/ventas/: ventas de la caja abierta. POST /api/ventas/: registrar una venta (HU-07, HU-08).

    POST {"lineas": [{"id_producto": 1, "cantidad": 2}], "pagos": [{"id_medio_pago": 1, "monto": 5000}]}
    Venta, detalle, pagos y stock se guardan en una sola transacción; responde la venta y el vuelto.
    """

    def get(self, request):
        caja = caja_abierta()
        if caja is None:
            return Response([])
        ventas = (
            caja.ventas.exclude(estado=Venta.Estado.SUSPENDIDA).select_related("usuario")
            .prefetch_related("detalles__producto", "pagos__medio_pago")
            .order_by("-fecha_hora", "-pk")[:20]
        )
        return Response(s.VentaSerializer(ventas, many=True).data)

    def post(self, request):
        datos = s.VentaEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        productos = Producto.objects.in_bulk([l["id_producto"] for l in d["lineas"]])
        medios = MedioPago.objects.filter(activo=True).in_bulk([p["id_medio_pago"] for p in d["pagos"]])
        try:
            lineas = [(productos[l["id_producto"]], l["cantidad"]) for l in d["lineas"]]
        except KeyError:
            raise ValidationError({"no_field_errors": ["Uno de los productos no existe."]})
        if d["suspender"]:
            venta = suspender_venta(usuario=request.user, lineas=lineas, id_suspendida=d["id_suspendida"])
            return Response(s.VentaSerializer(venta).data, status=status.HTTP_201_CREATED)
        try:
            pagos = [(medios[p["id_medio_pago"]], p["monto"], p["referencia"]) for p in d["pagos"]]
        except KeyError:
            raise ValidationError({"no_field_errors": ["Uno de los medios de pago no existe o no está activo."]})
        venta, vuelto = registrar_venta(usuario=request.user, lineas=lineas, pagos=pagos,
                                        id_suspendida=d["id_suspendida"])
        datos_venta = s.VentaSerializer(venta).data
        datos_venta["vuelto"] = f"{vuelto:.2f}"
        return Response(datos_venta, status=status.HTTP_201_CREATED)


class VentasSuspendidas(APIView):
    """GET /api/ventas/suspendidas/: ventas en espera para retomar (2.0)."""

    def get(self, request):
        ventas = (
            Venta.objects.filter(estado=Venta.Estado.SUSPENDIDA)
            .select_related("usuario").prefetch_related("detalles__producto")
            .order_by("fecha_hora", "pk")
        )
        return Response(s.VentaSerializer(ventas, many=True).data)


class VentaDetalle(APIView):
    """PATCH /api/ventas/{id}/ {"estado": "CANCELADA"}: cancelar una venta suspendida."""

    def patch(self, request, pk):
        datos = s.VentaEstadoEntrada(data=request.data)
        datos.is_valid(raise_exception=True)
        get_object_or_404(Venta, pk=pk)
        return Response(s.VentaSerializer(cancelar_suspendida(id_venta=pk)).data)
