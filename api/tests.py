from decimal import Decimal
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from caja.models import AperturaCaja
from catalogo.models import Categoria, HistorialPrecio, Producto
from cuentas.models import Usuario
from ventas.models import MedioPago

CLAVE = "Temporal-segura-298!"


@override_settings(SECURE_SSL_REDIRECT=False)
class ApiTests(APITestCase):
    """Sprint 4: API REST. Caso correcto y caso de error de HU-01 a HU-06 y HU-14."""

    def setUp(self):
        self.duena = Usuario.objects.create_superuser("duena", "duena@example.test", CLAVE)
        self.empleada = Usuario.objects.create_user(
            "empleada", "e@example.test", CLAVE, estado="aprobado", is_active=True
        )
        self.cat = Categoria.objects.create(nombre="Bebidas")
        self.gaseosa = Producto.objects.create(
            codigo_barras="KA-001", nombre="Gaseosa cola", categoria=self.cat, precio_costo=900,
            precio_venta=1500, cantidad_actual=2, stock_minimo=6, creado_por=self.duena, actualizado_por=self.duena,
        )
        MedioPago.objects.create(nombre="EFECTIVO")

    # ---------------------------------------------------------------- HU-01
    def test_hu01_login_con_csrf_y_rol(self):
        c = APIClient(enforce_csrf_checks=True)
        token = c.get("/api/auth/csrf/").json()["csrf"]
        r = c.post("/api/auth/login/", {"nombre_usuario": "Empleada", "password": CLAVE}, format="json",
                   HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["rol"], "OPERADOR")
        self.assertEqual(c.get("/api/auth/yo/").json()["nombre_usuario"], "empleada")
        # Sin token CSRF, una escritura con sesión se rechaza.
        self.assertEqual(c.post("/api/cajas/", {"monto_inicial": 1}, format="json").status_code, 403)
        c.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
        self.assertEqual(c.get("/api/auth/yo/").status_code, 401)

    def test_hu01_login_sin_csrf_rechazado(self):
        c = APIClient(enforce_csrf_checks=True)
        r = c.post("/api/auth/login/", {"nombre_usuario": "empleada", "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_hu01_errores_de_login(self):
        r = self.client.post("/api/auth/login/", {"nombre_usuario": "empleada", "password": "mal"}, format="json")
        self.assertEqual((r.status_code, r.json()["error"]), (401, "credenciales_invalidas"))
        self.assertEqual(r.json()["mensaje"], "Usuario o contraseña incorrectos.")
        self.empleada.is_active = False
        self.empleada.save()
        r = self.client.post("/api/auth/login/", {"nombre_usuario": "empleada", "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 401)
        r = self.client.post("/api/auth/login/", {"nombre_usuario": ""}, format="json")
        self.assertEqual(r.json()["error"], "datos_invalidos")
        self.assertIn("password", r.json()["campos"])

    def test_sin_sesion_responde_401_con_formato_del_contrato(self):
        r = self.client.get("/api/productos/")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(set(r.json()), {"error", "mensaje"})

    # ---------------------------------------------------------------- HU-02
    def test_hu02_usuarios_solo_administrador(self):
        self.client.force_authenticate(self.empleada)
        r = self.client.get("/api/usuarios/")
        self.assertEqual((r.status_code, r.json()["error"]), (403, "acceso_denegado"))
        self.client.force_authenticate(self.duena)
        datos = {"nombre_usuario": "Laura", "nombre": "Laura", "apellido": "Gómez", "email": "laura@example.test",
                 "rol": "OPERADOR", "password": "Otra-segura-782!"}
        r = self.client.post("/api/usuarios/", datos, format="json")
        self.assertEqual(r.status_code, 201)
        laura = Usuario.objects.get(username="laura")
        self.assertTrue(laura.is_active and laura.check_password("Otra-segura-782!"))
        self.assertNotIn("password", r.json())
        r = self.client.post("/api/usuarios/", {**datos, "email": "x@example.test"}, format="json")
        self.assertIn("nombre_usuario", r.json()["campos"])
        r = self.client.post("/api/usuarios/", {**datos, "nombre_usuario": "otra", "email": "o@example.test",
                                                "password": "123"}, format="json")
        self.assertIn("password", r.json()["campos"])

    def test_hu02_no_se_desactiva_al_ultimo_administrador(self):
        self.client.force_authenticate(self.duena)
        r = self.client.patch(f"/api/usuarios/{self.duena.pk}/", {"activo": False}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("último ADMINISTRADOR", r.json()["mensaje"])
        r = self.client.patch(f"/api/usuarios/{self.empleada.pk}/", {"rol": "ADMINISTRADOR"}, format="json")
        self.empleada.refresh_from_db()
        self.assertTrue(self.empleada.es_administrador)

    # ---------------------------------------------------------------- HU-03
    def test_hu03_categorias(self):
        self.client.force_authenticate(self.empleada)
        self.assertEqual(self.client.post("/api/categorias/", {"nombre": "X"}, format="json").status_code, 403)
        self.client.force_authenticate(self.duena)
        r = self.client.post("/api/categorias/", {"nombre": "Lácteos", "descripcion": "Leches"}, format="json")
        self.assertEqual(r.status_code, 201)
        r = self.client.post("/api/categorias/", {"nombre": "lácteos"}, format="json")
        self.assertIn("nombre", r.json()["campos"])
        r = self.client.patch(f"/api/categorias/{self.cat.pk}/", {"activa": False}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("1 producto activo", r.json()["mensaje"])

    # ---------------------------------------------------------------- HU-04 y HU-16
    def test_hu04_alta_validaciones_y_stock_cero(self):
        self.client.force_authenticate(self.duena)
        datos = {"codigo_barras": "ka-002", "nombre": "Agua", "id_categoria": self.cat.pk, "unidad_medida": "UNIDAD",
                 "precio_costo": "700", "precio_venta": "1200", "stock_minimo": "6", "cantidad_actual": "99"}
        r = self.client.post("/api/productos/", datos, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["codigo_barras"], r.json()["cantidad_actual"]), ("KA-002", "0.000"))
        for cambio, campo in [({"codigo_barras": "KA-001"}, "codigo_barras"), ({"precio_venta": "600"}, "precio_venta"),
                              ({"unidad_medida": "LITRO"}, "unidad_medida"), ({"id_categoria": 9999}, "id_categoria")]:
            r = self.client.post("/api/productos/", {**datos, "codigo_barras": "NUEVO", **cambio}, format="json")
            self.assertEqual(r.status_code, 400)
            self.assertIn(campo, r.json()["campos"])

    def test_hu04_cambio_de_precio_y_baja_logica(self):
        self.client.force_authenticate(self.duena)
        r = self.client.patch(f"/api/productos/{self.gaseosa.pk}/", {"precio_venta": "1600"}, format="json")
        self.assertEqual(r.status_code, 200)
        h = HistorialPrecio.objects.get()
        self.assertEqual((h.venta_anterior, h.venta_nuevo), (Decimal("1500.00"), Decimal("1600.00")))
        r = self.client.patch(f"/api/productos/{self.gaseosa.pk}/", {"precio_venta": "800"}, format="json")
        self.assertIn("precio_venta", r.json()["campos"])
        r = self.client.get(f"/api/productos/{self.gaseosa.pk}/historial-precios/")
        self.assertEqual(len(r.json()), 1)
        self.client.patch(f"/api/productos/{self.gaseosa.pk}/", {"activo": False}, format="json")
        self.gaseosa.refresh_from_db()
        self.assertFalse(self.gaseosa.activo)
        self.client.force_authenticate(self.empleada)
        self.assertEqual(self.client.get(f"/api/productos/{self.gaseosa.pk}/").status_code, 404)

    def test_hu04_empleada_no_modifica_ni_ve_costos(self):
        self.client.force_authenticate(self.empleada)
        r = self.client.patch(f"/api/productos/{self.gaseosa.pk}/", {"precio_venta": "1"}, format="json")
        self.assertEqual(r.status_code, 403)
        datos = self.client.get(f"/api/productos/{self.gaseosa.pk}/").json()
        self.assertNotIn("precio_costo", datos)
        self.assertEqual(self.client.get(f"/api/productos/{self.gaseosa.pk}/historial-precios/").status_code, 403)

    # ---------------------------------------------------------------- HU-05 y HU-14
    def test_hu05_busqueda_y_lector(self):
        self.client.force_authenticate(self.empleada)
        r = self.client.get("/api/productos/", {"buscar": "cola"})
        self.assertEqual(r.json()["count"], 1)
        self.assertEqual(self.client.get("/api/productos/", {"buscar": "bebi"}).json()["count"], 1)
        self.assertEqual(self.client.get("/api/productos/codigo/ka-001/").json()["nombre"], "Gaseosa cola")
        r = self.client.get("/api/productos/codigo/NO-EXISTE/")
        self.assertEqual((r.status_code, r.json()["mensaje"]), (404, "Producto no encontrado."))
        self.gaseosa.activo = False
        self.gaseosa.save()
        self.assertEqual(self.client.get("/api/productos/codigo/KA-001/").status_code, 404)

    def test_hu14_stock_y_alertas(self):
        self.client.force_authenticate(self.empleada)
        r = self.client.get("/api/stock/", {"solo_alertas": "true"})
        self.assertEqual([p["codigo_barras"] for p in r.json()], ["KA-001"])
        self.assertTrue(r.json()[0]["en_alerta"])

    # ---------------------------------------------------------------- HU-06
    def test_hu06_abrir_caja(self):
        self.client.force_authenticate(self.empleada)
        self.client.post("/api/cajas/verificar/", {"password": CLAVE}, format="json")
        r = self.client.get("/api/cajas/actual/")
        self.assertEqual((r.status_code, r.json()["error"]), (404, "sin_caja"))
        r = self.client.post("/api/cajas/", {"monto_inicial": "20000"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["estado"], r.json()["usuario"]), ("ABIERTA", "empleada"))
        self.assertEqual(self.client.get("/api/cajas/actual/").json()["efectivo_esperado"], "20000.00")
        r = self.client.post("/api/cajas/", {"monto_inicial": "1000"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Ya hay una caja abierta", r.json()["mensaje"])
        self.assertEqual(AperturaCaja.objects.count(), 1)

    def test_hu06_monto_invalido(self):
        self.client.force_authenticate(self.empleada)
        self.client.post("/api/cajas/verificar/", {"password": CLAVE}, format="json")
        for monto in ("-1", "abc", ""):
            r = self.client.post("/api/cajas/", {"monto_inicial": monto}, format="json")
            self.assertEqual(r.status_code, 400)
        self.assertEqual(AperturaCaja.objects.count(), 0)

    def test_medios_de_pago(self):
        self.client.force_authenticate(self.empleada)
        self.assertEqual(self.client.get("/api/medios-pago/").json()[0]["descripcion"], "Efectivo")

    def test_hu01_bloqueo_tras_cinco_intentos(self):
        for _ in range(5):
            self.client.post("/api/auth/login/", {"nombre_usuario": "empleada", "password": "mal"}, format="json")
        r = self.client.post("/api/auth/login/", {"nombre_usuario": "empleada", "password": CLAVE}, format="json")
        self.assertEqual((r.status_code, r.json()["error"]), (403, "bloqueado"))


@override_settings(SECURE_SSL_REDIRECT=False)
class VentaYCajaApiTests(APITestCase):
    """HU-07 a HU-11 por la API: registrar una venta, movimientos, arqueo y cierre de caja."""

    def setUp(self):
        self.duena = Usuario.objects.create_superuser("duena", "duena@example.test", CLAVE)
        self.empleada = Usuario.objects.create_user(
            "empleada", "e@example.test", CLAVE, estado="aprobado", is_active=True
        )
        cat = Categoria.objects.create(nombre="Almacén")
        comun = dict(categoria=cat, creado_por=self.duena, actualizado_por=self.duena)
        self.yerba = Producto.objects.create(codigo_barras="KA-013", nombre="Yerba mate 1 kg", precio_costo=3200,
                                             precio_venta=4500, cantidad_actual=10, **comun)
        self.queso = Producto.objects.create(codigo_barras="KA-012", nombre="Queso cremoso", unidad_medida="KG",
                                             precio_costo=6000, precio_venta=9500, cantidad_actual=3, **comun)
        self.efectivo = MedioPago.objects.create(nombre="EFECTIVO")
        self.transferencia = MedioPago.objects.create(nombre="TRANSFERENCIA")
        self.client.force_authenticate(self.empleada)

    def abrir(self, monto=20000):
        self.client.post("/api/cajas/verificar/", {"password": CLAVE}, format="json")
        return self.client.post("/api/cajas/", {"monto_inicial": monto}, format="json")

    def vender(self, lineas, pagos):
        return self.client.post("/api/ventas/", {"lineas": lineas, "pagos": pagos}, format="json")

    def test_hu07_venta_con_vuelto_y_pago_mixto(self):
        self.abrir()
        r = self.vender(
            [{"id_producto": self.yerba.pk, "cantidad": 2}, {"id_producto": self.queso.pk, "cantidad": "0.5"}],
            [{"id_medio_pago": self.transferencia.pk, "monto": 5000, "referencia": "op 123"},
             {"id_medio_pago": self.efectivo.pk, "monto": 10000}],
        )
        self.assertEqual(r.status_code, 201, r.content)
        v = r.json()
        self.assertEqual(v["total"], "13750.00")          # 2 × 4500 + 0,5 × 9500
        self.assertEqual(v["vuelto"], "1250.00")           # 10000 − (13750 − 5000)
        self.assertNotIn("costo_unitario", v["detalles"][0])
        self.assertEqual({p["medio_pago"]: p["estado"] for p in v["pagos"]},
                         {"TRANSFERENCIA": "PENDIENTE", "EFECTIVO": "CONFIRMADO"})
        self.yerba.refresh_from_db()
        self.assertEqual(self.yerba.cantidad_actual, Decimal("8"))
        self.assertEqual(len(self.client.get("/api/ventas/").json()), 1)

    def test_hu07_errores_de_venta(self):
        linea = [{"id_producto": self.yerba.pk, "cantidad": 1}]
        pago = [{"id_medio_pago": self.efectivo.pk, "monto": 4500}]
        r = self.vender(linea, pago)
        self.assertEqual(r.status_code, 400)
        self.assertIn("caja abierta", r.json()["mensaje"])
        self.abrir()
        self.assertIn("no cubren", self.vender(linea, [{"id_medio_pago": self.efectivo.pk, "monto": 100}]).json()["mensaje"])
        self.assertIn("stock suficiente", self.vender([{"id_producto": self.yerba.pk, "cantidad": 11}], pago).json()["mensaje"])
        self.assertIn("entera", self.vender([{"id_producto": self.yerba.pk, "cantidad": "1.5"}], pago).json()["mensaje"])
        self.assertEqual(self.vender([], pago).status_code, 400)
        self.yerba.refresh_from_db()
        self.assertEqual(self.yerba.cantidad_actual, Decimal("10"))

    def test_hu07_suspender_retomar_y_cancelar(self):
        self.abrir()
        linea = [{"id_producto": self.yerba.pk, "cantidad": 2}]
        r = self.client.post("/api/ventas/", {"lineas": linea, "suspender": True}, format="json")
        self.assertEqual((r.status_code, r.json()["estado"], r.json()["total"]), (201, "SUSPENDIDA", "9000.00"))
        id_v = r.json()["id_venta"]
        # Suspendida: no descuenta stock, no cobra, no aparece en las ventas del turno ni en la caja.
        self.yerba.refresh_from_db()
        self.assertEqual(self.yerba.cantidad_actual, Decimal("10"))
        self.assertEqual(self.client.get("/api/ventas/").json(), [])
        self.assertEqual(self.client.get("/api/cajas/actual/").json()["resumen"]["cantidad_ventas"], 0)
        self.assertEqual([v["id_venta"] for v in self.client.get("/api/ventas/suspendidas/").json()], [id_v])
        # Se retoma (el cliente agrega otra yerba) y se confirma con el mismo número.
        r = self.vender([{"id_producto": self.yerba.pk, "cantidad": 3}], [{"id_medio_pago": self.efectivo.pk, "monto": 13500}])
        self.assertEqual(r.status_code, 201)  # venta normal, aparte
        r = self.client.post("/api/ventas/", {"lineas": [{"id_producto": self.yerba.pk, "cantidad": 3}],
                                              "pagos": [{"id_medio_pago": self.efectivo.pk, "monto": 13500}],
                                              "id_suspendida": id_v}, format="json")
        self.assertEqual((r.status_code, r.json()["id_venta"], r.json()["estado"]), (201, id_v, "CONFIRMADA"))
        self.yerba.refresh_from_db()
        self.assertEqual(self.yerba.cantidad_actual, Decimal("4"))
        self.assertEqual(self.client.get("/api/ventas/suspendidas/").json(), [])
        # Una confirmada no se puede retomar ni cancelar como suspendida.
        r = self.client.patch(f"/api/ventas/{id_v}/", {"estado": "CANCELADA"}, format="json")
        self.assertIn("no está suspendida", r.json()["mensaje"])
        # Otra suspendida que el cliente no se lleva: se cancela y queda registrada.
        otra = self.client.post("/api/ventas/", {"lineas": linea, "suspender": True}, format="json").json()["id_venta"]
        r = self.client.patch(f"/api/ventas/{otra}/", {"estado": "CANCELADA"}, format="json")
        self.assertEqual(r.json()["estado"], "CANCELADA")
        self.assertEqual(self.client.get("/api/ventas/suspendidas/").json(), [])

    def test_hu09_hu10_movimiento_arqueo_y_cierre(self):
        self.abrir(20000)
        self.vender([{"id_producto": self.yerba.pk, "cantidad": 1}], [{"id_medio_pago": self.efectivo.pk, "monto": 5000}])
        r = self.client.post("/api/cajas/movimientos/", {"tipo": "EGRESO", "monto": 6500,
                                                         "concepto": "Pago a preventista"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.client.post("/api/cajas/movimientos/", {"tipo": "EGRESO", "monto": 10,
                                                                     "concepto": ""}, format="json").status_code, 400)
        caja = self.client.get("/api/cajas/actual/").json()
        self.assertEqual(caja["efectivo_esperado"], "18000.00")   # 20000 + 4500 − 6500
        self.assertEqual(caja["resumen"]["cantidad_ventas"], 1)
        r = self.client.post("/api/cajas/arqueos/", {"tipo": "PARCIAL", "efectivo_contado": 18000}, format="json")
        self.assertEqual(r.json()["arqueo"]["diferencia"], "0.00")
        r = self.client.post("/api/cajas/arqueos/", {"tipo": "CIERRE", "efectivo_contado": 17500,
                                                     "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["arqueo"]["diferencia"], "-500.00")
        self.assertEqual(r.json()["caja"]["estado"], "CERRADA")
        self.assertEqual(self.client.get("/api/cajas/actual/").status_code, 404)
        self.assertEqual(AperturaCaja.objects.get().estado, "CERRADA")
        # Después del cierre hay que volver a poner la contraseña para entrar a la caja.
        self.assertFalse(self.client.get("/api/cajas/verificar/").json()["verificada"])
        self.assertEqual(self.client.post("/api/cajas/", {"monto_inicial": 1}, format="json").status_code, 403)

    def test_contrasena_al_entrar_y_al_cerrar_la_caja(self):
        # Sin la contraseña no se puede abrir ni operar la caja.
        r = self.client.post("/api/cajas/", {"monto_inicial": 20000}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertIn("contraseña", r.json()["mensaje"])
        r = self.client.post("/api/cajas/verificar/", {"password": "otra"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("password", r.json()["campos"])
        self.assertEqual(self.abrir().status_code, 201)
        # El cierre sin contraseña, o con una equivocada, se rechaza y la caja sigue abierta.
        for clave in ("", "otra"):
            r = self.client.post("/api/cajas/arqueos/", {"tipo": "CIERRE", "efectivo_contado": 20000,
                                                         "password": clave}, format="json")
            self.assertEqual(r.status_code, 400)
        self.assertEqual(AperturaCaja.objects.get().estado, "ABIERTA")
        # El arqueo parcial no la pide.
        r = self.client.post("/api/cajas/arqueos/", {"tipo": "PARCIAL", "efectivo_contado": 20000}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_cinco_contrasenas_mal_cierran_la_sesion(self):
        c = APIClient()
        c.force_login(self.empleada)
        for _ in range(4):
            self.assertEqual(c.post("/api/cajas/verificar/", {"password": "mal"}, format="json").status_code, 400)
        r = c.post("/api/cajas/verificar/", {"password": "mal"}, format="json")
        self.assertEqual((r.status_code, r.json()["error"]), (401, "sin_sesion"))
        self.assertEqual(c.get("/api/auth/yo/").status_code, 401)

    def test_rn06_confirmar_y_rechazar_transferencias(self):
        self.abrir()
        pago = [{"id_medio_pago": self.transferencia.pk, "monto": 4500, "referencia": "op 1"}]
        self.vender([{"id_producto": self.yerba.pk, "cantidad": 1}], pago)
        self.vender([{"id_producto": self.yerba.pk, "cantidad": 1}], [{**pago[0], "referencia": "op 2"}])
        pendientes = self.client.get("/api/pagos/?estado=PENDIENTE").json()
        self.assertEqual([p["referencia"] for p in pendientes], ["op 1", "op 2"])
        uno, dos = (p["id_pago"] for p in pendientes)

        r = self.client.patch(f"/api/pagos/{uno}/", {"estado": "CONFIRMADO"}, format="json")
        self.assertEqual((r.status_code, r.json()["estado"]), (200, "CONFIRMADO"))
        r = self.client.patch(f"/api/pagos/{dos}/", {"estado": "RECHAZADO"}, format="json")
        self.assertEqual(r.json()["estado"], "RECHAZADO")
        # Ya resuelto, no cambia más; y no se acepta volver a PENDIENTE.
        r = self.client.patch(f"/api/pagos/{uno}/", {"estado": "RECHAZADO"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya está confirmado", r.json()["mensaje"])
        self.assertEqual(self.client.patch(f"/api/pagos/{dos}/", {"estado": "PENDIENTE"}, format="json").status_code, 400)
        self.assertEqual(self.client.get("/api/pagos/?estado=PENDIENTE").json(), [])
        # Una transferencia nunca suma al efectivo de la caja.
        self.assertEqual(self.client.get("/api/cajas/actual/").json()["efectivo_esperado"], "20000.00")
        cobros = {(c["medio_pago"], c["estado"]) for c in self.client.get("/api/cajas/actual/").json()["resumen"]["cobros"]}
        self.assertEqual(cobros, {("TRANSFERENCIA", "CONFIRMADO"), ("TRANSFERENCIA", "RECHAZADO")})

    def test_rn06_transferencias_piden_la_contrasena_de_caja(self):
        r = self.client.get("/api/pagos/")
        self.assertEqual(r.status_code, 403)


@override_settings(SECURE_SSL_REDIRECT=False)
class InventarioYReportesApiTests(APITestCase):
    """HU-11 a HU-13 (inventario) y HU-15 (reportes): solo la Dueña."""

    def setUp(self):
        self.duena = Usuario.objects.create_superuser("duena", "duena@example.test", CLAVE)
        self.empleada = Usuario.objects.create_user(
            "empleada", "e@example.test", CLAVE, estado="aprobado", is_active=True
        )
        cat = Categoria.objects.create(nombre="Almacén")
        comun = dict(categoria=cat, creado_por=self.duena, actualizado_por=self.duena)
        self.yerba = Producto.objects.create(codigo_barras="KA-013", nombre="Yerba mate 1 kg", precio_costo=3200,
                                             precio_venta=4500, cantidad_actual=2, stock_minimo=5, **comun)
        self.efectivo = MedioPago.objects.create(nombre="EFECTIVO")
        self.client.force_authenticate(self.duena)

    def test_hu11_recepcion_suma_stock_y_deja_movimiento(self):
        r = self.client.post("/api/inventario/recepciones/", {
            "nro_comprobante": "0001-00012345",
            "lineas": [{"id_producto": self.yerba.pk, "cantidad": 12, "costo_unitario": 3200}],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.yerba.refresh_from_db()
        self.assertEqual(self.yerba.cantidad_actual, Decimal("14"))
        mov = self.client.get("/api/inventario/movimientos/").json()[0]
        self.assertEqual((mov["tipo"], mov["cantidad"]), ("ENTRADA", "12.000"))
        self.assertIn("0001-00012345", mov["origen"])
        self.assertEqual(self.client.get("/api/inventario/recepciones/").json()[0]["total"], "38400.00")
        vacia = self.client.post("/api/inventario/recepciones/", {"lineas": []}, format="json")
        self.assertEqual(vacia.status_code, 400)

    def test_hu12_ajuste_con_motivo_y_sin_stock_negativo(self):
        r = self.client.post("/api/inventario/ajustes/", {"id_producto": self.yerba.pk, "tipo": "AJUSTE_NEGATIVO",
                                                         "motivo": "ROTURA", "cantidad": 1}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["cantidad"], "-1.000")
        r = self.client.post("/api/inventario/ajustes/", {"id_producto": self.yerba.pk, "tipo": "AJUSTE_NEGATIVO",
                                                         "motivo": "ROTURA", "cantidad": 5}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("negativo", r.json()["mensaje"])
        self.yerba.refresh_from_db()
        self.assertEqual(self.yerba.cantidad_actual, Decimal("1"))

    def test_hu15_reporte_de_ventas_y_ganancia(self):
        self.client.force_authenticate(self.empleada)
        self.client.post("/api/cajas/verificar/", {"password": CLAVE}, format="json")
        self.client.post("/api/cajas/", {"monto_inicial": 20000}, format="json")
        r = self.client.post("/api/ventas/", {"lineas": [{"id_producto": self.yerba.pk, "cantidad": 2}],
                                              "pagos": [{"id_medio_pago": self.efectivo.pk, "monto": 9000}]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.client.get("/api/reportes/").status_code, 403)
        self.assertEqual(self.client.get("/api/inventario/movimientos/").status_code, 403)
        self.client.force_authenticate(self.duena)
        rep = self.client.get("/api/reportes/").json()
        self.assertEqual(rep["resumen"], {"ventas": 1, "total": "9000.00", "costo": "6400.00",
                                          "ganancia": "2600.00", "margen": "28.9"})
        self.assertEqual(rep["mas_vendidos"][0]["producto"], "Yerba mate 1 kg")
        self.assertEqual(rep["por_medio"], [{"medio_pago": "EFECTIVO", "monto": "9000.00"}])
        self.assertTrue(rep["stock"][0]["alerta"])
        self.assertEqual(self.client.get("/api/reportes/?desde=2026-12-01&hasta=2026-11-01").status_code, 400)
