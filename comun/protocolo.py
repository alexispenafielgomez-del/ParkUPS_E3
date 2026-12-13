
import json
import struct


# ==========================================
# CONVERSION DE MENSAJES JSON
# ==========================================

def codificar_mensaje(mensaje):
    """Convierte un diccionario Python en bytes JSON."""
    return json.dumps(mensaje).encode("utf-8")


def decodificar_mensaje(datos):
    """Convierte bytes JSON en un diccionario Python."""
    return json.loads(datos.decode("utf-8"))


# ==========================================
# COMUNICACION TCP
# ==========================================

def enviar_tcp(sock, mensaje):
    """
    Envía un mensaje TCP con un prefijo de longitud
    de 4 bytes en formato big-endian.
    """
    datos = codificar_mensaje(mensaje)

    encabezado = struct.pack("!I", len(datos))

    sock.sendall(encabezado + datos)


def recibir_exactamente(sock, cantidad):
    """Recibe exactamente la cantidad de bytes solicitada."""
    datos = bytearray()

    while len(datos) < cantidad:
        fragmento = sock.recv(cantidad - len(datos))

        if not fragmento:
            raise ConnectionError("La conexión TCP se cerró.")

        datos.extend(fragmento)

    return bytes(datos)


def recibir_tcp(sock):
    """Recibe y reconstruye un mensaje TCP completo."""
    encabezado = recibir_exactamente(sock, 4)

    longitud = struct.unpack("!I", encabezado)[0]

    if longitud <= 0:
        raise ValueError("Longitud de mensaje no válida.")

    datos = recibir_exactamente(sock, longitud)

    return decodificar_mensaje(datos)


# ==========================================
# COMUNICACION UDP
# ==========================================

def enviar_udp(sock, mensaje, destino):
    """Envía un mensaje JSON mediante UDP."""
    datos = codificar_mensaje(mensaje)

    sock.sendto(datos, destino)


def recibir_udp(sock, tamano=65535):
    """Recibe un mensaje JSON mediante UDP."""
    datos, direccion = sock.recvfrom(tamano)

    mensaje = decodificar_mensaje(datos)

    return mensaje, direccion
