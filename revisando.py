import sys
import threading
import logging
import uuid
from hashlib import sha256
from datetime import datetime, timedelta, date, time as dt_time
from selenium.webdriver.common.keys import Keys

import mysql.connector
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    NoSuchElementException, TimeoutException, ElementNotInteractableException, 
    ElementClickInterceptedException
)

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QPushButton, QTableWidget,
    QTableWidgetItem, QWidget, QLabel, QLineEdit, QMessageBox, QCalendarWidget, QDialog, QTextEdit,
    QStackedWidget, QComboBox, QCheckBox, QScrollArea,QHeaderView,QHeaderView  
)
from PyQt5.QtCore import Qt, QDate, pyqtSignal, QObject, pyqtSlot, QTimer
from PyQt5.QtGui import  QFont, QColor  

from apscheduler.schedulers.background import BackgroundScheduler
from concurrent.futures import ThreadPoolExecutor, wait

import time
import random
import pytz
import traceback

# Configurar logger
logging.basicConfig(
    level=logging.INFO,  # Cambiado a INFO para mayor detalle
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        # logging.StreamHandler()  # Comentado para evitar salida en consola
    ]
)

# Definir la zona horaria
timezone = pytz.timezone('America/Mexico_City')

# Evento global para detener los bots
stop_event = threading.Event()

# Función para agregar retrasos controlados
def random_sleep(min_seconds=0.01, max_seconds=0.05):  # Optimizado
    if stop_event.is_set():
        raise Exception("Ejecución detenida por el cierre de la aplicación.")
    time.sleep(random.uniform(min_seconds, max_seconds))

# Función para convertir las horas a datetime.time
def convertir_hora(hora):
    """Convertir un valor a datetime.time, ya sea timedelta o string."""
    if isinstance(hora, timedelta):
        total_seconds = hora.total_seconds()
        horas = total_seconds // 3600
        minutos = (total_seconds % 3600) // 60
        return dt_time(int(horas), int(minutos))
    elif isinstance(hora, str):
        try:
            return datetime.strptime(hora.strip(), "%H:%M").time()
        except ValueError as e:
            logging.error(f"Error al convertir hora '{hora}': {e}")
            return None
    else:
        logging.error(f"Tipo de hora no manejado: {type(hora)} para el valor {hora}")
        return None

# Configuración de la base de datos
DB_CONFIG = {
    'host': '213.136.78.202',
    'user': 'root',
    'password': 'Cvpm1234',
    'database': 'visa_bot_dbmx' # Asegúrate de que el nombre del esquema sea correcto
}

def conectar_db():
    """Conecta a la base de datos MySQL y devuelve la conexión."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG, connect_timeout=10)
        return conn
    except mysql.connector.Error as e:
        logging.error(f"Error conectando a la base de datos: {e}")
        return None

def obtener_device_id():
    """Genera un identificador único basado en la dirección MAC del dispositivo."""
    mac = uuid.getnode()
    device_id = sha256(str(mac).encode()).hexdigest()
    return device_id

def get_users_from_db(user_id, status_filter=None):
    """Obtiene los usuarios de la tabla user_appointments, filtrando por user_id 
       y opcionalmente por un status_filter (pending, agendado, etc.)."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor(dictionary=True)
        if status_filter and status_filter != "Todos":
            query = """
                SELECT ua.id, ua.email, ua.password, ua.consulate, ua.consulate_asc,
                       ua.min_consulate_date, ua.max_consulate_date, 
                       ua.status, ua.min_consulate_time, ua.max_consulate_time,
                       ua.min_asc_time, ua.max_asc_time,
                       u.is_authorized, u.country
                FROM user_appointments ua
                LEFT JOIN users u ON ua.user_id = u.id
                WHERE ua.status = %s AND ua.user_id = %s
            """
            cursor.execute(query, (status_filter, user_id))
        else:
            query = """
                SELECT ua.id, ua.email, ua.password, ua.consulate, ua.consulate_asc,
                       ua.min_consulate_date, ua.max_consulate_date, 
                       ua.status, ua.min_consulate_time, ua.max_consulate_time,
                       ua.min_asc_time, ua.max_asc_time,
                       u.is_authorized, u.country
                FROM user_appointments ua
                LEFT JOIN users u ON ua.user_id = u.id
                WHERE ua.user_id = %s
            """
            cursor.execute(query, (user_id,))
        users = cursor.fetchall()
        conn.close()
        return users
    except mysql.connector.Error as err:
        logging.error(f"Error conectando a la base de datos: {err}")
        return []   

