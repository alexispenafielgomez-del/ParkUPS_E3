
import socket
import threading
import argparse
import time
import random
import os
import psycopg

from comun.protocolo import (
    enviar_tcp,
    recibir_tcp,
    enviar_udp,
    recibir_udp
)


# ==========================================
# ESTADO DEL PARQUEADERO
# ==========================================

zonas = {
    "A": {"capacidad": 80, "ocupados": 0, "bloqueada": False},
    "B": {"capacidad": 200, "ocupados": 0, "bloqueada": False},
    "C": {"capacidad": 40, "ocupados": 0, "bloqueada": False}
}

historial = []
garitas = {}
paneles = []

# Placas registradas por zona.
vehiculos_por_zona = {
    "A": {},
    "B": {},
    "C": {}
}

# Respuestas de eventos procesados.
eventos_procesados = {}

secuencia = 0
lock = threading.Lock()
perdida_udp = 0.0


# ==========================================
# CONEXION CON POSTGRESQL
# ==========================================

def conectar_db():

    return psycopg.connect(
        host=os.getenv("DB_HOST", "db"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "parkups"),
        user=os.getenv("DB_USER", "parkups_user"),
        password=os.getenv("DB_PASSWORD", "parkups_local_2026"),
        connect_timeout=5
    )


def guardar_evento_db(evento):

    with conectar_db() as conexion:

        with conexion.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO eventos (
                    id_evento,
                    garita_id,
                    placa,
                    tipo_vehiculo,
                    zona_id,
                    tipo_evento,
                    timestamp_evento,
                    resultado,
                    motivo
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_evento) DO NOTHING
                """,
                (
                    evento["id_evento"],
                    evento["garita_id"],
                    evento["placa"],
                    evento["tipo_vehiculo"],
                    evento["zona_id"],
                    evento["tipo_evento"],
                    evento["timestamp"],
                    evento["resultado"],
                    evento.get("motivo")
                )
            )


def consultar_historial_db(cantidad):

    with conectar_db() as conexion:

        with conexion.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    id_evento,
                    garita_id,
                    placa,
                    tipo_vehiculo,
                    zona_id,
                    tipo_evento,
                    timestamp_evento,
                    resultado,
                    motivo
                FROM eventos
                ORDER BY registrado_en DESC
                LIMIT %s
                """,
                (cantidad,)
            )

            columnas = [columna.name for columna in cursor.description]

            return [
                dict(zip(columnas, fila))
                for fila in cursor.fetchall()
            ]



