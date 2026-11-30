from django.urls import path
from . import views as v
from . import vistas_inventario_reportes as ir

app_name = "api"
urlpatterns = [
    # 1.0 Acceso
    path("auth/csrf/", v.CsrfView.as_view(), name="csrf"),
    path("auth/login/", v.LoginView.as_view(), name="login"),
    path("auth/logout/", v.LogoutView.as_view(), name="logout"),
    path("auth/yo/", v.YoView.as_view(), name="yo"),
    path("usuarios/", v.UsuarioLista.as_view(), name="usuarios"),
    path("usuarios/<int:pk>/", v.UsuarioDetalle.as_view(), name="usuario"),
    # 5.0 Catálogo
    path("categorias/", v.CategoriaLista.as_view(), name="categorias"),
    path("categorias/<int:pk>/", v.CategoriaDetalle.as_view(), name="categoria"),
    path("productos/", v.ProductoLista.as_view(), name="productos"),
    path("productos/codigo/<str:codigo>/", v.ProductoPorCodigo.as_view(), name="producto_codigo"),
    path("productos/<int:pk>/", v.ProductoDetalle.as_view(), name="producto"),
    path("productos/<int:pk>/historial-precios/", v.HistorialPrecios.as_view(), name="historial"),
    # 4.0 Inventario (consulta)
    path("stock/", v.StockLista.as_view(), name="stock"),
    # 2.0 y 3.0
    path("medios-pago/", v.MedioPagoLista.as_view(), name="medios_pago"),
    path("cajas/", v.CajaAbrir.as_view(), name="cajas"),
    path("cajas/actual/", v.CajaActual.as_view(), name="caja_actual"),
    path("cajas/verificar/", v.CajaVerificar.as_view(), name="caja_verificar"),
    path("pagos/", v.TransferenciaLista.as_view(), name="pagos"),
    path("pagos/<int:pk>/", v.TransferenciaDetalle.as_view(), name="pago"),
    path("cajas/movimientos/", v.CajaMovimientos.as_view(), name="caja_movimientos"),
    path("cajas/arqueos/", v.CajaArqueos.as_view(), name="caja_arqueos"),
    path("ventas/", v.VentaLista.as_view(), name="ventas"),
    path("ventas/suspendidas/", v.VentasSuspendidas.as_view(), name="ventas_suspendidas"),
    path("ventas/<int:pk>/", v.VentaDetalle.as_view(), name="venta"),
    path("inventario/movimientos/", ir.Movimientos.as_view(), name="inventario_movimientos"),
    path("inventario/recepciones/", ir.Recepciones.as_view(), name="inventario_recepciones"),
    path("inventario/ajustes/", ir.Ajustes.as_view(), name="inventario_ajustes"),
    path("reportes/", ir.Reportes.as_view(), name="reportes"),
]
