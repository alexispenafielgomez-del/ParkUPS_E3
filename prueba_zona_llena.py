
import socket
from types import SimpleNamespace

from garita.simulador import crear_evento
from comun.protocolo import enviar_tcp, recibir_tcp

HOST = "127.0.0.1"
PUERTO = 5000

args = SimpleNamespace(
    garita="GARITA-C",
    zona="C"
)

conexion = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
conexion.settimeout(10)

try:
    conexion.connect((HOST, PUERTO))
    print("Conectado al servidor central.")

    placas = ["ZZZ-9001", "ZZZ-9002"]

    for placa in placas:
        evento = crear_evento(
            args,
            "ENTRADA",
            placa,
            "AUTOMOVIL"
        )

        enviar_tcp(conexion, evento)
        respuesta = recibir_tcp(conexion)

        print("\nVehículo:", placa)
        print("Respuesta:", respuesta)

finally:
    conexion.close()
    print("\nPrueba finalizada.")
