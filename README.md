# Kiosco Azul · Sistema de gestión comercial

Sistema web para un kiosco de barrio: catálogo de productos y categorías, registro de ventas con pago mixto,
caja (apertura, movimientos, transferencias, arqueo y cierre), inventario y reportes con gráficos.

**Grupo 4 · Comisión 2C · Práctica Profesional II · Instituto Superior del Milagro N.º 8207 · 2026**

Integrantes: Cristian Javier Arias Cruz (Scrum Master) · Emiliano López (Product Owner) · Lautaro Naranjo (Developer)

Repositorio: <https://github.com/javoScript25/Kiosco-Azul-Entorno-Web>

| Parte | Tecnología | Dónde corre |
|---|---|---|
| Base de datos | PostgreSQL 17 | Docker |
| Backend: API REST, reglas de negocio, reportes | Django 5.2 + Django REST Framework | Docker · <http://localhost:8000> |
| Frontend: pantallas de venta, caja, inventario, etc. | React 19 + Vite + Bootstrap 5 | Node.js · <http://localhost:5173> |

Esta guía permite instalar y usar el sistema desde cero, sin ayuda. Los comandos son para **PowerShell en Windows**
(en Linux o macOS son iguales en una terminal común).

---

## 1. Qué hay que tener instalado

| Programa | Para qué | Descarga |
|---|---|---|
| **Docker Desktop** (con WSL 2 en Windows) | Levanta Django y PostgreSQL. No hace falta instalar Python ni PostgreSQL. | <https://www.docker.com/products/docker-desktop/> |
| **Node.js 20 LTS o más nuevo** | Levanta las pantallas de React. | <https://nodejs.org/> |
| **Git** | Descargar el código. | <https://git-scm.com/downloads> |
| Un navegador actualizado | Usar el sistema (Chrome, Edge o Firefox). | — |

Recomendado: Windows 10/11 de 64 bits, 8 GB de RAM y 5 GB libres. Docker necesita la virtualización activada en la BIOS.

Para comprobar que todo está instalado, abrí **PowerShell** y ejecutá:

```powershell
docker version          # tiene que mostrar "Client" y "Server" (si falta Server, abrí Docker Desktop)
docker compose version
node --version          # v20 o superior
git --version
```

---

## 2. Descargar el proyecto

```powershell
cd C:\
mkdir Proyectos
cd C:\Proyectos
git clone https://github.com/javoScript25/Kiosco-Azul-Entorno-Web.git kiosco-azul
cd kiosco-azul
```

> Usá una carpeta propia como `C:\Proyectos`. Evitá carpetas sincronizadas con OneDrive.
> Todos los comandos que siguen se ejecutan **dentro de la carpeta del proyecto** (donde está `compose.yaml`),
> salvo los del paso 5, que van en la subcarpeta `frontend`.

---

## 3. Configurar (una sola vez)

El sistema necesita un archivo `.env` con claves propias. Este comando lo genera con un Python que corre dentro de Docker:

```powershell
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace" -w /workspace python:3.12-slim-bookworm python scripts/configurar.py
```

Tiene que decir **«Configuración creada»**. El `.env` tiene contraseñas: **no lo compartas ni lo subas a GitHub**
(ya está excluido en `.gitignore`).

Opcional: si el puerto 8000 ya está ocupado en tu PC, abrí `.env` y cambiá `APP_PORT=8000` por otro, por ejemplo
`APP_PORT=8001`. Las pantallas de React leen ese mismo valor, así que no hay que tocar nada más.

---

## 4. Levantar el backend y la base de datos

```powershell
docker compose up -d --build
```

La primera vez tarda unos minutos: descarga las imágenes, instala las dependencias y crea las tablas de PostgreSQL.
Para ver que terminó:

```powershell
docker compose ps                 # "web" y "db" tienen que figurar como running / healthy
```

Abrí <http://localhost:8000/salud/> en el navegador: tiene que mostrar `{"estado": "ok"}`.

### 4.1 Crear la cuenta de la Dueña (administrador)

```powershell
docker compose exec web python manage.py createsuperuser
```

Pide **usuario** (por ejemplo `duena`), **correo** (puede quedar vacío) y **contraseña** dos veces (no se ve al escribir).
Esa cuenta queda con el rol ADMINISTRADOR (la Dueña).

### 4.2 Cargar los datos de prueba

Dos comandos. Todos los datos son ficticios.

```powershell
# Catálogo, medios de pago, stock inicial, un turno de caja abierto y la cuenta de la Empleada.
# Reemplazá "duena" por el usuario que creaste en el paso 4.1.
docker compose exec web python manage.py cargar_demo --usuario duena --con-empleada

# Dos meses de ventas, cierres de caja y ajustes de stock, para ver los reportes y gráficos.
docker compose exec web python manage.py verificar_reportes
```

El primer comando muestra **una sola vez** la contraseña del usuario `empleada`: anotala.
Si te la olvidás, cambiala con:

```powershell
docker compose exec web python manage.py changepassword empleada
```

Para borrar solo los datos del segundo comando (no toca nada real): `docker compose exec web python manage.py verificar_reportes --borrar`.

---

## 5. Levantar las pantallas (frontend React)

Abrí una **segunda terminal PowerShell** (la primera puede quedar libre) y ejecutá:

```powershell
cd C:\Proyectos\kiosco-azul\frontend
npm install        # solo la primera vez
npm run dev
```

