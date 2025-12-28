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
    QStackedWidget, QComboBox, QCheckBox, QScrollArea
)
from PyQt5.QtCore import Qt, QDate, pyqtSignal, QObject, pyqtSlot, QTimer
from PyQt5.QtGui import QFont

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
            
            #chrome_options.add_argument("--disable-software-rasterizer")
            #chrome_options.add_argument("--enable-features=NetworkService,NetworkServiceInProcess")
            #chrome_options.add_argument('--disable-blink-features=AutomationControlled')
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
class LoginWindow(QMainWindow):
    """Ventana principal para el inicio de Sesión."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Inicio de Sesión")
        self.setGeometry(300, 100, 400, 300)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #F5F5F5;
            }
            QLabel {
                font-size: 14px;
            }
            QLineEdit {
                font-size: 14px;
                padding: 5px;
                border: 1px solid #DDDDDD;
                border-radius: 5px;
            }
            QPushButton {
                font-size: 14px;
                padding: 8px;
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #45A049;
            }
        """)

        layout = QVBoxLayout()
        self.email_label = QLabel("Correo Electrónico:")
        self.email_input = QLineEdit()

        self.password_label = QLabel("Contraseña:")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)

        self.login_button = QPushButton("Iniciar Sesión")
        self.login_button.clicked.connect(self.verificar_credenciales)

        layout.addWidget(self.email_label)
        layout.addWidget(self.email_input)
        layout.addWidget(self.password_label)
        layout.addWidget(self.password_input)
        layout.addWidget(self.login_button)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    def verificar_credenciales(self):
        """Verifica las credenciales ingresadas por el usuario."""
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        device_id = obtener_device_id()

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor(dictionary=True)
            query = "SELECT id, is_authorized FROM users WHERE email = %s AND password = %s"
            cursor.execute(query, (email, password))
            user = cursor.fetchone()
            conn.close()

            if user:
                if user.get("is_authorized"):
                    QMessageBox.information(self, "Éxito", "Inicio de sesión exitoso.")
                    self.main_app = MainApp(user["id"], email)
                    self.main_app.show()
                    self.close()
                else:
                    QMessageBox.critical(self, "No Autorizado", "Tu cuenta no está autorizada para acceder a la aplicación.")
            else:
                QMessageBox.critical(self, "Error", "Credenciales incorrectas.")
        except mysql.connector.Error as e:
            logging.error(f"Error durante la verificación de credenciales: {e}")
            QMessageBox.critical(self, "Error", "Hubo un problema al verificar las credenciales.")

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
    """Ventana principal para gestionar usuarios y ejecutar el bot."""
    def __init__(self, user_id, email):
        super().__init__()
        self.setWindowTitle("Gestión de Usuarios")
        self.setGeometry(100, 100, 1000, 700)
        self.user_id = user_id
        self.email = email
        self.bot_mode = "headless"  # Modo por defecto: headless

        # Inicializar manejador de señales
        self.signal_handler = BotSignalHandler()
        self.signal_handler.bot_completed.connect(self.on_bot_completed)
        self.signal_handler.bot_error.connect(self.on_bot_error)
        self.signal_handler.bot_warning.connect(self.on_bot_warning)

        # Inicializar programador
        self.scheduler = BackgroundScheduler()
        self.scheduler.start()
        self.bot_running = False  # Estado del bot automático

        # Agregar job 'bot_cycle' al scheduler
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)
            logging.info("Job 'bot_cycle' añadido al scheduler.")
        else:
            logging.info("Job 'bot_cycle' ya existe en el scheduler.")

        # Timer para verificar el scheduler
        self.scheduler_verification_timer = QTimer()
        self.scheduler_verification_timer.timeout.connect(self.verificar_scheduler)
        self.scheduler_verification_timer.start(60000)  # 1 minuto

        # Inicializar ThreadPoolExecutor como atributo de instancia con max_workers=1
        self.executor = ThreadPoolExecutor(max_workers=1)  # Valor fijo: 1 navegador

        self.futures = []

        # Inicializar bloqueo para run_bot_all
        self.run_bot_all_lock = threading.Lock()

        self.setStyleSheet("""
            QMainWindow {
                background-color: #FFFFFF;
            }
            QPushButton {
                background-color: #3F51B5;
                color: white;
                border: none;
                padding: 10px;
                font-size: 14px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #303F9F;
            }
            QPushButton:checked {
                background-color: #00C853;
            }
            QLabel {
                font-size: 16px;
                font-weight: bold;
            }
        """)

        # Layout principal
        sidebar = QVBoxLayout()

        # Botones principales
        self.users_button = QPushButton("Usuarios")
        self.users_button.clicked.connect(self.mostrar_usuarios)

       
        

        self.toggle_bot_button = QPushButton("Habilitar Ciclo Automático")
        self.toggle_bot_button.clicked.connect(self.toggle_bot)

        self.logout_button = QPushButton("Cerrar Sesión")
        self.logout_button.clicked.connect(self.cerrar_sesion)

        # Botón para modo headless (checkable)
        # self.bot_mode_headless = QPushButton("Oculto (sin navegador)")
        # self.bot_mode_headless.setCheckable(True)
        # self.bot_mode_headless.clicked.connect(lambda: self.set_bot_mode("headless"))
        # self.bot_mode_headless.setChecked(True)  # Por defecto en headless

        # Añadir los botones al sidebar
        # mode_buttons_layout = QHBoxLayout()
        # mode_buttons_layout.addWidget(self.bot_mode_headless)
        # sidebar.addLayout(mode_buttons_layout)
        sidebar.addWidget(self.users_button)
     
        sidebar.addWidget(self.toggle_bot_button)

        # Contenedor dinámico
        self.dynamic_content = QStackedWidget()

        # Widget de logs
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setStyleSheet("background-color: #000; color: #0f0;")

        # Layout contenedor
        container = QWidget()
        container_layout = QHBoxLayout()
        sidebar_widget = QWidget()
        sidebar_widget.setLayout(sidebar)
        container_layout.addWidget(sidebar_widget, 1)
        container_layout.addWidget(self.dynamic_content, 3)
        container_layout.addWidget(self.log_output, 2)
        container.setLayout(container_layout)
        self.setCentralWidget(container)

        # Configurar logger para la UI
        self.log_handler = LogHandler()
        self.log_handler.log_message.connect(self.append_log)
        self.log_handler.log_warning.connect(self.show_warning)
        self.log_handler.log_error.connect(self.show_error)
        logging.getLogger().addHandler(self.log_handler)
        logging.getLogger().setLevel(logging.INFO)  # Capturar más detalles

        # Timer que revisa periódicamente si han terminado las tareas
        self.futures_check_timer = QTimer()
        self.futures_check_timer.timeout.connect(self.check_futures)
        self.futures_check_timer.start(1000)
        self.futures = []

        # Mostrar sección inicial
        self.mostrar_usuarios()

    def set_bot_mode(self, mode):
        """Cambia el modo del bot y actualiza el estado visual de los botones."""
        self.bot_mode = mode
        if mode == "headless":
            self.bot_mode_headless.setChecked(True)
            logging.info("Modo del bot cambiado a: headless")
        else:
            self.bot_mode_headless.setChecked(False)
            logging.info(f"Modo del bot cambiado a: {self.bot_mode}")
        # Puedes agregar más lógica si tienes otros modos

    def mostrar_usuarios(self):
        """Muestra la sección de gestión de usuarios en el QStackedWidget."""
        if self.dynamic_content.count() > 0:
            widget = self.dynamic_content.currentWidget()
            self.dynamic_content.removeWidget(widget)
            widget.deleteLater()

        user_management = UserManagementApp(self.user_id)
        self.dynamic_content.addWidget(user_management)
        self.dynamic_content.setCurrentWidget(user_management)

    def cerrar_sesion(self):
        """Cierra sesión y regresa a la pantalla de login."""
        confirm = QMessageBox.question(
            self, "Confirmar Cierre",
            "¿Deseas cerrar sesión?", QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            self.stop_bot_cycle()
            self.scheduler.shutdown(wait=False)
            if self.executor:
                self.executor.shutdown(wait=True)
            self.close()
            login = LoginWindow()
            login.show()

    def run_bot_all(self):
        """
        Ejecuta el bot para todos los usuarios con estado 'pending' (exclusivamente)
        que pertenezcan al user_id actual.
        """
        if stop_event.is_set():
            logging.error("Ejecución detenida. No se puede ejecutar el bot.")
            return

        # Intentar adquirir el bloqueo sin bloquear
        if not self.run_bot_all_lock.acquire(blocking=False):
            logging.warning("run_bot_all ya está en ejecución. Saltando esta ejecución.")
            return

        try:
            # No se lanzan nuevos bots si aún hay tareas sin terminar
            if self.futures and any(not f.done() for f in self.futures):
                logging.error("Aún hay tareas en ejecución. Espera a que terminen para lanzar nuevos navegadores.")
                return

            # Exclusivamente usuarios en estado pending
            users = self.get_users_from_db()  # Usará el método que fuerza 'pending'

            if not users:
                logging.info("No hay usuarios en estado 'pending' para procesar.")
                return

            # Dado que solo permitimos un navegador, no necesitamos dividir en lotes
            # Browser count está fijado en 1, así que omitimos esa lógica

            # Reiniciar el executor si está cerrado
            if self.executor is None or self.executor._shutdown:
                self.executor = ThreadPoolExecutor(max_workers=1)
                logging.info("ThreadPoolExecutor reiniciado.")

  
            self.futures = []
            for user in users:
                future = self.executor.submit(ejecutar_flujo_usuario, user, self.bot_mode)
                self.futures.append(future)

            logging.info(f"El bot ha sido ejecutado para {len(users)} usuario(s) (pending) con 1 navegador en paralelo.")
        finally:
            # Liberar el bloqueo al finalizar
            self.run_bot_all_lock.release()

    def check_futures(self):
        """Revisa si todas las futures han finalizado, re-habilitando el botón al terminar."""
        if self.futures:
            if all(f.done() for f in self.futures):
             
                logging.info("Todas las tareas del bot han finalizado.")
                self.futures = []

    def toggle_bot(self):
        """Alterna la activación del ciclo automático del bot."""
        if self.bot_running:
            self.stop_bot_cycle()
            self.toggle_bot_button.setText("Habilitar Ciclo Automático")
      
        else:
            self.start_bot_cycle()
            self.toggle_bot_button.setText("Deshabilitar Ciclo Automático")
         

    def start_bot_cycle(self):
        """Inicia el ciclo automático con un intervalo."""
        if self.bot_running:
            logging.error("El ciclo automático ya está en ejecución.")
            return

        # Añadir job 'bot_cycle' al scheduler si no existe
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)
            logging.info("Job 'bot_cycle' añadido al scheduler.")
        else:
            logging.info("Job 'bot_cycle' ya existe en el scheduler.")

        self.bot_running = True
        QMessageBox.information(self, "Ciclo Automático", "El ciclo automático del bot se ha habilitado.")
       

    def stop_bot_cycle(self):
        """Detiene el ciclo automático del bot."""
        if self.scheduler.get_job('bot_cycle'):
            try:
                self.scheduler.remove_job('bot_cycle')
                logging.info("Job 'bot_cycle' removido del scheduler.")
            except Exception as e:
                logging.error(f"No se pudo detener el ciclo automático: {e}")
        else:
            logging.error("Job 'bot_cycle' no existe en el scheduler.")

        self.bot_running = False
        QMessageBox.information(self, "Ciclo Automático", "El ciclo automático del bot se ha deshabilitado.")
     

    def get_users_from_db(self):
        """Obtiene los usuarios con estado 'pending' para el user_id actual."""
        try:
            # Forzamos a 'pending' para filtrar solo usuarios pendientes
            users = get_users_from_db(self.user_id, 'pending')
            return users
        except mysql.connector.Error as e:
            logging.error(f"Error al obtener usuarios de la base de datos: {e}")
            QMessageBox.critical(self, "Error", "Error al obtener usuarios de la base de datos.")
            return []

    def append_log(self, message):
        """Agrega un mensaje de log al widget de texto."""
        self.log_output.append(message)

    def on_bot_completed(self, message):
        """Muestra un mensaje cuando el bot termina."""
        QMessageBox.information(self, "Completado", message)

    def on_bot_error(self, error_message):
        """Muestra un mensaje cuando ocurre un error en el bot."""
        QMessageBox.critical(self, "Error", f"Error en el bot: {error_message}")

    def on_bot_warning(self, warning_message):
        """Muestra una advertencia en la barra de estado."""
        self.statusBar().showMessage(f"Advertencia: {warning_message}", 5000)

    def show_warning(self, message):
        """Muestra una advertencia en la barra de estado."""
        self.statusBar().showMessage(f"Advertencia: {message}", 5000)

    def show_error(self, message):
        """Muestra un error en la barra de estado."""
        self.statusBar().showMessage(f"Error: {message}", 5000)

    def verificar_scheduler(self):
        """Verifica que el job 'bot_cycle' esté activo."""
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)
            logging.info("Job 'bot_cycle' reanudado en el scheduler.")

    def closeEvent(self, event):
        """Maneja el evento de cierre de la ventana principal."""
        reply = QMessageBox.question(
            self, 'Confirmar Cierre',
            "¿Estás seguro de que deseas cerrar la aplicación?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            # Señalamos a los bots que deben detenerse
            stop_event.set()

            # Detener el ciclo automático si está en ejecución
            if self.bot_running:
                self.stop_bot_cycle()

            # Apagar el scheduler
            if self.scheduler:
                self.scheduler.shutdown(wait=False)
                logging.info("Scheduler detenido.")

            # Apagar el ThreadPoolExecutor si está en uso
            if self.executor:
                self.executor.shutdown(wait=True)
                logging.info("ThreadPoolExecutor detenido.")

            event.accept()
        else:
            event.ignore()

class UserManagementApp(QWidget):
    """Sección de la interfaz para la gestión de usuarios."""
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id
        layout = QVBoxLayout()

        title = QLabel("Gestión de Usuarios")
        title.setFont(QFont("Arial", 18))
        layout.addWidget(title)

        # Filtro por estado
        filter_layout = QHBoxLayout()
        self.filter_label = QLabel("Filtrar por Estado:")
        self.filter_combo = QComboBox()
        
        self.filter_combo.addItem("Todos")
        self.filter_combo.addItem("pending")
        self.filter_combo.addItem("agendado")
        self.filter_combo.addItem("authorized")  
        self.filter_button = QPushButton("Aplicar Filtro")
        self.filter_button.clicked.connect(self.aplicar_filtro)

        filter_layout.addWidget(self.filter_label)
        filter_layout.addWidget(self.filter_combo)
        filter_layout.addWidget(self.filter_button)
        layout.addLayout(filter_layout)

        # Tabla de usuarios
        self.user_table = QTableWidget()
        self.user_table.setColumnCount(7)  
        self.user_table.setHorizontalHeaderLabels(["ID", "Email", "Password", "Consulado", "Min Date", "Max Date", "Estado", "Autorizado"])
        self.user_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.user_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.user_table.setSelectionMode(QTableWidget.SingleSelection)
        layout.addWidget(self.user_table)

        # Botones de acción
        buttons_layout = QHBoxLayout()
        self.add_user_button = QPushButton("Añadir Usuario")
        self.add_user_button.clicked.connect(self.abrir_crear_usuario)

        self.edit_user_button = QPushButton("Editar Usuario")
        self.edit_user_button.clicked.connect(self.abrir_editar_usuario)

        self.delete_user_button = QPushButton("Eliminar Usuario")
        self.delete_user_button.clicked.connect(self.eliminar_usuario)

  


        self.refresh_button = QPushButton("Actualizar")
        self.refresh_button.clicked.connect(self.cargar_usuarios)

        buttons_layout.addWidget(self.add_user_button)
        buttons_layout.addWidget(self.edit_user_button)
        buttons_layout.addWidget(self.delete_user_button)

        buttons_layout.addWidget(self.refresh_button)
        layout.addLayout(buttons_layout)

        self.setLayout(layout)
        self.cargar_usuarios()

    def cargar_usuarios(self, status_filter=None):
        """Carga usuarios desde la DB, opcionalmente filtrados por estado."""
        try:
            if status_filter == "Todos" or status_filter is None:
                users = get_users_from_db(self.user_id)
            else:
                users = get_users_from_db(self.user_id, status_filter)
            
            self.user_table.setRowCount(len(users))
            self.user_table.setColumnCount(9)  # Aumentar a 9 columnas
            self.user_table.setHorizontalHeaderLabels([
                "ID", "Email", "Password", "Consulado", "Consulado ASC", 
                "Min Date", "Max Date", "Estado", "Autorizado"
            ])

            for row_idx, row in enumerate(users):
                self.user_table.setItem(row_idx, 0, QTableWidgetItem(str(row["id"])))
                self.user_table.setItem(row_idx, 1, QTableWidgetItem(str(row["email"])))
                self.user_table.setItem(row_idx, 2, QTableWidgetItem(str(row["password"])))
                self.user_table.setItem(row_idx, 3, QTableWidgetItem(str(row["consulate"])))
                self.user_table.setItem(row_idx, 4, QTableWidgetItem(str(row.get("consulate_asc", ""))))  # Mostrar consulado ASC
                self.user_table.setItem(row_idx, 5, QTableWidgetItem(str(row["min_consulate_date"])))
                self.user_table.setItem(row_idx, 6, QTableWidgetItem(str(row["max_consulate_date"])))
                self.user_table.setItem(row_idx, 7, QTableWidgetItem(str(row["status"])))
                autorizado = "Sí" if row.get("is_authorized") else "No"
                self.user_table.setItem(row_idx, 8, QTableWidgetItem(autorizado))
        except mysql.connector.Error as e:
            logging.error(f"Error al cargar usuarios: {e}")
            QMessageBox.critical(self, "Error", f"Error al cargar usuarios: {e}")

    def aplicar_filtro(self):
        """Aplica el filtro seleccionado en el combo box."""
        status_filter = self.filter_combo.currentText()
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

        # Obtener el user_appointment_id de la fila seleccionada
        user_appointment_id = self.user_table.item(selected_row, 0).text()
        
        # CONSULTAR DIRECTAMENTE LA BASE DE DATOS para obtener todos los datos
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
                
            # Preparar los datos para el diálogo
            user_data_for_dialog = {
                "id": user_data["id"],
                "email": user_data["email"],
                "consulate": user_data["consulate"],
                "consulate_asc": user_data.get("consulate_asc", ""),  # Importante: obtener el consulado ASC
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
        current_authorization = self.user_table.item(selected_row, 7).text() == "Sí"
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
    def __init__(self, parent=None, initial_date=None):
        super().__init__(parent)
        self.setWindowTitle("Selecciona una fecha")
        self.resize(300, 250)
        layout = QVBoxLayout()
        self.calendar = QCalendarWidget()
        if initial_date:
            self.calendar.setSelectedDate(initial_date)
        layout.addWidget(self.calendar)
        self.ok_button = QPushButton("Aceptar")
        self.ok_button.clicked.connect(self.accept)
        layout.addWidget(self.ok_button)
        self.setLayout(layout)

    def selected_date(self):
        return self.calendar.selectedDate()

class CreateUserDialog(QDialog):
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id
        self.setWindowTitle("Crear Usuario")
        self.resize(400, 350)  # Reducir altura ya que hay menos campos

        layout = QVBoxLayout()

        self.email_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)

        self.consulate_combo = QComboBox()
        self.consulate_combo.addItems([
            "Ciudad Juarez", "Guadalajara", "Hermosillo", "Matamoros", "Merida",
            "Mexico City", "Monterrey", "Nogales", "Nuevo Laredo", "Tijuana"
        ])
        self.consulate_combo.setCurrentText("Mexico City")

        self.consulate_asc_combo = QComboBox()
        self.consulate_asc_combo.addItems([
            "Ciudad Juarez ASC", "Guadalajara ASC", "Hermosillo ASC", "Matamoros ASC",
            "Merida ASC", "Mexico City ASC", "Monterrey ASC", "Nogales ASC",
            "Nuevo Laredo ASC", "Tijuana ASC"
        ])
        self.consulate_asc_combo.setCurrentText("Mexico City ASC")

        # Fecha mínima
        self.min_date_input = QLineEdit()
        self.min_date_input.setPlaceholderText("Fecha Mínima (YYYY-MM-DD)")
        self.min_date_input.setReadOnly(True)
        self.min_date_input.mousePressEvent = self.abrir_calendario_min

        # Fecha máxima
        self.max_date_input = QLineEdit()
        self.max_date_input.setPlaceholderText("Fecha Máxima (YYYY-MM-DD)")
        self.max_date_input.setReadOnly(True)
        self.max_date_input.mousePressEvent = self.abrir_calendario_max

        self.save_button = QPushButton("Guardar Usuario")
        self.save_button.clicked.connect(self.guardar_usuario)

        # Layout simplificado - SIN campos de hora
        layout.addWidget(QLabel("Email:"))
        layout.addWidget(self.email_input)
        layout.addWidget(QLabel("Contraseña:"))
        layout.addWidget(self.password_input)
        layout.addWidget(QLabel("Consulado:"))
        layout.addWidget(self.consulate_combo)
        layout.addWidget(QLabel("Consulado ASC:"))
        layout.addWidget(self.consulate_asc_combo)
        layout.addWidget(QLabel("Fecha Mínima:"))
        layout.addWidget(self.min_date_input)
        layout.addWidget(QLabel("Fecha Máxima:"))
        layout.addWidget(self.max_date_input)
        layout.addWidget(self.save_button)

        # Usa un QScrollArea para que el contenido sea desplazable
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setLayout(layout)
        scroll.setWidget(container)

        main_layout = QVBoxLayout()
        main_layout.addWidget(scroll)
        self.setLayout(main_layout)

    def abrir_calendario_min(self, event):
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.min_date_input.setText(fecha)

    def abrir_calendario_max(self, event):
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.max_date_input.setText(fecha)

    def guardar_usuario(self):
        """Guarda un nuevo usuario en la base de datos con estado 'pending' y horas por defecto."""
        if stop_event.is_set():
            logging.error("Ejecución detenida. No se puede crear un nuevo usuario.")
            return

        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        consulate = self.consulate_combo.currentText()
        consulate_asc = self.consulate_asc_combo.currentText()
        status = "pending"
        min_date = self.min_date_input.text().strip()
        max_date = self.max_date_input.text().strip()

        # Validar campos requeridos (SIN validar horas)
        if not email or not password or not consulate or not consulate_asc or not min_date or not max_date:
            QMessageBox.warning(self, "Advertencia", "Por favor, completa todos los campos.")
            return

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            # Las horas se establecen por defecto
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
                min_date, max_date,  # Fechas ASC iguales a las normales
                status,
                default_min_time, default_max_time,  # Horas normales por defecto
                default_min_time, default_max_time   # Horas ASC por defecto
            ))
            conn.commit()
            conn.close()
            QMessageBox.information(self, "Éxito", "Usuario creado exitosamente con horas por defecto (07:00 - 19:30).")
            self.accept()
        except mysql.connector.Error as e:
            logging.error(f"Error al guardar usuario: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo guardar el usuario: {e}")
 
