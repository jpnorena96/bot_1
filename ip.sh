#!/bin/bash

# Script para rotar servidores de ExpressVPN en ciudades con consulados de EE.UU. en México
# Uso: ./rotate_vpn.sh

# Ruta al ejecutable de ExpressVPN
EXPRESSVPN_CMD="/c/Program Files (x86)/ExpressVPN/services/expressvpn"

# Lista de ubicaciones de ExpressVPN en ciudades con consulados de EE.UU. en México
LOCATIONS=(
    "mexico"           # Ciudad de México (Embajada principal)
    "guadalajara"      # Guadalajara
    "monterrey"        # Monterrey
    "tijuana"          # Tijuana
    "juarez"           # Ciudad Juárez
    "hermosillo"       # Hermosillo
    "nogales"          # Nogales
    "matamoros"        # Matamoros
    "nuevo-laredo"     # Nuevo Laredo
    "merida"           # Mérida
)

# Función para conectar a una ubicación específica
connect_to_location() {
    local location=$1
    echo "Intentando conectar a: $location"
    
    "$EXPRESSVPN_CMD" connect "$location"
    
    if [ $? -eq 0 ]; then
        echo "Conectado exitosamente a $location"
        return 0
    else
        echo "Error al conectar a $location"
        return 1
    fi
}

# Función para desconectar VPN
disconnect_vpn() {
    echo "Desconectando VPN..."
    "$EXPRESSVPN_CMD" disconnect
}

# Función para verificar estado de conexión
check_status() {
    "$EXPRESSVPN_CMD" status
}

# Función para listar ubicaciones disponibles
list_locations() {
    echo "Ubicaciones disponibles:"
    "$EXPRESSVPN_CMD" list all
}

# Función para rotar entre todas las ubicaciones
rotate_all() {
    for location in "${LOCATIONS[@]}"; do
        echo "========================================="
        connect_to_location "$location"
        sleep 2
        check_status
        echo "Presiona Enter para cambiar a la siguiente ubicación, o Ctrl+C para salir..."
        read
        disconnect_vpn
        sleep 1
    done
}

# Función para conectar a ubicación aleatoria
connect_random() {
    local random_index=$((RANDOM % ${#LOCATIONS[@]}))
    local random_location="${LOCATIONS[$random_index]}"
    echo "Seleccionando ubicación aleatoria: $random_location"
    connect_to_location "$random_location"
}

# Menú principal
show_menu() {
    echo "========================================="
    echo "Script de Rotación VPN - Consulados EE.UU."
    echo "========================================="
    echo "1. Conectar a ubicación aleatoria"
    echo "2. Rotar por todas las ubicaciones"
    echo "3. Ver estado actual"
    echo "4. Desconectar"
    echo "5. Listar todas las ubicaciones disponibles"
    echo "6. Conectar a ubicación específica"
    echo "7. Salir"
    echo "========================================="
}

# Loop principal del menú
while true; do
    show_menu
    read -p "Selecciona una opción: " option
    
    case $option in
        1)
            connect_random
            ;;
        2)
            rotate_all
            ;;
        3)
            check_status
            ;;
        4)
            disconnect_vpn
            ;;
        5)
            list_locations
            ;;
        6)
            echo "Ubicaciones disponibles:"
            for i in "${!LOCATIONS[@]}"; do
                echo "$((i+1)). ${LOCATIONS[$i]}"
            done
            read -p "Selecciona número de ubicación: " loc_num
            if [ "$loc_num" -ge 1 ] && [ "$loc_num" -le "${#LOCATIONS[@]}" ]; then
                connect_to_location "${LOCATIONS[$((loc_num-1))]}"
            else
                echo "Opción inválida"
            fi
            ;;
        7)
            echo "Saliendo..."
            exit 0
            ;;
        *)
            echo "Opción inválida"
            ;;
    esac
    
    echo ""
    read -p "Presiona Enter para continuar..."
done