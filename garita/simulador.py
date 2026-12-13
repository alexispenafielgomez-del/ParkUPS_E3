
import socket
import argparse
import time
import random
import threading
import uuid
import os

from datetime import datetime, timezone

from comun.protocolo import enviar_tcp, recibir_tcp, enviar_udp


# ==========================================
# GENERACION DE PLACAS
# ==========================================

def generar_placa():

    letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    numeros = "0123456789"

    return (
        random.choice(letras)
        + random.choice(letras)
        + random.choice(letras)
        + "-"
        + "".join(random.choices(numeros, k=4))
    )


# ==========================================
# CONEXION TCP
# ==========================================

def conectar_tcp(host, puerto):

    for intento in range(1, 4):

        conexion = None

        try:

            conexion = socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            )

            conexion.settimeout(10)
            conexion.connect((host, puerto))

            print(
                f"Conectado al servidor central "
                f"{host}:{puerto}"
            )

            return conexion

        except OSError as error:

            print(
                f"Intento de conexión {intento}/3 fallido: {error}"
            )

            if conexion is not None:
                conexion.close()

            if intento < 3:
                time.sleep(2 ** intento)

    return None


# ==========================================
# LATIDOS UDP
# ==========================================

def enviar_latidos(host, puerto, garita_id, intervalo, detener):

    udp = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )

    while not detener.is_set():

        timestamp = datetime.now(timezone.utc).isoformat()

        mensaje = {
            "tipo": "LATIDO",
            "garita_id": garita_id,
            "garita": garita_id,
            "timestamp": timestamp,
            "ts": timestamp
        }

        try:

            enviar_udp(
                udp,
                mensaje,
                (host, puerto)
            )

        except OSError as error:

            print("Error enviando latido:", error)

        detener.wait(intervalo)

    udp.close()


# ==========================================
# CREACION DE EVENTOS
# ==========================================

def crear_evento(args, movimiento, placa, tipo_vehiculo):

    timestamp = datetime.now(timezone.utc).isoformat()

    evento_id = str(uuid.uuid4())

    return {
        "tipo": "EVENTO",

        "id_evento": evento_id,

        "garita_id": args.garita,
        "garita": args.garita,

        "placa": placa,
        "tipo_vehiculo": tipo_vehiculo,

        "zona_id": args.zona,
        "zona": args.zona,

        "tipo_evento": movimiento,
        "mov": movimiento,

        "timestamp": timestamp,
        "ts": timestamp
    }


# ==========================================
# SIMULACION DE EVENTOS
# ==========================================

def ejecutar_garita(args):

    detener = threading.Event()

    print("\n======================================")
    print("          PARKUPS - GARITA")
    print("======================================")
    print("Identificador:", args.garita)
    print("Zona:", args.zona)
    print("Servidor:", args.host)
    print("TCP:", args.port_tcp)
    print("UDP:", args.port_udp)
    print("Tasa:", args.tasa, "eventos por minuto")
    print("======================================\n")

    # --------------------------------------
    # Iniciar envío de latidos UDP
    # --------------------------------------

    hilo_latidos = threading.Thread(
        target=enviar_latidos,
        args=(
            args.host,
            args.port_udp,
            args.garita,
            args.intervalo,
            detener
        ),
        daemon=True
    )

    hilo_latidos.start()

    conexion = None

    # Vehículos aceptados por esta garita.
    vehiculos = {}

    try:

        while not detener.is_set():

            # ----------------------------------
            # Elegir movimiento
            # ----------------------------------

            if not vehiculos:

                movimiento = "ENTRADA"

            else:

                movimiento = random.choice([
                    "ENTRADA",
                    "SALIDA"
                ])

            if movimiento == "ENTRADA":

                placa = generar_placa()

                tipo_vehiculo = random.choice([
                    "AUTOMOVIL",
                    "MOTOCICLETA",
                    "CAMIONETA"
                ])

            else:

                placa = random.choice(
                    list(vehiculos.keys())
                )

                tipo_vehiculo = vehiculos[placa]

            # ----------------------------------
            # Crear evento una sola vez
            # ----------------------------------

            evento = crear_evento(
                args,
                movimiento,
                placa,
                tipo_vehiculo
            )

            respuesta_recibida = False

            # ----------------------------------
            # Enviar hasta recibir respuesta
            # ----------------------------------

            while not respuesta_recibida and not detener.is_set():

                try:

                    if conexion is None:

                        conexion = conectar_tcp(
                            args.host,
                            args.port_tcp
                        )

                        if conexion is None:
                            detener.wait(3)
                            continue

                    enviar_tcp(conexion, evento)

                    respuesta = recibir_tcp(conexion)

                    if not isinstance(respuesta, dict):
                        raise ConnectionError(
                            "Respuesta inválida del servidor."
                        )

                    print("\nEvento enviado:")
                    print(evento)

                    print("\nRespuesta central:")
                    print(respuesta)

                    # ----------------------------------
                    # Actualizar estado local
                    # ----------------------------------

                    if respuesta.get("tipo") == "ACK":

                        if movimiento == "ENTRADA":

                            vehiculos[placa] = tipo_vehiculo

                        elif movimiento == "SALIDA":

                            vehiculos.pop(placa, None)

                    # ACK, NACK o ERROR recibido:
                    # el evento ya obtuvo una respuesta.
                    respuesta_recibida = True

                except (ConnectionError, OSError, ValueError) as error:

                    print(
                        "Error de comunicación con el servidor:",
                        error
                    )

                    if conexion is not None:

                        conexion.close()
                        conexion = None

                    print(
                        "Se intentará reenviar el mismo evento "
                        "cuando vuelva la conexión."
                    )

                    # Conservamos el mismo id_evento para evitar
                    # duplicar operaciones en el servidor.
                    detener.wait(3)

            # ----------------------------------
            # Esperar antes del siguiente evento
            # ----------------------------------

            if respuesta_recibida:

                detener.wait(60 / args.tasa)

    except KeyboardInterrupt:

        print("\nGarita detenida.")

    finally:

        detener.set()

        if conexion is not None:
            conexion.close()

        print("Conexiones de la garita cerradas.")


# ==========================================
# PARAMETROS
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="Simulador de garita ParkUPS"
    )

    parser.add_argument(
        "--host",
        default=os.getenv("GARITA_HOST", "central")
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

    # El hostname del contenedor permite identificar
    # individualmente cada réplica de Docker Compose.
    parser.add_argument(
        "--garita",
        default=os.getenv("GARITA_ID") or socket.gethostname()
    )

    parser.add_argument(
        "--zona",
        choices=["A", "B", "C"],
        default=os.getenv("ZONA", "A")
    )

    parser.add_argument(
        "--tasa",
        type=float,
        default=float(os.getenv("TASA", "6"))
    )

    parser.add_argument(
        "--intervalo",
        type=int,
        default=int(os.getenv("INTERVALO", "2"))
    )

    args = parser.parse_args()

    if args.tasa <= 0 or args.intervalo <= 0:
        parser.error(
            "La tasa y el intervalo deben ser mayores que cero."
        )

    if not 1 <= args.port_tcp <= 65535:
        parser.error("Puerto TCP inválido.")

    if not 1 <= args.port_udp <= 65535:
        parser.error("Puerto UDP inválido.")

    ejecutar_garita(args)


if __name__ == "__main__":
    main()
