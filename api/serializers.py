"""Traducción entre las tablas y el JSON del contrato de la API.

Los nombres de los campos son los del diccionario de datos (id_producto, nombre_usuario...).
Las reglas de negocio no se repiten acá: se usan los servicios de cada app.
"""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from caja.models import AperturaCaja, ArqueoCaja, MovimientoCaja
from catalogo.models import Categoria, HistorialPrecio, Producto
from cuentas.models import Usuario
from ventas.models import DetalleVenta, MedioPago, Pago, Venta


# ---------------------------------------------------------------- 1.0 Acceso
class SesionSerializer(serializers.Serializer):
    nombre_usuario = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=128, style={"input_type": "password"})


class UsuarioSerializer(serializers.ModelSerializer):
    id_usuario = serializers.IntegerField(source="pk", read_only=True)
    nombre_usuario = serializers.CharField(source="username", max_length=150)
    nombre = serializers.CharField(source="first_name", max_length=150, allow_blank=True, required=False)
    apellido = serializers.CharField(source="last_name", max_length=150, allow_blank=True, required=False)
    activo = serializers.BooleanField(source="is_active", required=False)
    password = serializers.CharField(write_only=True, required=False, style={"input_type": "password"})

    class Meta:
        model = Usuario
        fields = ("id_usuario", "nombre_usuario", "nombre", "apellido", "email", "rol", "activo", "password")

    def validate_nombre_usuario(self, valor):
        valor = valor.strip().lower()
        if Usuario.objects.filter(username__iexact=valor).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError("Ese nombre de usuario ya está en uso.")
        return valor

    def validate_email(self, valor):
        valor = valor.strip().lower()
        if Usuario.objects.filter(email__iexact=valor).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError("Ese correo ya está registrado.")
        return valor

    def validate(self, datos):
        if self.instance is None and not datos.get("password"):
            raise serializers.ValidationError({"password": "Indicá una contraseña."})
        if datos.get("password"):
            candidato = self.instance or Usuario(
                username=datos.get("username", ""), email=datos.get("email", ""),
                first_name=datos.get("first_name", ""), last_name=datos.get("last_name", ""),
            )
            try:
                validate_password(datos["password"], candidato)
            except Exception as e:
                raise serializers.ValidationError({"password": list(getattr(e, "messages", [str(e)]))})
        return datos


# ---------------------------------------------------------------- 5.0 Catálogo
class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ("id_categoria", "nombre", "descripcion", "activa")
        read_only_fields = ("id_categoria",)
        extra_kwargs = {"nombre": {"validators": []}}

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre es obligatorio.")
        if Categoria.objects.filter(nombre__iexact=valor).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError("Ya existe esa categoría.")
        return valor