def update_user_status(user_id, status):
    """Actualiza el estado de un usuario en la tabla user_appointments."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        query = "UPDATE user_appointments SET status = %s WHERE id = %s"
        cursor.execute(query, (status, user_id))
        conn.commit()
        conn.close()
    except mysql.connector.Error as err:
        logging.error(f"Error actualizando el estado del usuario {user_id}: {err}")

class VisaAppointmentBot:
    """Clase principal para la automatización del agendamiento de citas."""
    def __init__(self, email, password, bot_mode="headless", country="pe"):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de iniciar el bot.")

        self.email = email
        self.password = password
        self.bot_mode = bot_mode
        self.country = country.lower() # Asegurar que el país esté en minúsculas

        # Configurar navegador para Chrome usando undetected-chromedriver
        chrome_options = uc.ChromeOptions()
        # Configuración optimizada del navegador con VPN
        chrome_options.add_argument("--dns-prefetch-disable")
        chrome_options.add_argument("--disable-features=NetworkPrediction")
        chrome_options.add_experimental_option("prefs", {
            "profile.managed_default_content_settings.images": 1,  # MANTENER imágenes
            "profile.managed_default_content_settings.stylesheets": 1,
            "profile.managed_default_content_settings.fonts": 1,
            # Deshabilitar lo que SÍ puedes sin levantar sospechas:
            "profile.default_content_setting_values.notifications": 2,
            "profile.default_content_setting_values.media_stream": 2,
            "profile.default_content_setting_values.geolocation": 2,
        })
        # Evitar detección de automatización
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36"
        )

        # Configuración específica según el modo del bot
        if bot_mode == "headless":
            #chrome_options.add_argument("--headless")

            #chrome_options.add_argument("--headless=new")
            chrome_options.add_argument("--disable-gpu")  # Optimización en headless
            chrome_options.add_argument("--disable-extensions")
            
            chrome_options.add_argument("--disable-software-rasterizer")
            chrome_options.add_argument("--enable-features=NetworkService,NetworkServiceInProcess")
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        # Agregar la siguiente línea para iniciar el navegador minimizado
            #chrome_options.add_argument("--start-minimized")
        # Opcionalmente, para posicionar la ventana fuera de la pantalla, descomenta la siguiente línea:
        # chrome_options.add_argument("--window-position=-32000,-32000")

        # Configuración general
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--no-sandbox")
        #chrome_options.add_argument("window-size=1920x1080")  # Simula un navegador estándar

        # Evitar recursos no esenciales
            chrome_options.add_argument("--blink-settings=imagesEnabled=false")
            chrome_options.add_argument("--disk-cache-size=10485760")  # 10MB de caché
            chrome_options.add_argument("--disable-extensions")
        chrome_options.add_experimental_option(
            "prefs",
            {
                "profile.managed_default_content_settings.images": 2,
                "profile.managed_default_content_settings.stylesheets": 2,
                "profile.managed_default_content_settings.fonts": 2,
            },
        )

        try:
            # USAR CHROMEDRIVER LOCAL DE LA CARPETA RAÍZ
            import os
            
            # Obtener la ruta del directorio actual (donde está el script)
            current_dir = os.path.dirname(os.path.abspath(__file__))
            
            # Buscar el ejecutable de ChromeDriver en la carpeta raíz
            possible_drivers = [
                os.path.join(current_dir, 'chromedriver.exe'),  # Windows
                os.path.join(current_dir, 'chromedriver'),      # Linux/Mac
            ]
            
            driver_path = None
            for path in possible_drivers:
                if os.path.exists(path):
                    driver_path = path
                    break
            
            if driver_path:
                logging.info(f"Usando ChromeDriver local en: {driver_path}")
                self.driver = uc.Chrome(
                    driver_executable_path=driver_path,
                    options=chrome_options,
                    
                )
            else:
                logging.warning("No se encontró ChromeDriver local, usando descarga automática")
                self.driver = uc.Chrome(options=chrome_options)
                
            logging.info("Navegador Chrome iniciado correctamente.")
            
        except Exception as e:
            logging.error(f"Error al inicializar el navegador: {e}")
            raise

        # Eliminar la propiedad 'webdriver' para evitar la detección de bots
        try:
            self.driver.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {
                    "source": """
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                    """
                },
            )
            logging.info("Propiedad 'webdriver' eliminada para evitar detección.")
        except Exception as e:
            logging.error(f"Error al configurar CDP: {e}")
            # Puedes decidir si lanzar la excepción o continuar

        # Inicializar el flag de cita confirmada
        self.cita_confirmada = False

    def fill_field_with_retry(self, field, text, field_name, max_retries=3, delay=0.2):
        """
        Intenta llenar un campo de entrada con el texto proporcionado, verificando que se haya ingresado correctamente.
        
        :param field: WebElement del campo a llenar.
        :param text: Texto a ingresar en el campo.
        :param field_name: Nombre del campo (para logging).
        :param max_retries: Número máximo de intentos.
        :param delay: Tiempo de espera entre intentos.
        :return: True si se llenó correctamente, False en caso contrario.
        """
        for attempt in range(1, max_retries + 1):
            try:
                field.click()
                time.sleep(delay)
                field.send_keys(Keys.CONTROL, 'a')
                field.send_keys(Keys.DELETE)
                time.sleep(delay)
                field.send_keys(text.strip())
                time.sleep(delay)
                
                # Verificar que el texto se ha ingresado correctamente
                typed_value = field.get_attribute('value')
                
                if typed_value.strip() == text.strip():
                    logging.info(f"Campo '{field_name}' llenado correctamente en el intento {attempt}.")
                    return True
                else:
                    logging.warning(f"Campo '{field_name}' no coincide en el intento {attempt}. Esperado: '{text.strip()}', Obtenido: '{typed_value.strip()}'")
            except Exception as e:
                logging.error(f"Error al llenar el campo '{field_name}' en el intento {attempt}: {e}")
            
            # Esperar antes del siguiente intento
            time.sleep(delay)
        
        logging.error(f"Falló al llenar el campo '{field_name}' después de {max_retries} intentos.")
        return False

    def iniciar_sesion(self):
        """Inicia sesión en el portal de citas usando self.email y self.password."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de iniciar sesión.")

        try:
            url = 'https://ais.usvisa-info.com/es-mx/niv/users/sign_in'
            self.driver.get(url)
            logging.info(f"Navegando a {url}")

            # Esperar campo "user_email"
            email_field = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.ID, 'user_email'))
            )
            logging.info("Campo de correo electrónico encontrado.")

            # LIMPIAR Y ESCRIBIR CORREO CON RETRIES
            if not self.fill_field_with_retry(email_field, self.email, "Correo Electrónico"):
                self.cerrar()
                raise Exception("Fallo al ingresar el correo electrónico.")

            # Hacer lo mismo para password
            password_field = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.ID, 'user_password'))
            )
            logging.info("Campo de contraseña encontrado.")

            if not self.fill_field_with_retry(password_field, self.password, "Contraseña"):
                self.cerrar()
                raise Exception("Fallo al ingresar la contraseña.")

        except Exception as e:
            logging.error(f"Error durante el inicio de sesión: {e}")
            raise Exception("Error durante el inicio de sesión.")

        # Checkbox de términos
        try:
            tc_checkbox = self.driver.find_element(By.ID, 'policy_confirmed')
            self.driver.execute_script("arguments[0].click();", tc_checkbox)
            logging.info("Checkbox de términos aceptado.")
            random_sleep()
        except NoSuchElementException:
            logging.info("Checkbox de términos no encontrado, posiblemente ya aceptado.")

        # Botón 'Iniciar sesión'
        try:
            login_button = self.driver.find_element(By.NAME, 'commit')
            self.driver.execute_script("arguments[0].click();", login_button)
            logging.info("Botón 'Iniciar sesión' clickeado.")
        except NoSuchElementException as e:
            logging.error(f"No se encontró el botón de 'Iniciar sesión': {e}")
            self.cerrar()
            raise Exception("Botón de inicio de sesión no encontrado.")

        # Verificar si entró
        try:
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(
                    (By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]")
                )
            )
            logging.info("Inicio de sesión exitoso, botón 'Continuar' encontrado.")
        except TimeoutException:
            logging.error("Inicio de sesión fallido: no se encontró el botón 'Continuar'.")
            try:
                error_element = self.driver.find_element(By.CLASS_NAME, 'error-message')
                error_message = error_element.text
                logging.error(f"Error al iniciar sesión con {self.email}: {error_message}")
            except NoSuchElementException:
                logging.error(f"Error al iniciar sesión con {self.email}: no se encontró mensaje de error.")
            self.cerrar()
            raise Exception("Inicio de sesión fallido.")

    def continuar_informacion_general(self):
        """Hace clic en el botón 'Continuar' de la pantalla de información general."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de continuar información general.")

        try:
            continue_button = WebDriverWait(self.driver, 3, poll_frequency=0.2).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]"))
            )
            self.driver.execute_script("arguments[0].click();", continue_button)
            logging.info("Botón 'Continuar' en información general clickeado.")
            random_sleep(0.05, 0.15)
        except (NoSuchElementException, TimeoutException) as e:
            logging.error(f"Error al continuar en la información general: {e}")
            raise Exception("No se pudo continuar en la información general.")

    def seleccionar_opcion_programar_o_reprogramar(self):
        """
        Selecciona la opción de programar o reprogramar cita con tiempos optimizados.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar opción programar o reprogramar.")
        
        try:
            # Intentar con "Programe la cita"
            programar_cita_accordion = WebDriverWait(self.driver, 2, poll_frequency=0.05).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='accordion-title' and contains(., 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].click();", programar_cita_accordion)
            logging.info("Acordeón 'Programe la cita' clickeado.")
            
            programar_cita_boton = WebDriverWait(self.driver, 2, poll_frequency=0.05).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button small primary small-only-expanded' and contains(text(), 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].click();", programar_cita_boton)
            logging.info("Botón 'Programe la cita' clickeado.")
        
        except (NoSuchElementException, TimeoutException):
            logging.warning("No se encontró la opción 'Programe la cita'. Intentando con 'Reprogramar cita'.")
            try:
                self.expandir_reprogramar_cita()  # Asume que esta función también está optimizada
                self.click_boton_reprogramar()
            except NoSuchElementException as e:
                logging.error(f"No se encontró la opción 'Reprogramar cita': {e}")
                return  # Si no encuentra ninguna opción, salir del método

        # Verificar si aparece el diálogo de intentos y aceptarlo
        self.verificar_dialogo_intentos()

        # Verificar si aparece un botón "Continuar" adicional (p.e. para citas familiares)
        self.verificar_y_continuar_citas_familiares()

    def verificar_dialogo_intentos(self):
        """
        Verifica si aparece el diálogo de límite de intentos. Si aparece,
        marca el checkbox y da clic en "Continue".
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de verificar diálogo de intentos.")

        try:
            checkbox = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.ID, 'confirmed_limit_message'))
            )
            self.driver.execute_script("arguments[0].click();", checkbox)
            logging.info("Checkbox del diálogo de intentos marcado.")
            random_sleep(0.05, 0.15)

            continue_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@name='commit' and @value='Continue']"))
            )
            self.driver.execute_script("arguments[0].click();", continue_button)
            logging.info("Botón 'Continue' en diálogo de intentos clickeado.")
            random_sleep(0.05, 0.15)
        except (TimeoutException, NoSuchElementException):
            logging.info("Diálogo de intentos no encontrado, continuando.")

    def verificar_y_continuar_citas_familiares(self):
        """
        Verifica si aparece el botón 'Continuar' para citas familiares 
        (o pantallas intermedias) y lo clickea si está presente.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de verificar citas familiares.")

        random_sleep(0.05, 0.15)
        try:
            continuar_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//input[@name='commit' and @value='Continuar']"))
            )
            if continuar_button:
                self.driver.execute_script("arguments[0].click();", continuar_button)
                logging.info("Botón 'Continuar' para citas familiares clickeado.")
                random_sleep(0.05, 0.15)
        except (TimeoutException, NoSuchElementException):
            logging.info("Botón 'Continuar' para citas familiares no encontrado, continuando.")

    def expandir_reprogramar_cita(self):
        """Expande el acordeón de 'Reprogramar cita'."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de expandir reprogramar cita.")

        random_sleep(0.05, 0.15)
        try:
            reprogramar_accordion = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//a[@class='accordion-title' and contains(., 'Reprogramar cita')]"))
            )
            self.driver.execute_script("arguments[0].click();", reprogramar_accordion)
            logging.info("Acordeón 'Reprogramar cita' clickeado.")
        except TimeoutException as e:
            logging.error(f"No se pudo encontrar el acordeón de 'Reprogramar cita': {e}")

    def click_boton_reprogramar(self):
        """Hace clic en el botón 'Reprogramar cita', si está disponible."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de hacer clic en reprogramar cita.")

        try:
            random_sleep(0.05, 0.15)
            reprogramar_button = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//a[contains(@href, 'appointment') and contains(text(), 'Reprogramar cita')]"))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", reprogramar_button)
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            logging.info("Botón 'Reprogramar cita' clickeado.")
            random_sleep(0.05, 0.15)
        except TimeoutException as e:
            logging.error(f"No se encontró el botón 'Reprogramar cita': {e}")
        except ElementClickInterceptedException as e:
            logging.warning(f"Interceptación al hacer clic en 'Reprogramar cita', intentando nuevamente: {e}")
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            random_sleep(0.05, 0.15)

    def seleccionar_consulado(self, consulado):
        """
        Selecciona el consulado en el dropdown. Retorna True si se logró,
        False en caso contrario.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar consulado.")

        try:
            random_sleep(0.05, 0.15)
            consulate_dropdown = WebDriverWait(self.driver, 5, poll_frequency=0.3).until(
                EC.presence_of_element_located((By.ID, 'appointments_consulate_appointment_facility_id'))
            )
            select = Select(consulate_dropdown)

            opciones = [option.text for option in select.options]
            if consulado not in opciones:
                logging.error(f"Consulado '{consulado}' no está disponible. Opciones disponibles: {opciones}")
                return False

            select.select_by_visible_text(consulado)
            logging.info(f"Consulado '{consulado}' seleccionado.")
            random_sleep(0.05, 0.15)
            return True

        except TimeoutException as e:
            logging.error(f"No se encontró el dropdown del consulado dentro del tiempo esperado: {e}")
            return False
        except Exception as e:
            logging.error(f"Error al seleccionar el consulado: {e}")
            return False

    def seleccionar_consulado_asc(self, consulado_asc):
        """
        Selecciona el consulado ASC en el dropdown correspondiente.
        Retorna True si se logró, False en caso contrario.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar consulado ASC.")

        try:
            random_sleep(0.05, 0.15)
            consulate_asc_dropdown = WebDriverWait(self.driver, 5, poll_frequency=0.2).until(
                EC.presence_of_element_located((By.ID, 'appointments_asc_appointment_facility_id'))
            )
            select = Select(consulate_asc_dropdown)

            opciones = [option.text for option in select.options]
            if consulado_asc not in opciones:
                logging.error(f"Consulado ASC '{consulado_asc}' no está disponible. Opciones disponibles: {opciones}")
                return False

            select.select_by_visible_text(consulado_asc)
            logging.info(f"Consulado ASC '{consulado_asc}' seleccionado.")
            random_sleep(0.05, 0.15)
            return True

        except TimeoutException as e:
            logging.error(f"No se encontró el dropdown del consulado ASC dentro del tiempo esperado: {e}")
            return False
        except Exception as e:
            logging.error(f"Error al seleccionar el consulado ASC: {e}")
            return False

    def seleccionar_fecha(self, calendario_id, min_fecha, max_fecha):
        """
        Selecciona la primera fecha disponible dentro del rango [min_fecha, max_fecha]
        en el widget de calendario identificado por calendario_id.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar fecha.")

        try:
            date_field = WebDriverWait(self.driver, 7).until(
                EC.element_to_be_clickable((By.ID, calendario_id))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", date_field)
            self.driver.execute_script("arguments[0].click();", date_field)
            logging.info(f"Campo de fecha '{calendario_id}' clickeado.")
            random_sleep(0.1, 0.3)

            while True:
                if stop_event.is_set():
                    raise Exception("Ejecución detenida durante la selección de fecha.")

                # Obtener el mes/año actual del datepicker
                try:
                    calendar_title_element = WebDriverWait(self.driver, 5).until(
                        EC.presence_of_element_located((By.CLASS_NAME, 'ui-datepicker-title'))
                    )
                    calendar_title = calendar_title_element.text
                    current_month_year = datetime.strptime(calendar_title, '%B %Y')
                    logging.info(f"Mes actual del calendario: {current_month_year.strftime('%B %Y')}")
                except NoSuchElementException as e:
                    logging.error(f"No se pudo obtener el título del calendario: {e}")
                    return
                except ValueError as ve:
                    logging.error(f"Error al parsear el título del calendario: {ve}")
                    return

                # Si ya estamos más allá del mes de max_fecha, salir
                if current_month_year.date() > max_fecha.replace(day=1):
                    logging.info("No hay fechas disponibles dentro del rango especificado.")
                    return

                # Buscar días disponibles
                available_dates = self.driver.find_elements(
                    By.XPATH, 
                    "//a[contains(@class, 'ui-state-default') and not(contains(@class, 'ui-state-disabled'))]"
                )
                fechas_validas = []
                for date_element in available_dates:
                    try:
                        dia = int(date_element.text)
                        fecha_seleccionada = datetime(current_month_year.year, current_month_year.month, dia).date()
                        if min_fecha <= fecha_seleccionada <= max_fecha:
                            fechas_validas.append((fecha_seleccionada, date_element))
                    except ValueError:
                        continue

                # Si hay fechas válidas, seleccionamos la más cercana
                if fechas_validas:
                    fecha_optima, fecha_elemento = min(fechas_validas, key=lambda x: x[0])
                    logging.info(f"Fecha óptima encontrada: {fecha_optima}")
                    self.driver.execute_script("arguments[0].click();", fecha_elemento)
                    logging.info(f"Fecha {fecha_optima} seleccionada.")
                    # Esperar a que el dropdown de horas se habilite
                    try:
                        WebDriverWait(self.driver, 7).until(
                            EC.element_to_be_clickable((By.ID, 'appointments_consulate_appointment_time'))
                        )
                        logging.info("Dropdown de horas está listo para interactuar después de seleccionar la fecha.")
                    except TimeoutException:
                        logging.error("Timeout esperando a que el dropdown de horas esté disponible después de seleccionar la fecha.")
                    return

                # Si no hay fechas en este mes, pasar al siguiente
                try:
                    next_button = self.driver.find_element(By.CLASS_NAME, "ui-datepicker-next")
                    siguiente_mes = current_month_year + timedelta(days=31)
                    if siguiente_mes.date() > max_fecha.replace(day=1):
                        logging.info("No hay más meses dentro del rango especificado.")
                        return
                    self.driver.execute_script("arguments[0].click();", next_button)
                    logging.info("Navegando al siguiente mes en el calendario.")
                    random_sleep(0.1, 0.3)
                except NoSuchElementException as e:
                    logging.error(f"No se encontró el botón para avanzar al siguiente mes: {e}")
                    return

        except NoSuchElementException as e:
            logging.error(f"No se pudo encontrar el campo de fecha: {e}")
            return

    def seleccionar_hora(self, time_dropdown_id, min_hora, max_hora):
        """
        Selecciona la primera opción de hora dentro del rango [min_hora, max_hora].
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar hora.")

        try:
            random_sleep(0.3, 0.6)
            time_dropdown_element = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.ID, time_dropdown_id))
            )
            
            # Esperar a que las opciones se carguen completamente
            WebDriverWait(self.driver, 7).until(
                lambda driver: len(Select(driver.find_element(By.ID, time_dropdown_id)).options) > 1
            )
            
            time_dropdown = Select(time_dropdown_element)
            opciones_disponibles = time_dropdown.options
            
            logging.info(f"Opciones disponibles en el dropdown de horas: {[option.get_attribute('value') for option in opciones_disponibles]}")

            for option in opciones_disponibles:
                valor_hora = option.get_attribute('value')
                if valor_hora:
                    try:
                        hora = datetime.strptime(valor_hora, "%H:%M").time()
                    except ValueError as ve:
                        logging.error(f"Formato de hora inválido '{valor_hora}': {ve}")
                        continue
                    logging.info(f"Evaluando hora: {hora}")
                    if min_hora <= hora <= max_hora:
                        logging.info(f"Seleccionando hora: {valor_hora}")
                        time_dropdown.select_by_value(valor_hora)
                        
                        # Verificar que la hora se ha seleccionado correctamente
                        selected_value = Select(time_dropdown_element).first_selected_option.get_attribute('value')
                        if selected_value == valor_hora:
                            logging.info(f"Hora {valor_hora} seleccionada exitosamente.")
                            return True
                        else:
                            logging.error(f"Fallo al seleccionar la hora {valor_hora}. Valor seleccionado: {selected_value}")
            logging.error("No se encontraron horas dentro del rango especificado.")
            return False

        except TimeoutException as e:
            logging.error(f"No se encontró el dropdown de tiempo dentro del tiempo de espera: {e}")
            return False
        except Exception as e:
            logging.error(f"Error al seleccionar la hora: {e}")
            return False

    def seleccionar_cita(self, consulado, min_fecha, max_fecha, min_hora, max_hora, consulado_asc=None, min_fecha_asc=None, max_fecha_asc=None, min_hora_asc=None, max_hora_asc=None):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar cita.")
        max_reintentos = random.randint(1, 5)
        # Parámetros para consulado ASC
        min_fecha_asc = min_fecha
        max_fecha_asc = max_fecha
        min_hora_asc = min_hora_asc if min_hora_asc else min_hora
        max_hora_asc = max_hora_asc if max_hora_asc else max_hora

        for intento in range(1, max_reintentos + 1):
            try:
                logging.info(f"=== INTENTO {intento} DE SELECCIÓN DE CITA ===")
                
                # Si no es el primer intento, actualizar la página
                if intento > 1:
                    logging.info("--- Actualizando página antes del reintento ---")
                    self.driver.refresh()
                    random_sleep(2, 3)  # Esperar a que cargue la página
                    
                    # Verificar si seguimos en la página correcta
                    try:
                        WebDriverWait(self.driver, 10).until(
                            EC.presence_of_element_located((By.ID, 'appointments_consulate_appointment_facility_id'))
                        )
                        logging.info("Página actualizada correctamente, continuando con selección...")
                    except TimeoutException:
                        logging.error("La página no cargó correctamente después de actualizar")
                        continue

                # Selección consulado normal
                logging.info("--- Seleccionando consulado normal ---")
                if not self.seleccionar_consulado(consulado):
                    logging.error("Falló selección de consulado normal")
                    continue
                
                self.seleccionar_fecha('appointments_consulate_appointment_date', min_fecha, max_fecha)
                
                if not self.seleccionar_hora('appointments_consulate_appointment_time', min_hora, max_hora):
                    logging.error("Falló selección de hora consulado normal")
                    continue

                # Selección consulado ASC (si existe)
                if consulado_asc:
                    logging.info("=== INICIANDO SELECCIÓN CONSULADO ASC ===")
                    
                    # Espera para que el dropdown ASC esté disponible
                    random_sleep(0.1, 0.3)
                    
                    if not self.seleccionar_consulado_asc(consulado_asc):
                        logging.error("Falló selección de consulado ASC")
                        continue
                    
                    # Espera adicional después de seleccionar consulado ASC
                    logging.info("--- Esperando después de seleccionar consulado ASC ---")
                    random_sleep(0.3, 0.5)
                    
                    # Seleccionar fecha ASC
                    logging.info(f"--- Seleccionando fecha ASC: {min_fecha_asc} a {max_fecha_asc} ---")
                    self.seleccionar_fecha('appointments_asc_appointment_date', min_fecha_asc, max_fecha_asc)
                    
                    # Seleccionar hora ASC
                    logging.info(f"--- Seleccionando hora ASC: {min_hora_asc} a {max_hora_asc} ---")
                    if not self.seleccionar_hora('appointments_asc_appointment_time', min_hora_asc, max_hora_asc):
                        logging.error("Falló selección de hora ASC")
                        continue

                # Intentar enviar formulario
                logging.info("=== ENVIANDO FORMULARIO ===")
                random_sleep(0.1, 0.2)
                
                try:
                    reprogramar_button = self.driver.find_element(By.ID, 'appointments_submit')
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", reprogramar_button)
                    self.driver.execute_script("arguments[0].click();", reprogramar_button)
                    logging.info("Botón 'appointments_submit' clickeado exitosamente.")
                    
                    # Esperar un momento para ver si hay errores
                    random_sleep(1, 2)
                    
                    # Verificar si hay mensajes de error después del submit
                    if self.verificar_errores_en_pagina():
                        logging.warning("Se detectaron errores después del submit, reintentando...")
                        continue
                    
                    # Si llegamos aquí sin errores, marcar como confirmado
                    self.cita_confirmada = True
                    logging.info("=== CITA CONFIRMADA: Botón submit clickeado exitosamente ===")
                    return True
                    
                except NoSuchElementException as e:
                    logging.error(f"No se encontró el botón appointments_submit: {e}")
                    continue
                except ElementClickInterceptedException as e:
                    logging.warning(f"Interceptación al hacer clic en appointments_submit: {e}")
                    try:
                        # Segundo intento
                        self.driver.execute_script("arguments[0].click();", reprogramar_button)
                        logging.info("Botón 'appointments_submit' clickeado exitosamente en segundo intento.")
                        
                        # Verificar errores después del segundo intento
                        random_sleep(1, 2)
                        if self.verificar_errores_en_pagina():
                            logging.warning("Errores detectados después del segundo intento de submit")
                            continue
                        
                        self.cita_confirmada = True
                        logging.info("=== CITA CONFIRMADA: Botón submit clickeado exitosamente (segundo intento) ===")
                        return True
                    except Exception as e2:
                        logging.error(f"Error en segundo intento de clic en appointments_submit: {e2}")
                        continue
                except Exception as e:
                    logging.error(f"Error inesperado al hacer clic en appointments_submit: {e}")
                    continue
                    
            except Exception as e:
                logging.error(f"Error en intento {intento} de selección de cita: {e}")
                continue
        
        # Si llegamos aquí, todos los intentos fallaron
        logging.error(f"=== FALLÓ DESPUÉS DE {max_reintentos} INTENTOS ===")
        self.cita_confirmada = False
        return False
    def verificar_errores_en_pagina(self):
        """
        Verifica si hay mensajes de error en la página después de enviar el formulario.
        Retorna True si hay errores, False si no los hay.
        """
        try:
            error_selectors = [
                "//div[contains(@class, 'alert-danger')]",
                "//div[contains(@class, 'error')]",
                "//span[contains(@class, 'error')]",
                "//div[contains(@class, 'flash_error')]",
                "//div[contains(text(), 'error')]",
                "//div[contains(text(), 'Error')]"
            ]
            
            for selector in error_selectors:
                try:
                    error_elements = self.driver.find_elements(By.XPATH, selector)
                    for error_element in error_elements:
                        if error_element.is_displayed() and error_element.text.strip():
                            logging.error(f"Error encontrado en la página: {error_element.text}")
                            return True
                except Exception:
                    continue
                    
            return False
            
        except Exception as e:
            logging.warning(f"Error al verificar errores en la página: {e}")
            return False
    def verificar_confirmacion(self):
        """Método opcional para verificar confirmaciones adicionales en la página."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de verificar confirmación.")

        random_sleep(0.05, 0.15)
        try:
            confirmation_message = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//div[contains(@class, 'confirmation')]"))
            )
            if confirmation_message:
                logging.info("Mensaje de confirmación encontrado.")
                return True
        except (TimeoutException, NoSuchElementException):
            logging.error("No se pudo verificar la confirmación de la cita.")
            return False

    def cerrar(self):
        """Cierra el navegador."""
        random_sleep(0.05, 0.15)
        self.driver.quit()
        logging.info("Navegador cerrado.")

class LogHandler(QObject, logging.Handler):
    """
    LogHandler para redirigir mensajes de logging hacia señales de PyQt5
    y poder mostrar en la interfaz en tiempo real.
    """
    log_message = pyqtSignal(str)
    log_warning = pyqtSignal(str)
    log_error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        logging.Handler.__init__(self)
        self.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
        self.log_queue = []
        self.timer = QTimer()
        self.timer.timeout.connect(self.process_log_queue)
        self.timer.start(100)  # Procesar la cola cada 100 ms

    def emit(self, record):
        log_entry = self.format(record)
        self.log_queue.append((record.levelno, log_entry))

    def process_log_queue(self):
        while self.log_queue:
            level, message = self.log_queue.pop(0)
            if level >= logging.ERROR:
                self.log_error.emit(message)
            elif level >= logging.WARNING:
                self.log_warning.emit(message)
            else:
                self.log_message.emit(message)

# 4. ACTUALIZAR EJECUTAR_FLUJO_USUARIO (simplificado - sin fechas ASC)
def ejecutar_flujo_usuario(user, bot_mode="headless"):
    """
    Ejecuta el flujo completo para un usuario:
    1. Iniciar sesión
    2. Continuar info general
    3. Seleccionar programar/reprogramar
    4. Seleccionar consulado, fecha, hora (normal y ASC con mismas fechas)
    5. Confirmar y actualizar estado
    """
    if stop_event.is_set():
        logging.error(f"Ejecución detenida. No se ejecutará el bot para el usuario {user['email']}.")
        return

    bot = None
    try:
        # Validar password
        if 'password' not in user or not user['password']:
            logging.error(f"El usuario {user['email']} no tiene una contraseña válida.")
            return

        # Verificar campos requeridos
        required_fields = [
            'consulate', 'min_consulate_time', 'max_consulate_time', 
            'min_consulate_date', 'max_consulate_date', 'country'
        ]
        missing_fields = [field for field in required_fields if field not in user or not user[field]]
        if missing_fields:
            logging.error(f"El usuario {user['email']} no tiene los campos necesarios: {', '.join(missing_fields)}.")
            return

        country = user['country'].lower()

        # Instanciar bot
        bot = VisaAppointmentBot(user['email'], user['password'], bot_mode, country)
        bot.iniciar_sesion()
        bot.continuar_informacion_general()
        bot.seleccionar_opcion_programar_o_reprogramar()

        # Convertir horas a objetos time PARA CONSULADO NORMAL
        min_hora = convertir_hora(user['min_consulate_time'])
        max_hora = convertir_hora(user['max_consulate_time'])
        
        # Convertir horas a objetos time PARA CONSULADO ASC (solo horas, fechas son las mismas)
        min_hora_asc = convertir_hora(user.get('min_asc_time')) if user.get('min_asc_time') else min_hora
        max_hora_asc = convertir_hora(user.get('max_asc_time')) if user.get('max_asc_time') else max_hora

        logging.info(f"Usuario {user['email']} - Consulado Normal - Min Hora: {min_hora}, Max Hora: {max_hora}")
        if user.get('consulate_asc'):
            logging.info(f"Usuario {user['email']} - Consulado ASC: {user.get('consulate_asc')} - Min Hora: {min_hora_asc}, Max Hora: {max_hora_asc}")
            logging.info(f"Usuario {user['email']} - FECHAS ASC: Serán las mismas que consulado normal ({user['min_consulate_date']} a {user['max_consulate_date']})")

        if not min_hora or not max_hora:
            logging.error(f"Horas inválidas para el usuario: {user['email']}.")
            return

        if min_hora > max_hora:
            logging.error(f"Rango de horas inválido para el usuario {user['email']}: min_hora > max_hora.")
            return

        # Seleccionar cita CON PARÁMETROS SIMPLIFICADOS (fechas ASC = fechas normales)
        resultado = bot.seleccionar_cita(
            # Parámetros consulado normal
            user['consulate'], 
            user['min_consulate_date'], 
            user['max_consulate_date'], 
            min_hora,
            max_hora,
            # Parámetros consulado ASC (solo consulado y horas, fechas iguales)
            user.get('consulate_asc'),  # Puede ser None
            min_hora_asc,
            max_hora_asc
        )

        # Actualizar estado
        if bot.cita_confirmada:
            update_user_status(user['id'], 'agendado')
            logging.info(f"Cita agendada para el usuario {user['email']}.")
        else:
            logging.info(f"No se confirmó la cita para el usuario {user['email']}. Manteniendo estado 'pending'.")

    except Exception as e:
        logging.error(f"Error procesando al usuario {user['email']}: {e}")
    finally:
        if bot:
            bot.cerrar()
            # Esperar 15 segundos después de cerrar el navegador
            logging.info(f"Esperando 15 segundos antes de procesar el siguiente usuario...")
            time.sleep(15)
class LoginWindow(QMainWindow):
    """Ventana principal para el inicio de sesión con diseño moderno."""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Iniciar Sesión")
        self.setFixedSize(450, 550)
        self.center_window()
        
        # Widget central
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Aplicar estilos modernos
        self.apply_styles()
        
        # Card container
        card = QWidget()
        card.setObjectName("loginCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(40, 40, 40, 40)
        card_layout.setSpacing(20)
        
        # Logo/Título
        title_label = QLabel("Bienvenido")
        title_label.setObjectName("titleLabel")
        title_label.setAlignment(Qt.AlignCenter)
        
        subtitle_label = QLabel("Ingresa tus credenciales para continuar")
        subtitle_label.setObjectName("subtitleLabel")
        subtitle_label.setAlignment(Qt.AlignCenter)
        
        # Espaciador
        card_layout.addWidget(title_label)
        card_layout.addWidget(subtitle_label)
        card_layout.addSpacing(20)
        
        # Campo de correo electrónico
        email_container = self.create_input_field(
            "Correo Electrónico",
            "usuario@ejemplo.com"
        )
        self.email_input = email_container.findChild(QLineEdit)
        
        # Campo de contraseña
        password_container = self.create_input_field(
            "Contraseña",
            "Ingresa tu contraseña",
            is_password=True
        )
        self.password_input = password_container.findChild(QLineEdit)
        
        # Enter key para login rápido
        self.email_input.returnPressed.connect(self.verificar_credenciales)
        self.password_input.returnPressed.connect(self.verificar_credenciales)
        
        # Botón de inicio de sesión
        self.login_button = QPushButton("Iniciar Sesión")
        self.login_button.setObjectName("loginButton")
        self.login_button.setCursor(Qt.PointingHandCursor)
        self.login_button.clicked.connect(self.verificar_credenciales)
        
        # Agregar widgets al card
        card_layout.addWidget(email_container)
        card_layout.addWidget(password_container)
        card_layout.addSpacing(10)
        card_layout.addWidget(self.login_button)
        card_layout.addStretch()
        
        # Agregar card al layout principal
        main_layout.addStretch()
        main_layout.addWidget(card, alignment=Qt.AlignCenter)
        main_layout.addStretch()
    
    def center_window(self):
        """Centra la ventana en la pantalla."""
        screen = QApplication.primaryScreen().geometry()
        x = (screen.width() - self.width()) // 2
        y = (screen.height() - self.height()) // 2
        self.move(x, y)
    
    def create_input_field(self, label_text, placeholder, is_password=False):
        """Crea un campo de entrada con etiqueta."""
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        
        label = QLabel(label_text)
        label.setObjectName("fieldLabel")
        
        input_field = QLineEdit()
        input_field.setPlaceholderText(placeholder)
        input_field.setObjectName("inputField")
        
        if is_password:
            input_field.setEchoMode(QLineEdit.Password)
        
        layout.addWidget(label)
        layout.addWidget(input_field)
        
        return container
    
    def apply_styles(self):
        """Aplica estilos modernos a la ventana."""
        self.setStyleSheet("""
            QMainWindow {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #667eea,
                    stop:1 #764ba2
                );
            }
            
            #loginCard {
                background-color: white;
                border-radius: 15px;
                min-width: 370px;
                max-width: 370px;
            }
            
            #titleLabel {
                font-size: 28px;
                font-weight: bold;
                color: #2d3748;
                margin-bottom: 5px;
            }
            
            #subtitleLabel {
                font-size: 14px;
                color: #718096;
            }
            
            #fieldLabel {
                font-size: 13px;
                font-weight: 600;
                color: #4a5568;
            }
            
            #inputField {
                font-size: 14px;
                padding: 12px 15px;
                border: 2px solid #e2e8f0;
                border-radius: 8px;
                background-color: #f7fafc;
                color: #2d3748;
            }
            
            #inputField:focus {
                border: 2px solid #667eea;
                background-color: white;
                outline: none;
            }
            
            #loginButton {
                font-size: 15px;
                font-weight: 600;
                padding: 14px;
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #667eea,
                    stop:1 #764ba2
                );
                color: white;
                border: none;
                border-radius: 8px;
                margin-top: 10px;
            }
            
            #loginButton:hover {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #5568d3,
                    stop:1 #653a8b
                );
            }
            
            #loginButton:pressed {
                padding: 15px 14px 13px 14px;
            }
        """)
    
    def verificar_credenciales(self):
        """Verifica las credenciales de forma asíncrona para mejor rendimiento."""
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        
        # Validación rápida del lado del cliente
        if not email or not password:
            QMessageBox.warning(self, "Campos Vacíos", "Por favor completa todos los campos.")
            return
        
        if "@" not in email or "." not in email:
            QMessageBox.warning(self, "Email Inválido", "Por favor ingresa un correo electrónico válido.")
            return
        
        # Deshabilitar botón durante la verificación
        self.login_button.setEnabled(False)
        self.login_button.setText("Verificando...")
        
        # Usar QTimer para no bloquear la UI
        QTimer.singleShot(0, lambda: self._verificar_en_db(email, password))
    
    def _verificar_en_db(self, email, password):
        """Realiza la verificación en la base de datos."""
        device_id = obtener_device_id()
        conn = conectar_db()
        
        if not conn:
            self._restore_button()
            QMessageBox.critical(self, "Error de Conexión", 
                               "No se pudo conectar a la base de datos.\nVerifica tu conexión.")
            return
        
        try:
            cursor = conn.cursor(dictionary=True)
            query = "SELECT id, is_authorized FROM users WHERE email = %s AND password = %s"
            cursor.execute(query, (email, password))
            user = cursor.fetchone()
            
            if user:
                if user.get("is_authorized"):
                    self.main_app = MainApp(user["id"], email)
                    self.main_app.show()
                    self.close()
                else:
                    self._restore_button()
                    QMessageBox.warning(self, "Acceso Denegado", 
                                      "Tu cuenta no está autorizada.\nContacta al administrador.")
            else:
                self._restore_button()
                QMessageBox.critical(self, "Error de Acceso", 
                                   "Credenciales incorrectas.\nVerifica tu correo y contraseña.")
        
        except mysql.connector.Error as e:
            logging.error(f"Error durante la verificación: {e}")
            self._restore_button()
            QMessageBox.critical(self, "Error", 
                               "Ocurrió un error al verificar las credenciales.")
        
        finally:
            if conn.is_connected():
                cursor.close()
                conn.close()
    
    def _restore_button(self):
        """Restaura el estado del botón de login."""
        self.login_button.setEnabled(True)
        self.login_button.setText("Iniciar Sesión")

class BotSignalHandler(QObject):
    """
    Clase para manejar señales referentes al bot:
    - Completado
    - Error
    - Advertencia
    """
    bot_completed = pyqtSignal(str)
    bot_error = pyqtSignal(str)
    bot_warning = pyqtSignal(str)

class MainApp(QMainWindow):
    """Ventana principal moderna para gestionar usuarios y ejecutar el bot."""
    
    def __init__(self, user_id, email):
        super().__init__()
        self.setWindowTitle("Panel de Control - Gestión de Bot")
        self.setGeometry(100, 100, 1200, 750)
        self.setMinimumSize(1000, 600)
        
        self.user_id = user_id
        self.email = email
        self.bot_mode = "headless"
        
        # Inicializar componentes del sistema
        self._initialize_system_components()
        
        # Configurar UI
        self._setup_ui()
        
        # Configurar logging
        self._setup_logging()
        
        # Iniciar timers
        self._start_timers()
        
        # Mostrar sección inicial
        self.mostrar_usuarios()
    
    def _initialize_system_components(self):
        """Inicializa todos los componentes del sistema."""
        # Manejador de señales
        self.signal_handler = BotSignalHandler()
        self.signal_handler.bot_completed.connect(self.on_bot_completed)
        self.signal_handler.bot_error.connect(self.on_bot_error)
        self.signal_handler.bot_warning.connect(self.on_bot_warning)
        
        # Programador
        self.scheduler = BackgroundScheduler()
        self.scheduler.start()
        self.bot_running = False
        
        # Agregar job inicial
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(
                self.run_bot_all, 
                'interval', 
                seconds=12, 
                id='bot_cycle', 
                replace_existing=True
            )
            logging.info("Job 'bot_cycle' añadido al scheduler.")
        
        # Executor con un solo worker
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.futures = []
        self.run_bot_all_lock = threading.Lock()
    
    def _setup_ui(self):
        """Configura toda la interfaz de usuario."""
        self.apply_modern_styles()
        
        # Widget central principal
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Sidebar izquierdo
        sidebar = self._create_sidebar()
        
        # Área de contenido central
        content_area = self._create_content_area()
        
        # Panel de logs derecho
        log_panel = self._create_log_panel()
        
        # Agregar componentes al layout principal
        main_layout.addWidget(sidebar)
        main_layout.addWidget(content_area)
        main_layout.addWidget(log_panel)
        
        # Configurar la barra de estado
        self.statusBar().showMessage(f"Conectado como: {self.email}")
    
    def _create_sidebar(self):
        """Crea el panel lateral de navegación."""
        sidebar_widget = QWidget()
        sidebar_widget.setObjectName("sidebar")
        sidebar_widget.setFixedWidth(250)
        
        sidebar_layout = QVBoxLayout(sidebar_widget)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)
        
        # Header del sidebar
        header = QWidget()
        header.setObjectName("sidebarHeader")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(20, 30, 20, 30)
        
        app_title = QLabel("Bot Manager")
        app_title.setObjectName("appTitle")
        
        user_label = QLabel(f"👤 {self.email.split('@')[0]}")
        user_label.setObjectName("userLabel")
        
        header_layout.addWidget(app_title)
        header_layout.addWidget(user_label)
        
        # Menú de navegación
        nav_widget = QWidget()
        nav_layout = QVBoxLayout(nav_widget)
        nav_layout.setContentsMargins(10, 20, 10, 10)
        nav_layout.setSpacing(5)
        
        # Botones de navegación
        self.users_button = self._create_nav_button("👥 Usuarios", "users")
        self.users_button.clicked.connect(self.mostrar_usuarios)
        
        # Estado del bot
        status_label = QLabel("Estado del Bot")
        status_label.setObjectName("sectionLabel")
        
        self.toggle_bot_button = self._create_action_button(
            "▶ Iniciar Ciclo Automático",
            "#4CAF50"
        )
        self.toggle_bot_button.clicked.connect(self.toggle_bot)
        
        # Indicador de estado
        self.status_indicator = QLabel()
        self.status_indicator.setObjectName("statusIndicator")
        self._update_status_indicator(False)
        
        # Agregar widgets al nav
        nav_layout.addWidget(self.users_button)
        nav_layout.addSpacing(20)
        nav_layout.addWidget(status_label)
        nav_layout.addWidget(self.toggle_bot_button)
        nav_layout.addWidget(self.status_indicator)
        nav_layout.addStretch()
        
        # Botón de cerrar sesión en la parte inferior
        self.logout_button = self._create_nav_button("🚪 Cerrar Sesión", "logout")
        self.logout_button.clicked.connect(self.cerrar_sesion)
        
        # Ensamblar sidebar
        sidebar_layout.addWidget(header)
        sidebar_layout.addWidget(nav_widget)
        sidebar_layout.addWidget(self.logout_button)
        
        return sidebar_widget
    
    def _create_nav_button(self, text, object_name):
        """Crea un botón de navegación estilizado."""
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(45)
        return button
    
    def _create_action_button(self, text, color):
        """Crea un botón de acción con color personalizado."""
        button = QPushButton(text)
        button.setObjectName("actionButton")
        button.setCursor(Qt.PointingHandCursor)
        button.setProperty("color", color)
        return button
    
    def _create_content_area(self):
        """Crea el área de contenido dinámico central."""
        content_widget = QWidget()
        content_widget.setObjectName("contentArea")
        
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(20, 20, 20, 20)
        
        # Área de contenido dinámico
        self.dynamic_content = QStackedWidget()
        content_layout.addWidget(self.dynamic_content)
        
        return content_widget
    
    def _create_log_panel(self):
        """Crea el panel de logs."""
        log_widget = QWidget()
        log_widget.setObjectName("logPanel")
        log_widget.setFixedWidth(350)
        
        log_layout = QVBoxLayout(log_widget)
        log_layout.setContentsMargins(15, 15, 15, 15)
        
        # Header del panel de logs
        log_header = QLabel("📋 Registro de Actividad")
        log_header.setObjectName("logHeader")
        
        # Área de logs
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setObjectName("logOutput")
        
        # Botón para limpiar logs
        clear_button = QPushButton("🗑️ Limpiar Logs")
        clear_button.setObjectName("clearLogButton")
        clear_button.setCursor(Qt.PointingHandCursor)
        clear_button.clicked.connect(self.log_output.clear)
        
        log_layout.addWidget(log_header)
        log_layout.addWidget(self.log_output)
        log_layout.addWidget(clear_button)
        
        return log_widget
    
    def _update_status_indicator(self, is_running):
        """Actualiza el indicador visual del estado del bot."""
        if is_running:
            self.status_indicator.setText("🟢 Bot Activo")
            self.status_indicator.setStyleSheet("color: #4CAF50; font-weight: bold;")
        else:
            self.status_indicator.setText("🔴 Bot Inactivo")
            self.status_indicator.setStyleSheet("color: #F44336; font-weight: bold;")
    
    def apply_modern_styles(self):
        """Aplica estilos modernos a toda la aplicación."""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f7fa;
            }
            
            /* Sidebar */
            #sidebar {
                background-color: #2c3e50;
                border-right: 1px solid #34495e;
            }
            
            #sidebarHeader {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 #34495e,
                    stop:1 #2c3e50
                );
                border-bottom: 2px solid #3498db;
            }
            
            #appTitle {
                font-size: 24px;
                font-weight: bold;
                color: white;
                margin-bottom: 5px;
            }
            
            #userLabel {
                font-size: 13px;
                color: #95a5a6;
            }
            
            #sectionLabel {
                font-size: 12px;
                color: #7f8c8d;
                font-weight: bold;
                padding: 10px;
                text-transform: uppercase;
            }
            
            /* Botones de navegación */
            QPushButton#users, QPushButton#logout {
                background-color: transparent;
                color: #ecf0f1;
                border: none;
                border-radius: 8px;
                padding: 12px 15px;
                text-align: left;
                font-size: 14px;
                margin: 2px 5px;
            }
            
            QPushButton#users:hover, QPushButton#logout:hover {
                background-color: #34495e;
            }
            
            QPushButton#users:pressed, QPushButton#logout:pressed {
                background-color: #3498db;
            }
            
            /* Botón de acción */
            #actionButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 12px;
                font-size: 13px;
                font-weight: 600;
                margin: 5px;
            }
            
            #actionButton:hover {
                background-color: #45a049;
            }
            
            #actionButton:pressed {
                background-color: #3d8b40;
            }
            
            /* Área de contenido */
            #contentArea {
                background-color: #ffffff;
                border-left: 1px solid #e0e0e0;
            }
            
            /* Panel de logs */
            #logPanel {
                background-color: #1e1e1e;
                border-left: 1px solid #2d2d2d;
            }
            
            #logHeader {
                color: #ffffff;
                font-size: 14px;
                font-weight: bold;
                padding: 5px;
                margin-bottom: 10px;
            }
            
            #logOutput {
                background-color: #0d1117;
                color: #58a6ff;
                border: 1px solid #30363d;
                border-radius: 6px;
                padding: 10px;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 12px;
            }
            
            #clearLogButton {
                background-color: #30363d;
                color: #c9d1d9;
                border: 1px solid #484f58;
                border-radius: 6px;
                padding: 8px;
                font-size: 12px;
                margin-top: 5px;
            }
            
            #clearLogButton:hover {
                background-color: #484f58;
                border-color: #6e7681;
            }
            
            /* Status Bar */
            QStatusBar {
                background-color: #2c3e50;
                color: #ecf0f1;
                border-top: 1px solid #34495e;
            }
        """)
    
    def _setup_logging(self):
        """Configura el sistema de logging para la UI."""
        self.log_handler = LogHandler()
        self.log_handler.log_message.connect(self.append_log)
        self.log_handler.log_warning.connect(self.show_warning)
        self.log_handler.log_error.connect(self.show_error)
        logging.getLogger().addHandler(self.log_handler)
        logging.getLogger().setLevel(logging.INFO)
    
    def _start_timers(self):
        """Inicia los timers del sistema."""
        # Timer para verificar futures
        self.futures_check_timer = QTimer()
        self.futures_check_timer.timeout.connect(self.check_futures)
        self.futures_check_timer.start(1000)
        
        # Timer para verificar scheduler
        self.scheduler_verification_timer = QTimer()
        self.scheduler_verification_timer.timeout.connect(self.verificar_scheduler)
        self.scheduler_verification_timer.start(60000)
    
    def mostrar_usuarios(self):
        """Muestra la sección de gestión de usuarios."""
        if self.dynamic_content.count() > 0:
            widget = self.dynamic_content.currentWidget()
            self.dynamic_content.removeWidget(widget)
            widget.deleteLater()
        
        user_management = UserManagementApp(self.user_id)
        self.dynamic_content.addWidget(user_management)
        self.dynamic_content.setCurrentWidget(user_management)
    
    def toggle_bot(self):
        """Alterna la activación del ciclo automático del bot."""
        if self.bot_running:
            self.stop_bot_cycle()
            self.toggle_bot_button.setText("▶ Iniciar Ciclo Automático")
            self._update_status_indicator(False)
        else:
            self.start_bot_cycle()
            self.toggle_bot_button.setText("⏸ Detener Ciclo Automático")
            self._update_status_indicator(True)
    
    def start_bot_cycle(self):
        """Inicia el ciclo automático del bot."""
        if self.bot_running:
            logging.warning("El ciclo automático ya está en ejecución.")
            return
        
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(
                self.run_bot_all,
                'interval',
                seconds=12,
                id='bot_cycle',
                replace_existing=True
            )
            logging.info("✅ Ciclo automático iniciado.")
        
        self.bot_running = True
        self.statusBar().showMessage("✅ Ciclo automático habilitado", 3000)
    
    def stop_bot_cycle(self):
        """Detiene el ciclo automático del bot."""
        if self.scheduler.get_job('bot_cycle'):
            try:
                self.scheduler.remove_job('bot_cycle')
                logging.info("⏹ Ciclo automático detenido.")
            except Exception as e:
                logging.error(f"Error al detener el ciclo: {e}")
        
        self.bot_running = False
        self.statusBar().showMessage("⏹ Ciclo automático deshabilitado", 3000)
    
    def run_bot_all(self):
        """Ejecuta el bot para todos los usuarios pendientes."""
        if stop_event.is_set():
            logging.error("❌ Ejecución detenida.")
            return
        
        if not self.run_bot_all_lock.acquire(blocking=False):
            logging.warning("⚠️ Ejecución ya en curso. Saltando...")
            return
        
        try:
            if self.futures and any(not f.done() for f in self.futures):
                logging.warning("⏳ Hay tareas en ejecución. Esperando...")
                return
            
            users = self.get_users_from_db()
            
            if not users:
                logging.info("ℹ️ No hay usuarios pendientes.")
                return
            
            if self.executor is None or self.executor._shutdown:
                self.executor = ThreadPoolExecutor(max_workers=1)
                logging.info("🔄 Executor reiniciado.")
            
            self.futures = []
            for user in users:
                future = self.executor.submit(ejecutar_flujo_usuario, user, self.bot_mode)
                self.futures.append(future)
            
            logging.info(f"Bot ejecutado para {len(users)} usuario(s).")
        
        finally:    
            self.run_bot_all_lock.release()
    
    def check_futures(self):
        """Verifica el estado de las tareas en ejecución."""
        if self.futures and all(f.done() for f in self.futures):
            logging.info("✅ Todas las tareas finalizadas.")
            self.futures = []
    
    def get_users_from_db(self):
        """Obtiene usuarios pendientes de la base de datos."""
        try:
            users = get_users_from_db(self.user_id, 'pending')
            return users
        except mysql.connector.Error as e:
            logging.error(f"❌ Error al obtener usuarios: {e}")
            return []
    
    def append_log(self, message):
        """Agrega un mensaje al log con timestamp."""
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}"
        self.log_output.append(formatted_message)
        
        # Auto-scroll al final
        scrollbar = self.log_output.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    def on_bot_completed(self, message):
        """Maneja la finalización del bot."""
        self.statusBar().showMessage(f"✅ {message}", 5000)
        logging.info(message)
    
    def on_bot_error(self, error_message):
        """Maneja errores del bot."""
        self.statusBar().showMessage(f"❌ Error: {error_message}", 5000)
        logging.error(error_message)
    
    def on_bot_warning(self, warning_message):
        """Maneja advertencias del bot."""
        self.statusBar().showMessage(f"⚠️ {warning_message}", 5000)
    
    def show_warning(self, message):
        """Muestra una advertencia."""
        self.statusBar().showMessage(f"⚠️ {message}", 4000)
    
    def show_error(self, message):
        """Muestra un error."""
        self.statusBar().showMessage(f"❌ {message}", 5000)
    
    def verificar_scheduler(self):
        """Verifica que el scheduler esté funcionando correctamente."""
        if self.bot_running and not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(
                self.run_bot_all,
                'interval',
                seconds=12,
                id='bot_cycle',
                replace_existing=True
            )
            logging.warning("🔄 Scheduler reanudado automáticamente.")
    
    def cerrar_sesion(self):
        """Cierra sesión y regresa al login."""
        confirm = QMessageBox.question(
            self,
            "Confirmar Cierre de Sesión",
            "¿Deseas cerrar sesión?\n\nSe detendrán todas las tareas en ejecución.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if confirm == QMessageBox.Yes:
            self.stop_bot_cycle()
            self.scheduler.shutdown(wait=False)
            if self.executor:
                self.executor.shutdown(wait=True)
            self.close()
            
            login = LoginWindow()
            login.show()
    
    def closeEvent(self, event):
        """Maneja el cierre de la aplicación."""
        reply = QMessageBox.question(
            self,
            'Confirmar Cierre',
            "¿Estás seguro de que deseas cerrar la aplicación?\n\n"
            "Todas las tareas en ejecución se detendrán.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            stop_event.set()
            
            if self.bot_running:
                self.stop_bot_cycle()
            
            if self.scheduler:
                self.scheduler.shutdown(wait=False)
                logging.info("Scheduler detenido.")
            
            if self.executor:
                self.executor.shutdown(wait=True)
                logging.info("Executor detenido.")
            
            event.accept()
        else:
            event.ignore()
class UserManagementApp(QWidget):
    """Sección moderna para la gestión de usuarios con diseño profesional."""
    
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id
        self._setup_ui()
        self.cargar_usuarios()
    
    def _setup_ui(self):
        """Configura la interfaz de usuario completa."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(20)
        
        # Header con título y estadísticas
        header = self._create_header()
        main_layout.addWidget(header)
        
        # Barra de herramientas con filtros y búsqueda
        toolbar = self._create_toolbar()
        main_layout.addWidget(toolbar)
        
        # Tabla de usuarios
        self.user_table = self._create_user_table()
        main_layout.addWidget(self.user_table)
        
        # Barra de acciones
        actions_bar = self._create_actions_bar()
        main_layout.addWidget(actions_bar)
        
        # Aplicar estilos
        self._apply_styles()
    
    def _create_header(self):
        """Crea el encabezado con título y estadísticas."""
        header_widget = QWidget()
        header_layout = QHBoxLayout(header_widget)
        header_layout.setContentsMargins(0, 0, 0, 0)
        
        # Título
        title_container = QWidget()
        title_layout = QVBoxLayout(title_container)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(5)
        
        title = QLabel("Gestión de Usuarios")
        title.setObjectName("pageTitle")
        
        subtitle = QLabel("Administra las citas y usuarios del sistema")
        subtitle.setObjectName("pageSubtitle")
        
        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)
        
        # Card de estadísticas
        self.stats_label = QLabel("Cargando...")
        self.stats_label.setObjectName("statsLabel")
        
        header_layout.addWidget(title_container)
        header_layout.addStretch()
        header_layout.addWidget(self.stats_label)
        
        return header_widget
    
    def _create_toolbar(self):
        """Crea la barra de herramientas con filtros y búsqueda."""
        toolbar_widget = QWidget()
        toolbar_widget.setObjectName("toolbar")
        toolbar_layout = QHBoxLayout(toolbar_widget)
        toolbar_layout.setContentsMargins(15, 10, 15, 10)
        toolbar_layout.setSpacing(10)
        
        # Búsqueda rápida
        search_container = QWidget()
        search_layout = QHBoxLayout(search_container)
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.setSpacing(5)
        
        search_icon = QLabel("Buscar:")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar por email...")
        self.search_input.setObjectName("searchInput")
        self.search_input.textChanged.connect(self._filter_table)
        
        search_layout.addWidget(search_icon)
        search_layout.addWidget(self.search_input)
        
        # Filtro por estado
        self.filter_label = QLabel("Estado:")
        self.filter_label.setObjectName("filterLabel")
        
        self.filter_combo = QComboBox()
        self.filter_combo.setObjectName("filterCombo")
        self.filter_combo.addItem("Todos")
        self.filter_combo.addItem("pending")
        self.filter_combo.addItem("agendado")
        self.filter_combo.addItem("authorized")
        
        self.filter_button = QPushButton("Aplicar Filtro")
        self.filter_button.setObjectName("filterButton")
        self.filter_button.clicked.connect(self.aplicar_filtro)
        
        # Botón de actualizar
        self.refresh_button = QPushButton("Actualizar")
        self.refresh_button.setObjectName("refreshButton")
        self.refresh_button.clicked.connect(self.cargar_usuarios)
        
        toolbar_layout.addWidget(search_container, 2)
        toolbar_layout.addWidget(self.filter_label)
        toolbar_layout.addWidget(self.filter_combo, 1)
        toolbar_layout.addWidget(self.filter_button)
        toolbar_layout.addStretch()
        toolbar_layout.addWidget(self.refresh_button)
        
        return toolbar_widget
    
    def _create_user_table(self):
        """Crea la tabla de usuarios con diseño moderno."""
        table = QTableWidget()
        table.setObjectName("userTable")
        
        # Configurar columnas
        table.setColumnCount(9)
        headers = [
            "ID", "Email", "Password", "Consulado", 
            "Consulado ASC", "Min Date", "Max Date", 
            "Estado", "Autorizado"
        ]
        table.setHorizontalHeaderLabels(headers)
        
        # Configuraciones de la tabla
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        
        # Ajustar tamaño de columnas
        header = table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        
        # Doble clic para editar
        table.doubleClicked.connect(self.abrir_editar_usuario)
        
        return table
    
    def _create_actions_bar(self):
        """Crea la barra de acciones con botones principales."""
        actions_widget = QWidget()
        actions_widget.setObjectName("actionsBar")
        actions_layout = QHBoxLayout(actions_widget)
        actions_layout.setContentsMargins(0, 10, 0, 0)
        actions_layout.setSpacing(10)
        
        # Botón añadir
        self.add_user_button = QPushButton("Añadir Usuario")
        self.add_user_button.setObjectName("addButton")
        self.add_user_button.clicked.connect(self.abrir_crear_usuario)
        
        # Botón editar
        self.edit_user_button = QPushButton("Editar Usuario")
        self.edit_user_button.setObjectName("editButton")
        self.edit_user_button.clicked.connect(self.abrir_editar_usuario)
        
        # Botón eliminar
        self.delete_user_button = QPushButton("Eliminar Usuario")
        self.delete_user_button.setObjectName("deleteButton")
        self.delete_user_button.clicked.connect(self.eliminar_usuario)
        
        actions_layout.addWidget(self.add_user_button)
        actions_layout.addWidget(self.edit_user_button)
        actions_layout.addWidget(self.delete_user_button)
        actions_layout.addStretch()
        
        return actions_widget
    
    def _apply_styles(self):
        """Aplica los estilos CSS a los componentes."""
        self.setStyleSheet("""
            #pageTitle {
                font-size: 24px;
                font-weight: bold;
                color: #2c3e50;
            }
            
            #pageSubtitle {
                font-size: 13px;
                color: #7f8c8d;
            }
            
            #statsLabel {
                background-color: #3498db;
                color: white;
                padding: 12px 20px;
                border-radius: 8px;
                font-size: 13px;
                font-weight: 600;
            }
            
            #toolbar {
                background-color: #f8f9fa;
                border-radius: 10px;
                border: 1px solid #e9ecef;
            }
            
            #filterLabel {
                font-size: 13px;
                color: #495057;
                font-weight: 600;
            }
            
            #searchInput {
                padding: 8px 12px;
                border: 2px solid #dee2e6;
                border-radius: 6px;
                font-size: 13px;
                background-color: white;
                min-width: 250px;
            }
            
            #searchInput:focus {
                border-color: #3498db;
            }
            
            #filterCombo {
                padding: 8px 12px;
                border: 2px solid #dee2e6;
                border-radius: 6px;
                font-size: 13px;
                background-color: white;
                min-width: 150px;
            }
            
            #filterButton, #refreshButton {
                background-color: #6c757d;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
            }
            
            #filterButton:hover, #refreshButton:hover {
                background-color: #5a6268;
            }
            
            #userTable {
                background-color: white;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                gridline-color: #e9ecef;
            }
            
            #userTable::item {
                padding: 8px;
            }
            
            #userTable::item:selected {
                background-color: #e3f2fd;
                color: #1976d2;
            }
            
            QHeaderView::section {
                background-color: #495057;
                color: white;
                padding: 10px;
                border: none;
                font-weight: 600;
                font-size: 12px;
            }
            
            #addButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
            }
            
            #addButton:hover {
                background-color: #218838;
            }
            
            #editButton {
                background-color: #ffc107;
                color: #212529;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
            }
            
            #editButton:hover {
                background-color: #e0a800;
            }
            
            #deleteButton {
                background-color: #dc3545;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
            }
            
            #deleteButton:hover {
                background-color: #c82333;
            }
        """)
    
    def _filter_table(self):
        """Filtra la tabla basándose en la búsqueda."""
        search_text = self.search_input.text().lower()
        
        for row in range(self.user_table.rowCount()):
            email_item = self.user_table.item(row, 1)
            if email_item:
                email = email_item.text().lower()
                should_show = search_text in email
                self.user_table.setRowHidden(row, not should_show)
    
    def _update_statistics(self, users):
        """Actualiza las estadísticas mostradas."""
        total = len(users)
        pending = sum(1 for u in users if u.get("status") == "pending")
        agendado = sum(1 for u in users if u.get("status") == "agendado")
        
        stats_text = f"Total: {total} | Pendientes: {pending} | Agendados: {agendado}"
        self.stats_label.setText(stats_text)

    def cargar_usuarios(self, status_filter=None):
        """Carga usuarios desde la DB, opcionalmente filtrados por estado."""
        try:
            if status_filter == "Todos" or status_filter is None:
                users = get_users_from_db(self.user_id)
            else:
                users = get_users_from_db(self.user_id, status_filter)
            
            # Actualizar estadísticas
            self._update_statistics(users)
            
            self.user_table.setRowCount(len(users))

            for row_idx, row in enumerate(users):
                self.user_table.setItem(row_idx, 0, QTableWidgetItem(str(row["id"])))
                self.user_table.setItem(row_idx, 1, QTableWidgetItem(str(row["email"])))
                
                # Password oculto con tooltip
                password_item = QTableWidgetItem("********")
                password_item.setToolTip(str(row["password"]))
                self.user_table.setItem(row_idx, 2, password_item)
                
                self.user_table.setItem(row_idx, 3, QTableWidgetItem(str(row["consulate"])))
                self.user_table.setItem(row_idx, 4, QTableWidgetItem(str(row.get("consulate_asc", ""))))
                self.user_table.setItem(row_idx, 5, QTableWidgetItem(str(row["min_consulate_date"])))
                self.user_table.setItem(row_idx, 6, QTableWidgetItem(str(row["max_consulate_date"])))
                
                # Estado con color
                status_item = QTableWidgetItem(str(row["status"]))
                status_colors = {
                    "pending": "#ffc107",
                    "agendado": "#28a745",
                    "authorized": "#17a2b8"
                }
                if row["status"] in status_colors:
                    status_item.setBackground(QColor(status_colors[row["status"]]))
                    status_item.setForeground(QColor("white"))
                self.user_table.setItem(row_idx, 7, status_item)
                
                autorizado = "Sí" if row.get("is_authorized") else "No"
                self.user_table.setItem(row_idx, 8, QTableWidgetItem(autorizado))
                
        except mysql.connector.Error as e:
            logging.error(f"Error al cargar usuarios: {e}")
            QMessageBox.critical(self, "Error", f"Error al cargar usuarios: {e}")

    def aplicar_filtro(self):
        """Aplica el filtro seleccionado en el combo box."""
        status_filter = self.filter_combo.currentText()
        self.search_input.clear()
        self.cargar_usuarios(status_filter)

    def abrir_crear_usuario(self):
        """Abre la ventana para añadir un nuevo usuario."""
        dialog = CreateUserDialog(self.user_id)
        dialog.exec_()
        self.cargar_usuarios()

    def abrir_editar_usuario(self):
        """Abre la ventana para editar un usuario seleccionado."""
        selected_row = self.user_table.currentRow()
        if selected_row == -1:
            QMessageBox.warning(self, "Advertencia", "Por favor, selecciona un usuario para editar.")
            return

        user_appointment_id = self.user_table.item(selected_row, 0).text()
        
        try:
            conn = conectar_db()
            if not conn:
                QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
                return
                
            cursor = conn.cursor(dictionary=True)
            query = """
                SELECT ua.id, ua.email, ua.consulate, ua.consulate_asc,
                    ua.min_consulate_date, ua.max_consulate_date, 
                    ua.status, ua.min_consulate_time, ua.max_consulate_time,
                    ua.min_asc_time, ua.max_asc_time,
                    u.is_authorized
                FROM user_appointments ua
                LEFT JOIN users u ON ua.user_id = u.id
                WHERE ua.id = %s
            """
            cursor.execute(query, (user_appointment_id,))
            user_data = cursor.fetchone()
            conn.close()
            
            if not user_data:
                QMessageBox.warning(self, "Error", "No se encontraron datos del usuario.")
                return
                
            user_data_for_dialog = {
                "id": user_data["id"],
                "email": user_data["email"],
                "consulate": user_data["consulate"],
                "consulate_asc": user_data.get("consulate_asc", ""),
                "min_date": str(user_data["min_consulate_date"]) if user_data["min_consulate_date"] else "",
                "max_date": str(user_data["max_consulate_date"]) if user_data["max_consulate_date"] else "",
                "min_consulate_time": str(user_data["min_consulate_time"]) if user_data["min_consulate_time"] else "07:00",
                "max_consulate_time": str(user_data["max_consulate_time"]) if user_data["max_consulate_time"] else "19:30",
                "min_asc_time": str(user_data["min_asc_time"]) if user_data.get("min_asc_time") else "",
                "max_asc_time": str(user_data["max_asc_time"]) if user_data.get("max_asc_time") else "",
                "status": user_data["status"],
                "is_authorized": user_data.get("is_authorized", False)
            }

            dialog = EditUserDialog(user_data_for_dialog, self)
            dialog.exec_()
            self.cargar_usuarios()
            
        except mysql.connector.Error as e:
            logging.error(f"Error al obtener datos del usuario: {e}")
            QMessageBox.critical(self, "Error", f"Error al obtener datos del usuario: {e}")

    def eliminar_usuario(self):
        """Elimina un usuario seleccionado de la base de datos."""
        selected_row = self.user_table.currentRow()
        if selected_row == -1:
            QMessageBox.warning(self, "Advertencia", "Por favor, selecciona un usuario para eliminar.")
            return

        user_id = self.user_table.item(selected_row, 0).text()

        confirm = QMessageBox.question(
            self, "Confirmar Eliminación",
            f"¿Estás seguro de que deseas eliminar al usuario con ID {user_id}?",
            QMessageBox.Yes | QMessageBox.No
        )

        if confirm == QMessageBox.No:
            return

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            query = "DELETE FROM user_appointments WHERE id = %s"
            cursor.execute(query, (user_id,))
            conn.commit()
            conn.close()
            QMessageBox.information(self, "Éxito", "Usuario eliminado correctamente.")
            self.cargar_usuarios()
        except mysql.connector.Error as e:
            logging.error(f"Error al eliminar usuario: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo eliminar el usuario: {e}")

    def autorizar_usuario(self):
        """Autoriza o desautoriza un usuario seleccionado."""
        selected_row = self.user_table.currentRow()
        if selected_row == -1:
            QMessageBox.warning(self, "Advertencia", "Por favor, selecciona un usuario para autorizar/desautorizar.")
            return

        user_id = self.user_table.item(selected_row, 0).text()
        current_authorization = self.user_table.item(selected_row, 8).text() == "Sí"
        new_authorization = not current_authorization

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            query = """
                UPDATE users
                SET is_authorized = %s, country = %s
                WHERE id = (SELECT user_id FROM user_appointments WHERE id = %s)
            """
            cursor.execute(query, (new_authorization, 'pe', user_id))
            conn.commit()
            conn.close()
            QMessageBox.information(
                self, 
                "Éxito", 
                f"Usuario {'autorizado' if new_authorization else 'desautorizado'} correctamente."
            )
            self.cargar_usuarios()
        except mysql.connector.Error as e:
            logging.error(f"Error al actualizar autorización del usuario: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo actualizar la autorización del usuario: {e}")
class CalendarDialog(QDialog):
    """Diálogo moderno para seleccionar fechas."""
    
    def __init__(self, parent=None, initial_date=None):
        super().__init__(parent)
        self.setWindowTitle("Seleccionar Fecha")
        self.setFixedSize(350, 320)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # Título
        title = QLabel("Selecciona una fecha")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 10px;
        """)
        layout.addWidget(title)
        
        # Calendario
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.setStyleSheet("""
            QCalendarWidget {
                background-color: white;
                border: 1px solid #dee2e6;
                border-radius: 8px;
            }
            QCalendarWidget QTableView {
                selection-background-color: #3498db;
                selection-color: white;
            }
            QCalendarWidget QWidget#qt_calendar_navigationbar {
                background-color: #3498db;
            }
            QCalendarWidget QToolButton {
                color: white;
                background-color: #3498db;
                border: none;
                padding: 5px;
            }
            QCalendarWidget QToolButton:hover {
                background-color: #2980b9;
            }
        """)
        
        if initial_date:
            self.calendar.setSelectedDate(initial_date)
        
        layout.addWidget(self.calendar)
        
        # Botones
        buttons_layout = QHBoxLayout()
        
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.clicked.connect(self.reject)
        self.cancel_button.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)
        
        self.ok_button = QPushButton("Aceptar")
        self.ok_button.clicked.connect(self.accept)
        self.ok_button.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        
        buttons_layout.addWidget(self.cancel_button)
        buttons_layout.addWidget(self.ok_button)
        layout.addLayout(buttons_layout)
        
        self.setLayout(layout)
    
    def selected_date(self):
        return self.calendar.selectedDate()


