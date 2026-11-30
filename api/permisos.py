from rest_framework.permissions import BasePermission, SAFE_METHODS


class EsAdministrador(BasePermission):
    """Solo la Dueña (rol ADMINISTRADOR)."""

    message = "Acceso denegado: esta acción es solo para el ADMINISTRADOR."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.es_administrador)


class LecturaOAdministrador(BasePermission):
    """Cualquiera con sesión puede consultar; solo el ADMINISTRADOR modifica."""

    message = "Acceso denegado: esta acción es solo para el ADMINISTRADOR."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or request.user.es_administrador


# Pedido de la cátedra para los sistemas con flujo de caja: la contraseña se pide al
# entrar al módulo de caja y otra vez al cerrarla. La verificación queda en la sesión
# del usuario (no en el navegador) y se borra al cerrar la caja o la sesión.
CLAVE_CAJA = "caja_verificada"


class CajaVerificada(BasePermission):
    """Quien opera la caja confirmó su contraseña al entrar al módulo."""

    message = "Ingresá tu contraseña para entrar a la caja."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.session.get(CLAVE_CAJA) == request.user.pk
        )