class ProductoSerializer(serializers.ModelSerializer):
    id_categoria = serializers.PrimaryKeyRelatedField(source="categoria", queryset=Categoria.objects.all())
    categoria = serializers.CharField(source="categoria.nombre", read_only=True)
    en_alerta = serializers.BooleanField(read_only=True)

    class Meta:
        model = Producto
        fields = (
            "id_producto", "codigo_barras", "nombre", "descripcion", "id_categoria", "categoria",
            "unidad_medida", "precio_costo", "precio_venta", "cantidad_actual", "stock_minimo",
            "preventista", "activo", "en_alerta",
        )
        # El stock solo cambia por recepciones, ventas y ajustes (Movimiento_Stock).
        read_only_fields = ("id_producto", "cantidad_actual")
        extra_kwargs = {"codigo_barras": {"validators": []}, "precio_costo": {"required": True}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and not request.user.es_administrador:
            # La Empleada no ve costos (preg. 36).
            self.fields.pop("precio_costo")

    def validate_codigo_barras(self, valor):
        valor = valor.strip().upper()
        if not valor:
            raise serializers.ValidationError("El código de barras es obligatorio.")
        if Producto.objects.filter(codigo_barras__iexact=valor).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError("Ya existe un producto con ese código.")
        return valor

    def validate_id_categoria(self, categoria):
        if not categoria.activa and getattr(self.instance, "categoria_id", None) != categoria.pk:
            raise serializers.ValidationError("La categoría está desactivada.")
        return categoria

    def validate(self, datos):
        costo = datos.get("precio_costo", getattr(self.instance, "precio_costo", None))
        venta = datos.get("precio_venta", getattr(self.instance, "precio_venta", None))
        if costo is not None and venta is not None and venta <= costo:
            raise serializers.ValidationError(
                {"precio_venta": "El precio de venta tiene que ser mayor que el costo."}
            )
        return datos


class HistorialPrecioSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username")

    class Meta:
        model = HistorialPrecio
        fields = ("id_historial_precio", "costo_anterior", "costo_nuevo", "venta_anterior",
                  "venta_nuevo", "usuario", "fecha_hora")


class StockSerializer(serializers.ModelSerializer):
    categoria = serializers.CharField(source="categoria.nombre")
    en_alerta = serializers.BooleanField()

    class Meta:
        model = Producto
        fields = ("id_producto", "codigo_barras", "nombre", "categoria", "unidad_medida",
                  "cantidad_actual", "stock_minimo", "en_alerta")


# ---------------------------------------------------------------- 2.0 y 3.0
class MedioPagoSerializer(serializers.ModelSerializer):
    descripcion = serializers.CharField(source="get_nombre_display", read_only=True)

    class Meta:
        model = MedioPago
        fields = ("id_medio_pago", "nombre", "descripcion", "activo")


class AperturaCajaSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    efectivo_esperado = serializers.SerializerMethodField()

    class Meta:
        model = AperturaCaja
        fields = ("id_apertura_caja", "usuario", "fecha_hora_apertura", "monto_inicial", "estado",
                  "efectivo_esperado")
        read_only_fields = ("id_apertura_caja", "fecha_hora_apertura", "estado")

    def get_efectivo_esperado(self, caja):
        return f"{caja.efectivo_esperado():.2f}"


# ---------------------------------------------------------------- 2.0 Registrar venta (HU-07)
class LineaVentaEntrada(serializers.Serializer):
    id_producto = serializers.IntegerField()
    cantidad = serializers.DecimalField(max_digits=10, decimal_places=3)


class PagoEntrada(serializers.Serializer):
    id_medio_pago = serializers.IntegerField()
    monto = serializers.DecimalField(max_digits=12, decimal_places=2)
    referencia = serializers.CharField(required=False, allow_blank=True, max_length=100, default="")


class VentaEntrada(serializers.Serializer):
    lineas = LineaVentaEntrada(many=True, allow_empty=False,
                               error_messages={"empty": "La venta no tiene productos."})
    pagos = PagoEntrada(many=True, allow_empty=False, required=False, default=list,
                        error_messages={"empty": "Indicá con qué paga el cliente."})
    # Suspender: guarda la venta en espera sin cobrar. id_suspendida: la venta que se retoma.
    suspender = serializers.BooleanField(required=False, default=False)
    id_suspendida = serializers.IntegerField(required=False, allow_null=True, default=None)

    def validate(self, datos):
        if not datos["suspender"] and not datos["pagos"]:
            raise serializers.ValidationError({"pagos": "Indicá con qué paga el cliente."})
        return datos


class VentaEstadoEntrada(serializers.Serializer):
    estado = serializers.ChoiceField(choices=[("CANCELADA", "Cancelada")])


class DetalleVentaSerializer(serializers.ModelSerializer):
    """Sin costo_unitario: la Empleada no ve costos (RN-07)."""

    id_producto = serializers.IntegerField(source="producto_id", read_only=True)
    producto = serializers.CharField(source="producto.nombre", read_only=True)
    codigo_barras = serializers.CharField(source="producto.codigo_barras", read_only=True)
    unidad_medida = serializers.CharField(source="producto.unidad_medida", read_only=True)
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = DetalleVenta
        fields = ("id_detalle_venta", "id_producto", "producto", "codigo_barras", "unidad_medida",
                  "cantidad", "precio_unitario", "subtotal")

    def get_subtotal(self, d):
        return f"{d.subtotal:.2f}"


class PagoSerializer(serializers.ModelSerializer):
    medio_pago = serializers.CharField(source="medio_pago.nombre", read_only=True)

    class Meta:
        model = Pago
        fields = ("id_pago", "medio_pago", "monto", "referencia", "estado")


class VentaSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    detalles = DetalleVentaSerializer(many=True, read_only=True)
    pagos = PagoSerializer(many=True, read_only=True)

    class Meta:
        model = Venta
        fields = ("id_venta", "fecha_hora", "usuario", "total", "estado", "detalles", "pagos")


# ---------------------------------------------------------------- 3.0 Caja (HU-09 y HU-10)
class MovimientoCajaSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)

    class Meta:
        model = MovimientoCaja
        fields = ("id_movimiento_caja", "tipo", "monto", "concepto", "fecha_hora", "usuario")
        read_only_fields = ("id_movimiento_caja", "fecha_hora", "usuario")


class ArqueoEntrada(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=ArqueoCaja.Tipo.choices)
    # Solo para el CIERRE: se vuelve a pedir la contraseña (pedido de la cátedra).
    password = serializers.CharField(required=False, allow_blank=True, write_only=True, trim_whitespace=False)
    efectivo_contado = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class ArqueoSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source="usuario.username", read_only=True)
    diferencia = serializers.SerializerMethodField()

    class Meta:
        model = ArqueoCaja
        fields = ("id_arqueo", "tipo", "efectivo_esperado", "efectivo_contado", "diferencia",
                  "fecha_hora", "usuario")

    def get_diferencia(self, a):
        return f"{a.diferencia:.2f}"


class ClaveEntrada(serializers.Serializer):
    password = serializers.CharField(trim_whitespace=False)


class TransferenciaSerializer(serializers.ModelSerializer):
    """Pago por transferencia para la pantalla de confirmación (3.3)."""

    id_venta = serializers.IntegerField(source="venta.pk", read_only=True)
    total_venta = serializers.DecimalField(source="venta.total", max_digits=12, decimal_places=2, read_only=True)
    vendio = serializers.CharField(source="venta.usuario.username", read_only=True)

    class Meta:
        model = Pago
        fields = ("id_pago", "id_venta", "total_venta", "vendio", "monto", "referencia", "estado", "fecha_hora")


class TransferenciaEntrada(serializers.Serializer):
    estado = serializers.ChoiceField(choices=[("CONFIRMADO", "Confirmado"), ("RECHAZADO", "Rechazado")])
