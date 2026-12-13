
import socket
import argparse
import os

from comun.protocolo import enviar_tcp, recibir_tcp


# ==========================================
# MOSTRAR RESPUESTAS
# ==========================================

def mostrar_respuesta(respuesta):

    print("\n========== RESPUESTA DEL SERVIDOR ==========")

    tipo = respuesta.get("tipo")

    if tipo == "ESTADO":

        print("ESTADO DEL PARQUEADERO")

        for zona, datos in respuesta.get("zonas", {}).items():

            print(f"\nZona {zona}")
            print(f"  Capacidad: {datos['capacidad']}")
            print(f"  Ocupados:  {datos['ocupados']}")
            print(f"  Libres:    {datos['libres']}")
            print(
                f"  Bloqueada: "
                f"{'Sí' if datos['bloqueada'] else 'No'}"
            )

        print("\nESTADO DE LAS GARITAS")

        for nombre, estado in respuesta.get("garitas", {}).items():
            print(f"  {nombre}: {estado}")

    elif tipo == "HISTORIAL":

        eventos = respuesta.get("eventos", [])

        print("HISTORIAL DE EVENTOS")

        if not eventos:
            print("No existen eventos registrados.")

        for evento in eventos:

            print("\n-----------------------------")

            for campo, valor in evento.items():
                print(f"{campo}: {valor}")

    else:

        print("Tipo:", tipo)
        print("Motivo:", respuesta.get("motivo", "Sin información"))

        if "zona" in respuesta:
            print("Zona:", respuesta["zona"])

        if "capacidad" in respuesta:
            print("Capacidad:", respuesta["capacidad"])

        if "placa" in respuesta:
            print("Placa:", respuesta["placa"])

    print("============================================")


# ==========================================
# INTERPRETAR COMANDOS
# ==========================================

def ejecutar_comando(comando):

    partes = comando.strip().upper().split()

    if not partes:
        return None

    accion = partes[0]

    if accion == "CONSULTAR":

        if len(partes) == 1:
            return {"tipo": "CONSULTAR"}

        if len(partes) == 2:
            return {
                "tipo": "CONSULTAR",
                "zona": partes[1]
            }

    elif accion == "CAPACIDAD" and len(partes) == 3:

        try:

            capacidad = int(partes[2])

            return {
                "tipo": "CAPACIDAD",
                "zona": partes[1],
                "capacidad": capacidad
            }

        except ValueError:

            print("La capacidad debe ser un número entero.")

    elif accion in ("BLOQUEAR", "DESBLOQUEAR") and len(partes) == 2:

        return {
            "tipo": accion,
            "zona": partes[1]
        }

    elif accion == "HISTORIAL" and len(partes) == 2:

        try:

            cantidad = int(partes[1])

            return {
                "tipo": "HISTORIAL",
                "cantidad": cantidad
            }

        except ValueError:

            print("La cantidad debe ser un número entero.")

    else:

        print("Comando no válido.")

    return None


# ==========================================
# CONEXION CON EL SERVIDOR
# ==========================================

def iniciar_cliente(host, puerto):

    print("=" * 50)
    print("       PARKUPS - ADMINISTRACION")
    print("=" * 50)

    print("\nCOMANDOS DISPONIBLES")
    print("  CONSULTAR")
    print("  CONSULTAR A")
    print("  CAPACIDAD A 100")
    print("  BLOQUEAR A")
    print("  DESBLOQUEAR A")
    print("  HISTORIAL 10")
    print("  SALIR")

    print(f"\nServidor: {host}:{puerto}")
    print("Cada comando se envía al servidor central.")

    while True:

        comando = input("\nAdministrador > ").strip()

        if comando.upper() == "SALIR":

            print("Cliente de administración cerrado.")
            break

        mensaje = ejecutar_comando(comando)

        if mensaje is None:
            continue

        try:

            with socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            ) as cliente:

                cliente.settimeout(5)

                cliente.connect((host, puerto))

                enviar_tcp(cliente, mensaje)

                respuesta = recibir_tcp(cliente)

                mostrar_respuesta(respuesta)

        except (OSError, ConnectionError, ValueError) as error:

            print(
                "No se pudo comunicar con el servidor:",
                error
            )


def enviar_un_comando(host, puerto, texto_comando):

    mensaje = ejecutar_comando(texto_comando)

    if mensaje is None:
        return

    try:

        with socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        ) as cliente:

            cliente.settimeout(5)
            cliente.connect((host, puerto))

            enviar_tcp(cliente, mensaje)

            respuesta = recibir_tcp(cliente)

            mostrar_respuesta(respuesta)

    except (OSError, ConnectionError, ValueError) as error:

        print(
            "No se pudo comunicar con el servidor:",
            error
        )


# ==========================================
# PARAMETROS
# ==========================================


def main():

    parser = argparse.ArgumentParser(
        description="Cliente de administración ParkUPS"
    )

    parser.add_argument(
        "--host",
        default=os.getenv("CENTRAL_HOST", "central")
    )

    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("PORT_ADMIN", "5001"))
    )

    parser.add_argument(
        "comando",
        nargs="*",
        help="Comando directo opcional"
    )

    args = parser.parse_args()

    if not 1 <= args.port <= 65535:
        parser.error("Puerto administrativo inválido.")

    if args.comando:

        enviar_un_comando(
            args.host,
            args.port,
            " ".join(args.comando)
        )

    else:

        iniciar_cliente(
            args.host,
            args.port
        )


if __name__ == "__main__":
    main()
