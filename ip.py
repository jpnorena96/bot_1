import ctypes
import sys
import subprocess
import random
import time

def is_admin():
    """Verifica si el script se está ejecutando con permisos de administrador."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def run_as_admin():
    """Reinicia el script con privilegios de administrador."""
    if not is_admin():
        print("Elevating permissions...")
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, " ".join(sys.argv), None, 1
        )
        sys.exit()

# Llama a esta función al inicio de tu script
run_as_admin()

# Tu lógica principal comienza aquí
import random
import time

# Ruta completa al ejecutable de ExpressVPN CLI
EXPRESSVPN_CLI_PATH = r"C:\Program Files (x86)\ExpressVPN\services\ExpressVPN.CLI.exe"

# Lista de servidores disponibles
servers = [
    "USA - New York",
    "UK - London",
    "Japan - Tokyo",
    "Germany - Frankfurt",
    "Canada - Toronto"
]

def connect_to_server(server):
    print(f"Connecting to server: {server}")
    try:
        subprocess.run(
            [EXPRESSVPN_CLI_PATH, "connect", server],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        return True  # Conexión exitosa
    except subprocess.CalledProcessError as e:
        print(f"Error connecting to server {server}: {e.stderr.decode()}")
        return False  # Fallo en la conexión

def main():
    while True:
        random_server = random.choice(servers)
        disconnect_vpn()
        connected = connect_to_server(random_server)
        if not connected:
            print("Conexión fallida, intentando con otro servidor...")
            # Reintentar con un servidor diferente
            alternative_servers = [s for s in servers if s != random_server]
            if alternative_servers:
                alternative_server = random.choice(alternative_servers)
                connect_to_server(alternative_server)
        print("Waiting for 30 minutes before switching servers...")
        time.sleep(1800)  # 30 minutos (corrigiendo el tiempo, ya que 60 es 1 minuto)
if __name__ == "__main__":
    main()
