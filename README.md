# ParkUPS – Entregable 3
## Sistema distribuido de parqueaderos con Docker, Docker Compose y PostgreSQL

ParkUPS es un sistema distribuido de gestión y monitoreo de parqueaderos que permite controlar entradas y salidas de vehículos, consultar la ocupación de las zonas y administrar las garitas.

En este Entregable 3 se incorporó la contenerización de los componentes mediante Docker, la orquestación con Docker Compose y la persistencia de eventos mediante PostgreSQL 16.

El proyecto conserva la arquitectura desarrollada en los entregables anteriores y permite desplegar los servicios mediante un único comando.

---

## 1. Arquitectura y servicios

El sistema está compuesto por cinco servicios principales:

| Servicio | Responsabilidad |
|---|---|
| `central` | Coordina el parqueadero, procesa entradas y salidas, controla las zonas y distribuye actualizaciones. |
| `garita` | Simula los puntos de acceso vehicular y genera eventos de entrada y salida. |
| `panel` | Muestra la ocupación de las zonas, el estado de las garitas y las métricas de comunicación UDP. |
| `admin` | Permite consultar el estado del parqueadero y ejecutar operaciones administrativas. |
| `db` | Almacena el historial de eventos en PostgreSQL 16. |

### 1.1 Comunicación y puertos

| Puerto | Protocolo | Función | Exposición |
|---|---|---|---|
| 5000 | TCP | Comunicación de garitas con el servidor central | Interno |
| 5001 | TCP | Consultas y operaciones del administrador | Publicado |
| 6000 | UDP | Comunicación con paneles y mensajes UDP | Publicado |
| 5432 | TCP | Conexión con PostgreSQL | Interno |

Los servicios utilizan una red propia de Docker Compose y resolución DNS mediante los nombres `central` y `db`, sin depender de direcciones IP fijas.

---

## 2. Estructura del proyecto

```text
ParkUPS_E3/
├── admin/
│   ├── Dockerfile
│   └── cliente.py
├── central/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── servidor.py
├── comun/
│   └── protocolo.py
├── db/
│   └── init/
│       └── 01-create-events.sql
├── garita/
│   ├── Dockerfile
│   └── simulador.py
├── panel/
│   ├── Dockerfile
│   └── cliente.py
├── .dockerignore
├── .env.example
├── .gitignore
├── compose.yaml
├── prueba_zona_llena.py
└── README.md
```

Cada componente dispone de su propio Dockerfile y reutiliza el módulo compartido `comun/`.

---

## 3. Tecnologías y decisiones de implementación

- Python 3.12.
- Docker y Docker Compose.
- PostgreSQL 16 Alpine.
- Comunicación TCP y UDP.
- Red bridge de Docker.
- Volumen nombrado para persistencia.
- Variables de entorno para configuración.

Se utilizaron imágenes base `python:3.12-slim` y usuarios sin privilegios administrativos para los contenedores de aplicación.

El archivo `.dockerignore` evita copiar archivos innecesarios al contexto de construcción y `.gitignore` protege archivos locales como `.env` y las cachés de Python.

---

## 4. Requisitos previos

- Docker Desktop instalado y en ejecución en Windows.
- Docker Engine.
- Docker Compose.

---

## 5. Instalación y despliegue

### 5.1 Clonar el repositorio

```bash
git clone https://github.com/alexispenafielgomez-del/ParkUPS_E3.git
cd ParkUPS_E3
```

### 5.2 Configurar variables de entorno

Crear el archivo `.env` a partir de la plantilla:

**Windows PowerShell:**

```powershell
Copy-Item .env.example .env
```

**Linux:**

```bash
cp .env.example .env
```

Revisar las variables de entorno y configurar las credenciales locales de PostgreSQL.

El archivo `.env` no se publica en GitHub. Se incluye `.env.example` como plantilla de configuración.

### 5.3 Construir e iniciar todos los servicios

Ejecutar desde la raíz del proyecto:

```bash
docker compose up -d --build
```

Este comando construye las imágenes e inicia el entorno completo.

### 5.4 Comprobar el despliegue

```bash
docker compose ps
```

Consultar los registros:

```bash
docker compose logs -f
```

Consultar únicamente el servidor central:

```bash
docker compose logs -f central
```

Consultar el panel:

```bash
docker compose logs -f panel
```

---

## 6. Uso del administrador (admin)

El administrador se ejecuta bajo demanda mediante `docker compose run --rm`.

### Consultar el estado general

```bash
docker compose run --rm admin CONSULTAR
```

### Consultar una zona específica

```bash
docker compose run --rm admin CONSULTAR A
```

También se pueden consultar las zonas B y C.

### Bloquear una zona

```bash
docker compose run --rm admin BLOQUEAR A
```

### Desbloquear una zona

```bash
docker compose run --rm admin DESBLOQUEAR A
```

### Consultar el historial de eventos

```bash
docker compose run --rm admin HISTORIAL 10
```

### Modo interactivo

```bash
docker compose run --rm admin
```

