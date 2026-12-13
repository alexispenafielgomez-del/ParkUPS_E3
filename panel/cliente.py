
import socket
import argparse
import os
import time

from comun.protocolo import enviar_udp, recibir_udp


# ==========================================
# MOSTRAR ESTADO DEL PARQUEADERO
# ==========================================

def mostrar_estado(estado):

    os.system("cls" if os.name == "nt" else "clear")

    print("=" * 65)
    print("                 PARKUPS")
    print("             PANEL DE OCUPACION")
    print("=" * 65)

    print(f"Numero de secuencia: {estado.get('seq', 'N/D')}")

    print("\nESTADO DE LAS ZONAS")
    print("-" * 65)

    zonas = estado.get("zonas", {})

    for nombre, datos in zonas.items():

        print(f"\nZONA {nombre}")
        print(f"  Capacidad: {datos['capacidad']}")
        print(f"  Ocupados:  {datos['ocupados']}")
        print(f"  Libres:    {datos['libres']}")

        if datos.get("bloqueada"):
            print("  Estado:    BLOQUEADA")
        elif datos["libres"] == 0:
            print("  Estado:    LLENA")
        else:
            print("  Estado:    DISPONIBLE")

    print("\nESTADO DE LAS GARITAS")
    print("-" * 65)

    garitas = estado.get("garitas", {})

    if not garitas:
        print("No hay garitas registradas.")

    for nombre, estado_garita in garitas.items():
        print(f"  {nombre}: {estado_garita}")

    print("\n" + "=" * 65)


# ==========================================
# SUSCRIPCION UDP
# ==========================================

def enviar_suscripcion(cliente, destino):

    mensaje = {
        "tipo": "SUSCRIBIR"
    }

    enviar_udp(
        cliente,
        mensaje,
        destino
    )

    print("Suscripción UDP enviada al servidor central.")


# ==========================================
# RECEPCION Y RECUPERACION UDP
# ==========================================

def iniciar_panel(host, puerto):

    cliente = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )

    cliente.settimeout(5)

    cliente.bind(("0.0.0.0", 0))

    destino = (host, puerto)

    ultimo_seq = None
    mensajes_perdidos = 0
    mensajes_atrasados = 0

    ultimo_estado_recibido = 0
    intervalo_suscripcion = 5

    try:

        enviar_suscripcion(cliente, destino)

        print("Esperando actualizaciones...\n")

        while True:

            try:

                estado, direccion = recibir_udp(cliente)

                if not isinstance(estado, dict):
                    continue

                if estado.get("tipo") != "ESTADO":
                    continue

                secuencia = estado.get("seq")

                if not isinstance(secuencia, int):
                    continue

                # ----------------------------------
                # CONTROL DE SECUENCIA
                # ----------------------------------

                if ultimo_seq is not None:

                    if secuencia <= ultimo_seq:

                        mensajes_atrasados += 1
                        continue

                    if secuencia > ultimo_seq + 1:

                        mensajes_perdidos += (
                            secuencia - ultimo_seq - 1
                        )

                ultimo_seq = secuencia

                ultimo_estado_recibido = time.monotonic()

                mostrar_estado(estado)

                print(
                    f"Mensajes UDP perdidos: {mensajes_perdidos}"
                )

                print(
                    "Mensajes atrasados o duplicados:",
                    mensajes_atrasados
                )

                print(
                    f"Servidor: {direccion[0]}:{direccion[1]}"
                )

            except socket.timeout:

                # ----------------------------------
                # RECUPERAR SUSCRIPCION
                # ----------------------------------

                tiempo_actual = time.monotonic()

                if (
                    tiempo_actual - ultimo_estado_recibido
                    >= intervalo_suscripcion
                ):

                    print(
                        "\nNo se reciben actualizaciones. "
                        "Renovando suscripción..."
                    )

                    enviar_suscripcion(cliente, destino)
                    ultimo_seq = None

                    # Evita enviar suscripciones en cada timeout.
                    ultimo_estado_recibido = tiempo_actual

    except KeyboardInterrupt:

        print("\nPanel detenido.")

    except (OSError, ValueError) as error:

        print("Error en el panel:", error)

    finally:

        cliente.close()


# ==========================================
# PARAMETROS
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="Panel de ocupación ParkUPS"
    )

    parser.add_argument(
        "--host",
        default=os.getenv("PANEL_HOST", "central")
    )

    parser.add_argument(
        "--port-udp",
        type=int,
        default=int(os.getenv("PORT_UDP", "6000"))
    )

    args = parser.parse_args()

    if not 1 <= args.port_udp <= 65535:
        parser.error("Puerto UDP inválido.")

    iniciar_panel(
        args.host,
        args.port_udp
    )


if __name__ == "__main__":
    main()