Dejá esa terminal abierta mientras uses el sistema. Tiene que mostrar `Local: http://localhost:5173/`.

> Si PowerShell responde *«la ejecución de scripts está deshabilitada»* (error `UnauthorizedAccess`), usá
> `npm.cmd install` y `npm.cmd run dev`, o habilitalo una vez con
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

---

## 6. Ingresar al sistema

| Dirección | Qué tiene |
|---|---|
| **<http://localhost:5173>** | Aplicación principal (React): Inicio, **Vender**, **Caja**, Productos y stock, Inventario, Categorías, Reportes y Usuarios. |
| **<http://localhost:8000>** | Páginas de Django: Inicio con gráficos, **Reportes** con gráficos y descarga en Excel y PDF, y Tablas del sistema (`/admin/`). |

(Si cambiaste `APP_PORT`, usá ese número en lugar de 8000.)

Las dos usan la misma base de datos y la misma sesión: si iniciás sesión en una, ya estás adentro en la otra.

| Usuario | Rol | Contraseña |
|---|---|---|
| El que creaste en el paso 4.1 (por ejemplo `duena`) | ADMINISTRADOR (la Dueña): ve todo, cambia precios, inventario, reportes y usuarios | La que elegiste |
| `empleada` | OPERADOR (la Empleada): vende, opera la caja y consulta productos | La que mostró `cargar_demo` |

Seguridad: después de **cinco contraseñas incorrectas** el usuario queda bloqueado 15 minutos. Para desbloquearlo antes:
`docker compose exec web python manage.py axes_reset`.

---

## 7. Recorrido para probar el sistema

1. **Catálogo** (Dueña): *Productos y stock* → crear o editar un producto. El sistema rechaza un precio de venta menor o igual al costo.
2. **Caja**: *Caja* → el sistema pide la **contraseña** para entrar. `cargar_demo` deja un turno abierto; si no hay, abrila con un monto inicial (por ejemplo 20000).
3. **Venta**: *Vender* → leé o escribí un producto (por ejemplo `alfajor` o `KA-001`) y Enter, ajustá la cantidad, elegí el medio de pago y **Confirmar venta**. Muestra el vuelto.
   - **Suspender** deja la venta en espera sin cobrar; después se **retoma** desde *Ventas en espera*.
   - Las transferencias quedan **pendientes**: se confirman o rechazan en *Caja → Transferencias por confirmar*.
4. **Cierre de caja**: *Caja* → cargá el efectivo contado → **Cerrar caja** → vuelve a pedir la contraseña → planilla del turno.
5. **Inventario** (Dueña): recepción de mercadería y ajustes de stock con motivo.
6. **Reportes** (Dueña): <http://localhost:8000/reportes/> → ventas, ganancias, más vendidos, caja y stock, con gráficos y descarga en Excel o PDF.

Reglas que el sistema rechaza y conviene mostrar: vender sin caja abierta, vender más que el stock, cantidad con decimales en un
producto por unidad, precio menor al costo, la Empleada intentando ver costos o reportes.

---

## 8. Pruebas automáticas

```powershell
docker compose exec web python manage.py test
```

Tiene que terminar en `OK` (73 pruebas de las reglas de negocio y de la API).

---

## 9. Apagar y volver a encender

```powershell
docker compose down        # apaga (los datos quedan guardados)
docker compose up -d       # vuelve a encender
```

Y en la terminal del frontend: `Ctrl + C` para apagar, `npm run dev` para volver a encender.

> **Nunca** uses `docker compose down -v`: la `-v` borra el volumen de la base de datos con todos los datos.

---

## 10. Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `POSTGRES_PASSWORD ... Primero genera .env` | Falta el paso 3. |
| La pantalla de React dice «No hay conexión con el servidor» | Docker no está encendido: abrí Docker Desktop y ejecutá `docker compose up -d`. |
| `port is already allocated` al levantar Docker | Otro programa usa el 8000: cambiá `APP_PORT` en `.env` (paso 3) y volvé a ejecutar `docker compose up -d`. |
| `Port 5173 is already in use` | Ya hay otro `npm run dev` abierto: cerralo con `Ctrl + C`. |
| No puedo entrar, la contraseña es correcta | El usuario está bloqueado por intentos fallidos: `docker compose exec web python manage.py axes_reset`. |
| Cambié el código de Python y no se ve | `docker compose up -d --build`. |
| Quiero ver errores del servidor | `docker compose logs -f web` (salir con `Ctrl + C`). |

---

## 11. Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `api/` | API REST (Django REST Framework): rutas `/api/...`, permisos por rol y pruebas de la API. |
| `cuentas/` | Usuarios, roles, inicio de sesión y solicitud de cuenta con aprobación. |
| `catalogo/` | Productos, categorías e historial de precios. |
| `ventas/` | Venta, detalle, pagos y medios de pago. |
| `caja/` | Apertura, movimientos, arqueos y cierre. |
| `inventario/` | Recepción de mercadería, ajustes y movimientos de stock. |
| `reportes/` | Reportes con gráficos y exportación a Excel y PDF. |
| `inicio/` | Inicio de Django y comando `cargar_demo`. |
| `frontend/` | Aplicación React (pantallas). |
| `templates/`, `static/` | Plantillas HTML y estilos de las páginas de Django. |
| `docs/` | Guías de la plantilla de la cátedra y diagramas del informe (`docs/diagramas`, archivos `.drawio`). |

Las reglas de negocio están en los `services.py` de cada aplicación y se prueban en sus `tests.py`.