En el modo interactivo se pueden ingresar los comandos administrativos disponibles.

---

## 7. Uso del panel de monitoreo

El panel recibe las actualizaciones del servidor central mediante UDP.

### Consultar el panel dentro de Docker

```bash
docker compose logs -f --tail=40 panel
```

El panel permite observar:

- Ocupación de las zonas A, B y C.
- Estado de las garitas conectadas.
- Mensajes UDP recibidos.
- Mensajes perdidos.
- Mensajes atrasados o duplicados.
- Renovación de la suscripción cuando se detecta inactividad.

### Ejecutar un panel externo desde Windows PowerShell

Si se utiliza Python en el equipo anfitrión y están instaladas las dependencias correspondientes:

```powershell
$env:PANEL_HOST="127.0.0.1"
$env:PORT_UDP="6000"
python -m panel.cliente
```

El puerto UDP 6000 debe estar publicado por Docker Compose.

---

## 8. Base de datos e historial de eventos

El servicio `db` utiliza PostgreSQL 16 Alpine.

El script de inicialización se encuentra en:

```text
db/init/01-create-events.sql
```

Este script crea la estructura necesaria para almacenar los eventos del parqueadero.

El servidor central registra eventos aceptados (ACK) y rechazados (NACK), conservando información como:

- Identificador del evento.
- Identificador de la garita.
- Placa del vehículo.
- Tipo de vehículo.
- Zona.
- Tipo de evento.
- Fecha y hora.
- Resultado de la operación.
- Motivo del rechazo, cuando corresponde.

La tabla de eventos utiliza una restricción de unicidad para evitar duplicaciones del mismo identificador de evento.

### Consultar directamente PostgreSQL

```bash
docker compose exec db psql -U parkups_user -d parkups -c "SELECT resultado, tipo_evento, COUNT(*) FROM eventos GROUP BY resultado, tipo_evento;"
```

---

## 9. Pruebas operativas realizadas

### 9.1 Escalamiento horizontal de garitas

Iniciar tres instancias:

```bash
docker compose up -d --scale garita=3
```

Comprobar:

```bash
docker compose ps
```

Reducir a dos instancias:

```bash
docker compose up -d --scale garita=2
```

Se verificó que las instancias activas se identificaran individualmente y que la garita retirada dejara de aparecer como activa en el monitoreo.

### 9.2 Prueba de comunicación y registro de eventos

Se generaron eventos de entrada y salida desde las garitas y se verificó su registro en PostgreSQL.

También se realizaron consultas mediante el administrador para comprobar el historial y los resultados de las operaciones.

### 9.3 Reinicio del servidor central

Ejecutar:

```bash
docker compose restart central
```

Se comprobó la reconexión de los servicios y la recuperación del estado del parqueadero desde la base de datos.

### 9.4 Prueba de pérdida UDP

Se configuró la variable `PERDIDA=0.2` para simular pérdida de mensajes UDP.

Se observaron los contadores de mensajes perdidos y de mensajes atrasados o duplicados en el panel.

Para regresar a la configuración normal, se estableció `PERDIDA=0.0` en el archivo `.env` y se recreó el servicio central para aplicar la configuración.

### 9.5 Prueba de persistencia

Se verificó que los eventos almacenados en PostgreSQL permanecieran después de detener y volver a iniciar los contenedores sin eliminar el volumen.

Comandos utilizados:

```bash
docker compose down
docker compose up -d --scale garita=2
```

En la prueba documentada, el total se mantuvo en **4198 eventos antes y después** del reinicio.

**Importante:** no utilizar `docker compose down -v` cuando se desea conservar el historial, ya que la opción `-v` elimina los volúmenes.

---

## 10. Comparación de imágenes Docker (D6)

Se compararon dos imágenes base para el servidor central, utilizando el mismo código y dependencias:

| Métrica | python:3.12-slim | python:3.12 |
|---|---:|---:|
| Tamaño de contenido | 48 MB | 422 MB |
| Uso de disco | 196 MB | 1.64 GB |
| Tiempo de construcción | 7.20 s | 18.59 s |

La imagen `python:3.12-slim` presentó un tamaño y un tiempo de construcción considerablemente menores.

Por esta razón se seleccionó como imagen base para los servicios Python del proyecto.

---

## 11. Detener el sistema

Detener y eliminar los contenedores sin borrar los datos persistentes:

```bash
docker compose down
```

Eliminar también los volúmenes y los datos almacenados:

```bash
docker compose down -v
```

**Advertencia:** el segundo comando elimina los datos persistentes de PostgreSQL. Utilizarlo únicamente cuando se desee realizar una limpieza completa.

---

## 12. Repositorio

Código fuente del proyecto:

https://github.com/alexispenafielgomez-del/ParkUPS_E3

---

## 13. Autores

Proyecto académico desarrollado para la asignatura Sistemas Distribuidos.
Nombre: Alexis Joel Peñafiel Gomez 
Universidad Politécnica Salesiana  
Carrera de Computación  
Periodo académico 2026–2027