def consultar_evento_db(evento_id):

    with conectar_db() as conexion:

        with conexion.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    id_evento,
                    resultado,
                    motivo,
                    placa,
                    zona_id
                FROM eventos
                WHERE id_evento = %s
                """,
                (evento_id,)
            )

            fila = cursor.fetchone()

            if fila is None:
                return None

            return {
                "id_evento": fila[0],
                "tipo": fila[1],
                "motivo": fila[2],
                "placa": fila[3],
                "zona": fila[4]
            }



def recuperar_ocupacion_db():

    with conectar_db() as conexion:

        with conexion.cursor() as cursor:

            cursor.execute(
                """
                SELECT DISTINCT ON (placa)
                    placa,
                    tipo_vehiculo,
                    garita_id,
                    zona_id,
                    tipo_evento,
                    timestamp_evento
                FROM eventos
                WHERE resultado = 'ACK'
                ORDER BY placa, registrado_en DESC, id DESC
                """
            )

            registros = cursor.fetchall()

    with lock:

        for zona in zonas:
            zonas[zona]["ocupados"] = 0
            vehiculos_por_zona[zona].clear()

        for registro in registros:

            placa, tipo_vehiculo, garita, zona, movimiento, timestamp = registro

            if movimiento == "ENTRADA" and zona in zonas:

                vehiculos_por_zona[zona][placa] = {
                    "tipo_vehiculo": tipo_vehiculo,
                    "garita_entrada": garita,
                    "timestamp_entrada": timestamp
                }

                zonas[zona]["ocupados"] += 1

    print("Ocupación recuperada desde PostgreSQL.")

    for nombre, datos in zonas.items():
        print(
            f"Zona {nombre}: "
            f"{datos['ocupados']} vehículos ocupando espacios."
        )

# ==========================================
# CONSTRUIR ESTADO
# ==========================================

def obtener_estado(zona_solicitada=None, actualizar_secuencia=False):

    global secuencia

    with lock:

        if actualizar_secuencia:
            secuencia += 1

        estado = {
            "tipo": "ESTADO",
            "seq": secuencia,
            "zonas": {},
            "garitas": {}
        }

        for nombre, datos in zonas.items():

            if zona_solicitada and nombre != zona_solicitada:
                continue

            estado["zonas"][nombre] = {
                "capacidad": datos["capacidad"],
                "ocupados": datos["ocupados"],
                "libres": datos["capacidad"] - datos["ocupados"],
                "bloqueada": datos["bloqueada"]
            }

        for nombre, datos in garitas.items():
            estado["garitas"][nombre] = datos["estado"]

        return estado


# ==========================================
# NOTIFICAR PANELES
# ==========================================

def notificar_paneles():

    estado = obtener_estado(actualizar_secuencia=True)

    with lock:
        destinos = list(paneles)

    for destino in destinos:

        if random.random() < perdida_udp:
            print("Paquete UDP perdido por simulación:", destino)
            continue

        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        try:
            enviar_udp(udp, estado, destino)

        except OSError as error:
            print("Error notificando al panel:", error)

        finally:
            udp.close()


# ==========================================
# PROCESAR EVENTOS DE GARITAS
# ==========================================

def procesar_evento(evento):

    evento_id = evento.get("id_evento")
    garita = evento.get("garita_id", evento.get("garita"))
    zona = evento.get("zona_id", evento.get("zona"))
    movimiento = evento.get("tipo_evento", evento.get("mov"))
    placa = evento.get("placa")
    tipo_vehiculo = evento.get("tipo_vehiculo")
    timestamp = evento.get("timestamp", evento.get("ts"))

    # ==========================================
    # VALIDAR DATOS
    # ==========================================

    if not evento_id:
        return {"tipo": "ERROR", "motivo": "ID_EVENTO_REQUERIDO"}

    if not garita:
        return {"tipo": "ERROR", "motivo": "GARITA_REQUERIDA"}

    if zona not in zonas:
        return {"tipo": "ERROR", "motivo": "ZONA_NO_EXISTE"}

    if not isinstance(placa, str) or not placa.strip():
        return {"tipo": "ERROR", "motivo": "PLACA_INVALIDA"}

    if not isinstance(tipo_vehiculo, str) or not tipo_vehiculo.strip():
        return {"tipo": "ERROR", "motivo": "TIPO_VEHICULO_REQUERIDO"}

    if not timestamp:
        return {"tipo": "ERROR", "motivo": "TIMESTAMP_REQUERIDO"}

    placa = placa.strip().upper()
    tipo_vehiculo = tipo_vehiculo.strip().upper()

    if movimiento not in ("ENTRADA", "SALIDA"):
        return {"tipo": "ERROR", "motivo": "MOVIMIENTO_INVALIDO"}

    cambio = False

    with lock:

        # ==========================================
        # COMPROBAR EVENTO EN MEMORIA
        # ==========================================

        if evento_id in eventos_procesados:

            respuesta = dict(eventos_procesados[evento_id])
            respuesta["duplicado"] = True

            return respuesta

        # ==========================================
        # COMPROBAR EVENTO EN POSTGRESQL
        # ==========================================

        try:

            evento_existente = consultar_evento_db(evento_id)

        except psycopg.Error as error:

            print("Error consultando evento en PostgreSQL:", error)

            return {
                "tipo": "ERROR",
                "motivo": "ERROR_CONSULTANDO_EVENTO"
            }

        if evento_existente is not None:

            respuesta = {
                "tipo": evento_existente["tipo"],
                "motivo": evento_existente["motivo"],
                "placa": evento_existente["placa"],
                "zona": evento_existente["zona"],
                "id_evento": evento_id,
                "duplicado": True
            }

            eventos_procesados[evento_id] = dict(respuesta)

            return respuesta

        # ==========================================
        # PROCESAR ENTRADA O SALIDA
        # ==========================================

        datos = zonas[zona]

        if movimiento == "ENTRADA":

            ya_ingresado = any(
                placa in vehiculos
                for vehiculos in vehiculos_por_zona.values()
            )

            if ya_ingresado:

                respuesta = {
                    "tipo": "NACK",
                    "motivo": "VEHICULO_YA_INGRESADO",
                    "placa": placa
                }

            elif datos["bloqueada"]:

                respuesta = {
                    "tipo": "NACK",
                    "motivo": "ZONA_BLOQUEADA",
                    "zona": zona
                }

            elif datos["ocupados"] >= datos["capacidad"]:

                respuesta = {
                    "tipo": "NACK",
                    "motivo": "ZONA_LLENA",
                    "zona": zona,
                    "libres": 0
                }

            else:

                respuesta = {
                    "tipo": "ACK",
                    "motivo": "ENTRADA_ACEPTADA",
                    "placa": placa,
                    "zona": zona,
                    "id_evento": evento_id
                }

                cambio = True

        else:

            if placa not in vehiculos_por_zona[zona]:

                respuesta = {
                    "tipo": "NACK",
                    "motivo": "VEHICULO_NO_REGISTRADO_EN_ZONA",
                    "placa": placa,
                    "zona": zona
                }

            else:

                respuesta = {
                    "tipo": "ACK",
                    "motivo": "SALIDA_ACEPTADA",
                    "placa": placa,
                    "zona": zona,
                    "id_evento": evento_id
                }

                cambio = True

        # ==========================================
        # PREPARAR REGISTRO
        # ==========================================

        registro_evento = {
            "id_evento": evento_id,
            "garita_id": garita,
            "placa": placa,
            "tipo_vehiculo": tipo_vehiculo,
            "zona_id": zona,
            "tipo_evento": movimiento,
            "timestamp": timestamp,
            "resultado": respuesta["tipo"],
            "motivo": respuesta.get("motivo")
        }

        # ==========================================
        # GUARDAR EN POSTGRESQL
        # ==========================================

        try:

            guardar_evento_db(registro_evento)

        except psycopg.Error as error:

            print("Error guardando evento en PostgreSQL:", error)

            return {
                "tipo": "ERROR",
                "motivo": "ERROR_GUARDANDO_EVENTO"
            }

        # ==========================================
        # ACTUALIZAR OCUPACION
        # ==========================================

        if cambio:

            if movimiento == "ENTRADA":

                datos["ocupados"] += 1

                vehiculos_por_zona[zona][placa] = {
                    "tipo_vehiculo": tipo_vehiculo,
                    "garita_entrada": garita,
                    "timestamp_entrada": timestamp
                }

            else:

                vehiculos_por_zona[zona].pop(placa)
                datos["ocupados"] -= 1

        # ==========================================
        # ACTUALIZAR HISTORIAL EN MEMORIA
        # ==========================================

        eventos_procesados[evento_id] = dict(respuesta)

        historial.append(registro_evento)

    # ==========================================
    # NOTIFICAR PANELES
    # ==========================================

    if cambio:
        notificar_paneles()

    return respuesta

# ==========================================
# SERVIDOR TCP PARA GARITAS
# ==========================================

def atender_garita(conexion, direccion):

    print("Garita conectada:", direccion)

    try:

        while True:

            evento = recibir_tcp(conexion)

            if evento.get("tipo") != "EVENTO":

                enviar_tcp(conexion, {
                    "tipo": "ERROR",
                    "motivo": "MENSAJE_INVALIDO"
                })

                continue

            respuesta = procesar_evento(evento)

            enviar_tcp(conexion, respuesta)

            print("\nEvento recibido:", evento)
            print("Respuesta enviada:", respuesta)

    except (ConnectionError, OSError, ValueError) as error:
        print("Garita desconectada:", direccion, error)

    finally:
        conexion.close()


def iniciar_tcp_garitas(host, puerto):

    servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    servidor.setsockopt(
        socket.SOL_SOCKET,
        socket.SO_REUSEADDR,
        1
    )

    servidor.bind((host, puerto))
    servidor.listen()

    print(f"TCP garitas escuchando en {host}:{puerto}")

    while True:

        conexion, direccion = servidor.accept()

        hilo = threading.Thread(
            target=atender_garita,
            args=(conexion, direccion),
            daemon=True
        )

        hilo.start()


# ==========================================
# ADMINISTRACION TCP
# ==========================================


def procesar_comando_admin(comando):

    tipo = comando.get("tipo")
    zona = comando.get("zona")

    if tipo == "CONSULTAR":

        if zona and zona not in zonas:
            return {
                "tipo": "ERROR",
                "motivo": "ZONA_NO_EXISTE"
            }

        return obtener_estado(zona)

    elif tipo == "CAPACIDAD":

        capacidad = comando.get("capacidad")

        if zona not in zonas:
            return {
                "tipo": "ERROR",
                "motivo": "ZONA_NO_EXISTE"
            }

        if not isinstance(capacidad, int) or capacidad <= 0:
            return {
                "tipo": "ERROR",
                "motivo": "CAPACIDAD_INVALIDA"
            }

        with lock:

            if capacidad < zonas[zona]["ocupados"]:
                return {
                    "tipo": "ERROR",
                    "motivo": "CAPACIDAD_MENOR_A_OCUPACION_ACTUAL"
                }

            zonas[zona]["capacidad"] = capacidad

        notificar_paneles()

        return {
            "tipo": "ACK",
            "motivo": "CAPACIDAD_ACTUALIZADA",
            "zona": zona,
            "capacidad": capacidad
        }

    elif tipo in ("BLOQUEAR", "DESBLOQUEAR"):

        if zona not in zonas:
            return {
                "tipo": "ERROR",
                "motivo": "ZONA_NO_EXISTE"
            }

        with lock:
            zonas[zona]["bloqueada"] = (tipo == "BLOQUEAR")

        notificar_paneles()

        return {
            "tipo": "ACK",
            "motivo": "ZONA_BLOQUEADA" if tipo == "BLOQUEAR"
                      else "ZONA_DESBLOQUEADA",
            "zona": zona
        }

    elif tipo == "HISTORIAL":

        cantidad = comando.get("cantidad")

        if not isinstance(cantidad, int) or cantidad <= 0:
            return {
                "tipo": "ERROR",
                "motivo": "CANTIDAD_INVALIDA"
            }

        try:

            eventos = consultar_historial_db(cantidad)

            return {
                "tipo": "HISTORIAL",
                "eventos": eventos
            }

        except psycopg.Error as error:

            print("Error consultando PostgreSQL:", error)

            return {
                "tipo": "ERROR",
                "motivo": "ERROR_BASE_DE_DATOS"
            }

    return {
        "tipo": "ERROR",
        "motivo": "COMANDO_NO_RECONOCIDO"
    }


def atender_administrador(conexion, direccion):

    print("Administrador conectado:", direccion)

    try:

        comando = recibir_tcp(conexion)
        respuesta = procesar_comando_admin(comando)

        enviar_tcp(conexion, respuesta)

        print("Comando administrativo:", comando)
        print("Respuesta administrativa:", respuesta)

    except (ConnectionError, OSError, ValueError) as error:
        print("Error de administrador:", error)

    finally:
        conexion.close()


def iniciar_tcp_admin(host, puerto):

    servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    servidor.setsockopt(
        socket.SOL_SOCKET,
        socket.SO_REUSEADDR,
        1
    )

    servidor.bind((host, puerto))
    servidor.listen()

    print(f"TCP administracion escuchando en {host}:{puerto}")

    while True:

        conexion, direccion = servidor.accept()

        hilo = threading.Thread(
            target=atender_administrador,
            args=(conexion, direccion),
            daemon=True
        )

        hilo.start()





# ==========================================
# SERVIDOR UDP
# ==========================================

def iniciar_udp(host, puerto):

    servidor = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    servidor.bind((host, puerto))

    print(f"UDP escuchando en {host}:{puerto}")

    while True:

        try:

            mensaje, direccion = recibir_udp(servidor)

            tipo = mensaje.get("tipo")

            if tipo == "LATIDO":

                nombre = mensaje.get("garita_id", mensaje.get("garita"))

                if not nombre:
                    continue

                cambio = False

                with lock:

                    estado_anterior = garitas.get(nombre, {}).get("estado")

                    garitas[nombre] = {
                        "ultimo_latido": time.time(),
                        "estado": "ACTIVA"
                    }

                    if estado_anterior != "ACTIVA":
                        cambio = True

                if cambio:
                    print("Garita activa:", nombre)
                    notificar_paneles()

            elif tipo == "SUSCRIBIR":

                with lock:

                    if direccion not in paneles:
                        paneles.append(direccion)

                print("Panel suscrito:", direccion)

                estado = obtener_estado(actualizar_secuencia=True)

                enviar_udp(servidor, estado, direccion)

        except (ValueError, OSError) as error:
            print("Error UDP:", error)


# ==========================================
# VIGILAR GARITAS
# ==========================================

def vigilar_garitas(intervalo):

    while True:

        time.sleep(1)
        cambio = False

        with lock:

            for nombre, datos in garitas.items():

                tiempo_sin_latido = (
                    time.time() - datos["ultimo_latido"]
                )

                if tiempo_sin_latido > intervalo * 3:

                    if datos["estado"] != "INACTIVA":

                        datos["estado"] = "INACTIVA"
                        cambio = True

                        print("Garita inactiva:", nombre)

        if cambio:
            notificar_paneles()


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================


def main():

    global perdida_udp

    parser = argparse.ArgumentParser(
        description="Servidor central ParkUPS"
    )

    parser.add_argument(
        "--host",
        default=os.getenv("CENTRAL_HOST", "0.0.0.0")
    )

    parser.add_argument(
        "--port-tcp",
        type=int,
        default=int(os.getenv("PORT_TCP", "5000"))
    )

    parser.add_argument(
        "--port-udp",
        type=int,
        default=int(os.getenv("PORT_UDP", "6000"))
    )

    parser.add_argument(
        "--port-admin",
        type=int,
        default=int(os.getenv("PORT_ADMIN", "5001"))
    )

    parser.add_argument(
        "--intervalo",
        type=int,
        default=int(os.getenv("INTERVALO", "2"))
    )

    parser.add_argument(
        "--perdida",
        type=float,
        default=float(os.getenv("PERDIDA", "0.0"))
    )

    args = parser.parse_args()

    # ==========================================
    # VALIDACIONES
    # ==========================================

    if not 0 <= args.perdida <= 1:
        parser.error("--perdida debe estar entre 0 y 1")

    if args.intervalo <= 0:
        parser.error("--intervalo debe ser mayor que cero")

    puertos = [
        args.port_tcp,
        args.port_udp,
        args.port_admin
    ]

    if any(p <= 0 or p > 65535 for p in puertos):
        parser.error("Los puertos deben estar entre 1 y 65535")

    if len(set(puertos)) != 3:
        parser.error("Los tres puertos deben ser diferentes")

    # ==========================================
    # CONEXION CON POSTGRESQL
    # ==========================================

    print("Conectando con PostgreSQL...")

    try:

        with conectar_db() as conexion:
            conexion.execute("SELECT 1")

        print("Conexión con PostgreSQL establecida.")

        # Recuperar ocupación anterior.
        recuperar_ocupacion_db()

    except psycopg.Error as error:

        parser.error(
            f"No se pudo conectar o recuperar datos de PostgreSQL: {error}"
        )

    perdida_udp = args.perdida

    # ==========================================
    # INICIAR SERVICIOS
    # ==========================================

    hilos = [
        threading.Thread(
            target=iniciar_tcp_garitas,
            args=(args.host, args.port_tcp),
            daemon=True
        ),
        threading.Thread(
            target=iniciar_tcp_admin,
            args=(args.host, args.port_admin),
            daemon=True
        ),
        threading.Thread(
            target=iniciar_udp,
            args=(args.host, args.port_udp),
            daemon=True
        ),
        threading.Thread(
            target=vigilar_garitas,
            args=(args.intervalo,),
            daemon=True
        )
    ]

    for hilo in hilos:
        hilo.start()

    # ==========================================
    # INFORMACION DEL SERVIDOR
    # ==========================================

    print("\n======================================")
    print("       PARKUPS - SERVIDOR CENTRAL")
    print("======================================")
    print(f"TCP Garitas:        {args.port_tcp}")
    print(f"UDP Paneles:        {args.port_udp}")
    print(f"TCP Administracion: {args.port_admin}")
    print(f"Intervalo latidos:  {args.intervalo} segundos")
    print(f"Perdida UDP:        {perdida_udp * 100:.0f}%")
    print("======================================")
    print("Presiona CTRL + C para detener.\n")

    try:

        while True:
            time.sleep(1)

    except KeyboardInterrupt:

        print("\nServidor central detenido.")


if __name__ == "__main__":
    main()