class CreateUserDialog(QDialog):
    """Diálogo moderno para crear nuevos usuarios."""
    
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id
        self.setWindowTitle("Crear Nuevo Usuario")
        self.setFixedSize(500, 600)
        
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(25, 25, 25, 25)
        main_layout.setSpacing(20)
        
        # Título
        title = QLabel("Crear Nuevo Usuario")
        title.setStyleSheet("""
            font-size: 20px;
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 10px;
        """)
        main_layout.addWidget(title)
        
        # Scroll area para el formulario
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)
        form_layout.setSpacing(15)
        
        # Email
        email_label = QLabel("Email:")
        email_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("usuario@ejemplo.com")
        
        # Contraseña
        password_label = QLabel("Contraseña:")
        password_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("Ingresa la contraseña")
        
        # Consulado
        consulate_label = QLabel("Consulado:")
        consulate_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.consulate_combo = QComboBox()
        self.consulate_combo.addItems([
            "Ciudad Juarez", "Guadalajara", "Hermosillo", "Matamoros", "Merida",
            "Mexico City", "Monterrey", "Nogales", "Nuevo Laredo", "Tijuana"
        ])
        self.consulate_combo.setCurrentText("Mexico City")
        
        # Consulado ASC
        consulate_asc_label = QLabel("Consulado ASC:")
        consulate_asc_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.consulate_asc_combo = QComboBox()
        self.consulate_asc_combo.addItems([
            "Ciudad Juarez ASC", "Guadalajara ASC", "Hermosillo ASC", "Matamoros ASC",
            "Merida ASC", "Mexico City ASC", "Monterrey ASC", "Nogales ASC",
            "Nuevo Laredo ASC", "Tijuana ASC"
        ])
        self.consulate_asc_combo.setCurrentText("Mexico City ASC")
        
        # Fecha mínima
        min_date_label = QLabel("Fecha Mínima:")
        min_date_label.setStyleSheet("font-weight: 600; color: #495057;")
        min_date_container = QHBoxLayout()
        self.min_date_input = QLineEdit()
        self.min_date_input.setPlaceholderText("Haz clic para seleccionar")
        self.min_date_input.setReadOnly(True)
        min_date_button = QPushButton("📅")
        min_date_button.setFixedWidth(40)
        min_date_button.clicked.connect(self.abrir_calendario_min)
        min_date_container.addWidget(self.min_date_input)
        min_date_container.addWidget(min_date_button)
        
        # Fecha máxima
        max_date_label = QLabel("Fecha Máxima:")
        max_date_label.setStyleSheet("font-weight: 600; color: #495057;")
        max_date_container = QHBoxLayout()
        self.max_date_input = QLineEdit()
        self.max_date_input.setPlaceholderText("Haz clic para seleccionar")
        self.max_date_input.setReadOnly(True)
        max_date_button = QPushButton("📅")
        max_date_button.setFixedWidth(40)
        max_date_button.clicked.connect(self.abrir_calendario_max)
        max_date_container.addWidget(self.max_date_input)
        max_date_container.addWidget(max_date_button)
        
        # Info sobre horas por defecto
        info_label = QLabel("ℹ️ Las horas se establecerán automáticamente (07:00 - 19:30)")
        info_label.setStyleSheet("""
            background-color: #e7f3ff;
            color: #004085;
            padding: 10px;
            border-radius: 5px;
            font-size: 12px;
        """)
        info_label.setWordWrap(True)
        
        # Agregar campos al formulario
        form_layout.addWidget(email_label)
        form_layout.addWidget(self.email_input)
        form_layout.addWidget(password_label)
        form_layout.addWidget(self.password_input)
        form_layout.addWidget(consulate_label)
        form_layout.addWidget(self.consulate_combo)
        form_layout.addWidget(consulate_asc_label)
        form_layout.addWidget(self.consulate_asc_combo)
        form_layout.addWidget(min_date_label)
        form_layout.addLayout(min_date_container)
        form_layout.addWidget(max_date_label)
        form_layout.addLayout(max_date_container)
        form_layout.addWidget(info_label)
        form_layout.addStretch()
        
        scroll.setWidget(form_widget)
        main_layout.addWidget(scroll)
        
        # Botones de acción
        buttons_layout = QHBoxLayout()
        
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.clicked.connect(self.reject)
        
        self.save_button = QPushButton("Guardar Usuario")
        self.save_button.clicked.connect(self.guardar_usuario)
        
        buttons_layout.addWidget(self.cancel_button)
        buttons_layout.addWidget(self.save_button)
        main_layout.addLayout(buttons_layout)
        
        self.setLayout(main_layout)
        
        # Aplicar estilos
        self.setStyleSheet("""
            QDialog {
                background-color: #f8f9fa;
            }
            QLineEdit, QComboBox {
                padding: 10px;
                border: 2px solid #dee2e6;
                border-radius: 5px;
                font-size: 13px;
                background-color: white;
            }
            QLineEdit:focus, QComboBox:focus {
                border-color: #3498db;
            }
            QLineEdit:read-only {
                background-color: #f8f9fa;
            }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton#cancel_button {
                background-color: #6c757d;
            }
            QPushButton#cancel_button:hover {
                background-color: #5a6268;
            }
        """)
        
        self.cancel_button.setObjectName("cancel_button")
    
    def abrir_calendario_min(self):
        """Abre el calendario para seleccionar fecha mínima."""
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.min_date_input.setText(fecha)
    
    def abrir_calendario_max(self):
        """Abre el calendario para seleccionar fecha máxima."""
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.max_date_input.setText(fecha)
    
    def guardar_usuario(self):
        """Guarda un nuevo usuario en la base de datos con estado 'pending' y horas por defecto."""
        if stop_event.is_set():
            logging.error("Ejecución detenida. No se puede crear un nuevo usuario.")
            QMessageBox.warning(self, "Advertencia", "El sistema está detenido. No se pueden crear usuarios.")
            return
        
        # Obtener datos
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        consulate = self.consulate_combo.currentText()
        consulate_asc = self.consulate_asc_combo.currentText()
        status = "pending"
        min_date = self.min_date_input.text().strip()
        max_date = self.max_date_input.text().strip()
        
        # Validar campos requeridos
        if not email or not password or not consulate or not consulate_asc or not min_date or not max_date:
            QMessageBox.warning(
                self, 
                "Campos Incompletos", 
                "Por favor, completa todos los campos antes de guardar."
            )
            return
        
        # Validar formato de email
        if "@" not in email or "." not in email:
            QMessageBox.warning(
                self,
                "Email Inválido",
                "Por favor, ingresa un correo electrónico válido."
            )
            return
        
        # Conectar a la base de datos
        conn = conectar_db()
        if not conn:
            QMessageBox.critical(
                self, 
                "Error de Conexión", 
                "No se pudo conectar a la base de datos."
            )
            return
        
        try:
            cursor = conn.cursor()
            query = """
                INSERT INTO user_appointments (
                    user_id, email, password, consulate, consulate_asc,
                    min_consulate_date, max_consulate_date,
                    min_asc_date, max_asc_date,
                    status, min_consulate_time, max_consulate_time,
                    min_asc_time, max_asc_time
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            
            # Horas por defecto
            default_min_time = "07:00"
            default_max_time = "19:30"
            
            cursor.execute(query, (
                self.user_id, email, password, consulate, consulate_asc,
                min_date, max_date,
                min_date, max_date,
                status,
                default_min_time, default_max_time,
                default_min_time, default_max_time
            ))
            
            conn.commit()
            conn.close()
            
            QMessageBox.information(
                self, 
                "Usuario Creado", 
                f"El usuario '{email}' ha sido creado exitosamente.\n\n"
                f"Horas establecidas: {default_min_time} - {default_max_time}"
            )
            self.accept()
            
        except mysql.connector.Error as e:
            logging.error(f"Error al guardar usuario: {e}")
            QMessageBox.critical(
                self, 
                "Error al Guardar", 
                f"No se pudo guardar el usuario en la base de datos:\n{str(e)}"
            )
 
class EditUserDialog(QDialog):
    """Diálogo moderno para editar usuarios existentes."""
    
    def __init__(self, user_data, parent=None):
        super().__init__(parent)
        self.user_data = user_data
        self.setWindowTitle("Editar Usuario")
        self.setFixedSize(500, 650)
        
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(25, 25, 25, 25)
        main_layout.setSpacing(20)
        
        # Título
        title = QLabel("Editar Usuario")
        title.setStyleSheet("""
            font-size: 20px;
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 10px;
        """)
        main_layout.addWidget(title)
        
        # Scroll area para el formulario
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)
        form_layout.setSpacing(15)
        
        # Email
        email_label = QLabel("Email:")
        email_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.email_input = QLineEdit()
        self.email_input.setText(self.user_data["email"])
        
        # Consulado
        consulate_label = QLabel("Consulado:")
        consulate_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.consulate_combo = QComboBox()
        self.consulate_combo.addItems([
            "Ciudad Juarez", "Guadalajara", "Hermosillo", "Matamoros", "Merida",
            "Mexico City", "Monterrey", "Nogales", "Nuevo Laredo", "Tijuana"
        ])
        current_consulate = self.user_data.get("consulate", "")
        index = self.consulate_combo.findText(current_consulate)
        if index >= 0:
            self.consulate_combo.setCurrentIndex(index)
        else:
            self.consulate_combo.addItem(current_consulate)
            self.consulate_combo.setCurrentText(current_consulate)
        
        # Consulado ASC
        consulate_asc_label = QLabel("Consulado ASC:")
        consulate_asc_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.consulate_asc_combo = QComboBox()
        self.consulate_asc_combo.addItems([
            "Ciudad Juarez ASC", "Guadalajara ASC", "Hermosillo ASC", "Matamoros ASC",
            "Merida ASC", "Mexico City ASC", "Monterrey ASC", "Nogales ASC",
            "Nuevo Laredo ASC", "Tijuana ASC"
        ])
        current_consulate_asc = self.user_data.get("consulate_asc", "")
        index_asc = self.consulate_asc_combo.findText(current_consulate_asc)
        if index_asc >= 0:
            self.consulate_asc_combo.setCurrentIndex(index_asc)
        else:
            self.consulate_asc_combo.addItem(current_consulate_asc)
            self.consulate_asc_combo.setCurrentText(current_consulate_asc)
        
        # Estado
        status_label = QLabel("Estado:")
        status_label.setStyleSheet("font-weight: 600; color: #495057;")
        self.status_combo = QComboBox()
        self.status_combo.addItems(["pending", "agendado", "no authorized"])
        current_status = self.user_data.get("status", "pending")
        index_status = self.status_combo.findText(current_status)
        if index_status >= 0:
            self.status_combo.setCurrentIndex(index_status)
        else:
            self.status_combo.addItem(current_status)
            self.status_combo.setCurrentText(current_status)
        
        # Fecha mínima
        min_date_label = QLabel("Fecha Mínima:")
        min_date_label.setStyleSheet("font-weight: 600; color: #495057;")
        min_date_container = QHBoxLayout()
        self.min_date_input = QLineEdit()
        self.min_date_input.setPlaceholderText("Haz clic para seleccionar")
        self.min_date_input.setReadOnly(True)
        self.min_date_input.setText(self.user_data.get("min_date", ""))
        min_date_button = QPushButton("Calendario")
        min_date_button.setFixedWidth(80)
        min_date_button.clicked.connect(self.abrir_calendario_min)
        min_date_container.addWidget(self.min_date_input)
        min_date_container.addWidget(min_date_button)
        
        # Fecha máxima
        max_date_label = QLabel("Fecha Máxima:")
        max_date_label.setStyleSheet("font-weight: 600; color: #495057;")
        max_date_container = QHBoxLayout()
        self.max_date_input = QLineEdit()
        self.max_date_input.setPlaceholderText("Haz clic para seleccionar")
        self.max_date_input.setReadOnly(True)
        self.max_date_input.setText(self.user_data.get("max_date", ""))
        max_date_button = QPushButton("Calendario")
        max_date_button.setFixedWidth(80)
        max_date_button.clicked.connect(self.abrir_calendario_max)
        max_date_container.addWidget(self.max_date_input)
        max_date_container.addWidget(max_date_button)
        
        # Checkbox de autorización
        self.is_authorized_checkbox = QCheckBox("Autorizado para Acceder")
        self.is_authorized_checkbox.setChecked(self.user_data.get("is_authorized", False))
        self.is_authorized_checkbox.setStyleSheet("""
            QCheckBox {
                font-size: 13px;
                font-weight: 600;
                color: #495057;
                padding: 10px;
            }
            QCheckBox::indicator {
                width: 20px;
                height: 20px;
            }
        """)
        
        # Info sobre horas
        info_label = QLabel("Las horas de cita se mantienen sin cambios")
        info_label.setStyleSheet("""
            background-color: #fff3cd;
            color: #856404;
            padding: 10px;
            border-radius: 5px;
            font-size: 12px;
        """)
        info_label.setWordWrap(True)
        
        # Agregar campos al formulario
        form_layout.addWidget(email_label)
        form_layout.addWidget(self.email_input)
        form_layout.addWidget(consulate_label)
        form_layout.addWidget(self.consulate_combo)
        form_layout.addWidget(consulate_asc_label)
        form_layout.addWidget(self.consulate_asc_combo)
        form_layout.addWidget(status_label)
        form_layout.addWidget(self.status_combo)
        form_layout.addWidget(min_date_label)
        form_layout.addLayout(min_date_container)
        form_layout.addWidget(max_date_label)
        form_layout.addLayout(max_date_container)
        form_layout.addWidget(self.is_authorized_checkbox)
        form_layout.addWidget(info_label)
        form_layout.addStretch()
        
        scroll.setWidget(form_widget)
        main_layout.addWidget(scroll)
        
        # Botones de acción
        buttons_layout = QHBoxLayout()
        
        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.clicked.connect(self.reject)
        
        self.save_button = QPushButton("Guardar Cambios")
        self.save_button.clicked.connect(self.guardar_cambios)
        
        buttons_layout.addWidget(self.cancel_button)
        buttons_layout.addWidget(self.save_button)
        main_layout.addLayout(buttons_layout)
        
        self.setLayout(main_layout)
        
        # Aplicar estilos
        self.setStyleSheet("""
            QDialog {
                background-color: #f8f9fa;
            }
            QLineEdit, QComboBox {
                padding: 10px;
                border: 2px solid #dee2e6;
                border-radius: 5px;
                font-size: 13px;
                background-color: white;
            }
            QLineEdit:focus, QComboBox:focus {
                border-color: #ffc107;
            }
            QLineEdit:read-only {
                background-color: #f8f9fa;
            }
            QPushButton {
                background-color: #ffc107;
                color: #212529;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #e0a800;
            }
            QPushButton#cancel_button {
                background-color: #6c757d;
                color: white;
            }
            QPushButton#cancel_button:hover {
                background-color: #5a6268;
            }
        """)
        
        self.cancel_button.setObjectName("cancel_button")
    
    def abrir_calendario_min(self):
        """Abre el calendario para seleccionar fecha mínima."""
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.min_date_input.setText(fecha)
    
    def abrir_calendario_max(self):
        """Abre el calendario para seleccionar fecha máxima."""
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.max_date_input.setText(fecha)
    
    def guardar_cambios(self):
        """Guarda los cambios realizados al usuario, manteniendo las horas existentes."""
        if stop_event.is_set():
            logging.error("Ejecución detenida. No se puede editar el usuario.")
            QMessageBox.warning(self, "Advertencia", "El sistema está detenido. No se pueden guardar cambios.")
            return
        
        # Obtener datos
        new_email = self.email_input.text().strip()
        new_consulate = self.consulate_combo.currentText()
        new_consulate_asc = self.consulate_asc_combo.currentText()
        new_status = self.status_combo.currentText()
        new_min_date = self.min_date_input.text().strip()
        new_max_date = self.max_date_input.text().strip()
        is_authorized = self.is_authorized_checkbox.isChecked()
        
        # Validar campos requeridos
        if not new_email or not new_consulate or not new_consulate_asc or not new_min_date or not new_max_date:
            QMessageBox.warning(
                self, 
                "Campos Incompletos", 
                "Por favor, completa todos los campos antes de guardar."
            )
            return
        
        # Validar formato de email
        if "@" not in new_email or "." not in new_email:
            QMessageBox.warning(
                self,
                "Email Inválido",
                "Por favor, ingresa un correo electrónico válido."
            )
            return
        
        # Conectar a la base de datos
        conn = conectar_db()
        if not conn:
            QMessageBox.critical(
                self, 
                "Error de Conexión", 
                "No se pudo conectar a la base de datos."
            )
            return
        
        try:
            cursor = conn.cursor()
            
            # Actualizar la cita en user_appointments
            query = """
                UPDATE user_appointments
                SET email = %s, consulate = %s, consulate_asc = %s, 
                    min_consulate_date = %s, max_consulate_date = %s, 
                    min_asc_date = %s, max_asc_date = %s, status = %s
                WHERE id = %s
            """
            cursor.execute(query, (
                new_email, new_consulate, new_consulate_asc, 
                new_min_date, new_max_date,
                new_min_date, new_max_date,
                new_status, self.user_data["id"]
            ))
            
            # Actualizar la autorización en la tabla users
            query_auth = """
                UPDATE users
                SET is_authorized = %s, country = %s
                WHERE id = (SELECT user_id FROM user_appointments WHERE id = %s)
            """
            cursor.execute(query_auth, (is_authorized, 'mx', self.user_data["id"]))
            
            conn.commit()
            conn.close()
            
            QMessageBox.information(
                self, 
                "Cambios Guardados", 
                f"El usuario '{new_email}' ha sido actualizado exitosamente.\n\n"
                f"Estado: {new_status}\n"
                f"Autorizado: {'Sí' if is_authorized else 'No'}"
            )
            self.accept()
            
        except mysql.connector.Error as e:
            logging.error(f"Error al actualizar usuario: {e}")
            QMessageBox.critical(
                self, 
                "Error al Actualizar", 
                f"No se pudo actualizar el usuario en la base de datos:\n{str(e)}"
            )
            
if __name__ == "__main__":
    import sys
    import traceback
    
    def exception_hook(exctype, value, tb):
        error_msg = "".join(traceback.format_exception(exctype, value, tb))
        print("ERROR COMPLETO:")
        print(error_msg)
        logging.error("Un error no manejado ocurrió:")
        logging.error(error_msg)
        QMessageBox.critical(None, "Error Crítico", f"Ocurrió un error inesperado:\n\n{error_msg}")
        sys.exit(1)

    sys.excepthook = exception_hook

    try:
        print("1. Iniciando QApplication...")
        app = QApplication(sys.argv)
        print("2. QApplication creada correctamente")
        
        print("3. Creando LoginWindow...")
        login = LoginWindow()
        print("4. LoginWindow creada correctamente")
        
        print("5. Mostrando ventana...")
        login.show()
        print("6. Ventana mostrada, iniciando event loop...")
        
        sys.exit(app.exec_())
    except Exception as e:
        print(f"ERROR EN INICIO: {e}")
        traceback.print_exc()