class EditUserDialog(QDialog):
    """Ventana para editar un usuario existente."""
    def __init__(self, user_data, parent=None):
        super().__init__(parent)
        self.user_data = user_data
        self.setWindowTitle("Editar Usuario")
        self.resize(400, 450)  # Reducir altura ya que hay menos campos

        layout = QVBoxLayout()

        self.email_input = QLineEdit()
        self.email_input.setText(self.user_data["email"])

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
        self.min_date_input = QLineEdit()
        self.min_date_input.setPlaceholderText("Fecha Mínima (YYYY-MM-DD)")
        self.min_date_input.setReadOnly(True)
        self.min_date_input.setText(self.user_data.get("min_date", ""))
        self.min_date_input.mousePressEvent = self.abrir_calendario_min

        # Fecha máxima
        self.max_date_input = QLineEdit()
        self.max_date_input.setPlaceholderText("Fecha Máxima (YYYY-MM-DD)")
        self.max_date_input.setReadOnly(True)
        self.max_date_input.setText(self.user_data.get("max_date", ""))
        self.max_date_input.mousePressEvent = self.abrir_calendario_max

        self.is_authorized_checkbox = QCheckBox("Autorizado para Acceder")
        self.is_authorized_checkbox.setChecked(self.user_data.get("is_authorized", False))

        self.save_button = QPushButton("Guardar Cambios")
        self.save_button.clicked.connect(self.guardar_cambios)

        # Layout simplificado - SIN campos de hora
        layout.addWidget(QLabel("Email:"))
        layout.addWidget(self.email_input)
        layout.addWidget(QLabel("Consulado:"))
        layout.addWidget(self.consulate_combo)
        layout.addWidget(QLabel("Consulado ASC:"))
        layout.addWidget(self.consulate_asc_combo)
        layout.addWidget(QLabel("Estado:"))
        layout.addWidget(self.status_combo)
        layout.addWidget(QLabel("Fecha Mínima:"))
        layout.addWidget(self.min_date_input)
        layout.addWidget(QLabel("Fecha Máxima:"))
        layout.addWidget(self.max_date_input)
        layout.addWidget(self.is_authorized_checkbox)
        layout.addWidget(self.save_button)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setLayout(layout)
        scroll.setWidget(container)

        main_layout = QVBoxLayout()
        main_layout.addWidget(scroll)
        self.setLayout(main_layout)

    def abrir_calendario_min(self, event):
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.min_date_input.setText(fecha)

    def abrir_calendario_max(self, event):
        dlg = CalendarDialog(self)
        if dlg.exec_():
            fecha = dlg.selected_date().toString("yyyy-MM-dd")
            self.max_date_input.setText(fecha)

    def guardar_cambios(self):
        """Guarda los cambios realizados al usuario, manteniendo las horas existentes."""
        if stop_event.is_set():
            logging.error("Ejecución detenida. No se puede editar el usuario.")
            return

        new_email = self.email_input.text().strip()
        new_consulate = self.consulate_combo.currentText()
        new_consulate_asc = self.consulate_asc_combo.currentText()
        new_status = self.status_combo.currentText()
        new_min_date = self.min_date_input.text().strip()
        new_max_date = self.max_date_input.text().strip()
        is_authorized = self.is_authorized_checkbox.isChecked()

        # Validar campos requeridos (SIN validar horas)
        if not new_email or not new_consulate or not new_consulate_asc or not new_min_date or not new_max_date:
            QMessageBox.warning(self, "Advertencia", "Por favor, completa todos los campos.")
            return

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            # Actualizar la cita en user_appointments (SIN tocar las horas)
            query = """
                UPDATE user_appointments
                SET email = %s, consulate = %s, consulate_asc = %s, min_consulate_date = %s, max_consulate_date = %s, 
                    min_asc_date = %s, max_asc_date = %s, status = %s
                WHERE id = %s
            """
            cursor.execute(query, (
                new_email, new_consulate, new_consulate_asc, new_min_date, new_max_date,
                new_min_date, new_max_date,  # Fechas ASC iguales a las normales
                new_status, self.user_data["id"]
            ))

            # Actualizar la autorización y el país en la tabla users
            query_auth = """
                UPDATE users
                SET is_authorized = %s, country = %s
                WHERE id = (SELECT user_id FROM user_appointments WHERE id = %s)
            """
            cursor.execute(query_auth, (is_authorized, 'mx', self.user_data["id"]))

            conn.commit()
            conn.close()
            QMessageBox.information(self, "Éxito", "Usuario actualizado exitosamente.")
            self.accept()
        except mysql.connector.Error as e:
            logging.error(f"Error al actualizar usuario: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo actualizar el usuario: {e}")

if __name__ == "__main__":
    # Añadir manejo de excepciones global
    def exception_hook(exctype, value, tb):
        logging.error("Un error no manejado ocurrió:")
        logging.error("".join(traceback.format_exception(exctype, value, tb)))
        QMessageBox.critical(None, "Error Crítico", "Ocurrió un error inesperado. Consulta el log para más detalles.")
        sys.exit(1)

    sys.excepthook = exception_hook

    app = QApplication(sys.argv)
    login = LoginWindow()
    login.show()
    sys.exit(app.exec_())
