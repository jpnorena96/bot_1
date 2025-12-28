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
    QStackedWidget, QComboBox, QCheckBox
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
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()
    ]
)

# Definir la zona horaria
timezone = pytz.timezone('America/Mexico_City')

# Evento global para detener los bots
stop_event = threading.Event()

# Función para agregar retrasos controlados
def random_sleep(min_seconds=0.05, max_seconds=0.1):  # Reducido a 0.05 - 0.15 segundos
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
            return datetime.strptime(hora, "%H:%M").time()
        except ValueError as e:
            logging.error(f"Error al convertir hora: {e}")
            return None
    else:
        logging.error(f"Tipo de hora no manejado: {type(hora)}")
        return None

# Configuración de la base de datos
DB_CONFIG = {
    'host': '65.109.226.22',
    'user': 'admin',
    'password': 'Cvpbd..2022',
    'database': 'visa_bot_db'
}

def conectar_db():
    """Conecta a la base de datos MySQL y devuelve la conexión."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG, connect_timeout=10)
        logging.info("Conectado Exitosamente a la base de datos.")
        return conn
    except mysql.connector.Error as e:
        logging.error(f"Error conectando a la base de datos: {e}")
        return None

def obtener_device_id():
    """Genera un identificador único basado en la dirección MAC del dispositivo."""
    mac = uuid.getnode()
    device_id = sha256(str(mac).encode()).hexdigest()
    logging.info(f"Device ID generado: {device_id}")
    return device_id

def get_users_from_db(user_id, status_filter=None):
    """Obtiene los usuarios de la tabla user_appointments, filtrando por user_id 
       y opcionalmente por un status_filter (pending, agendado, etc.)."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor(dictionary=True)
        if status_filter and status_filter != "Todos":
            query = """
                SELECT ua.id, ua.email, ua.password, ua.consulate, ua.min_consulate_date, ua.max_consulate_date, 
                       ua.status, ua.min_consulate_time, ua.max_consulate_time, u.is_authorized, u.country
                FROM user_appointments ua
                LEFT JOIN users u ON ua.user_id = u.id
                WHERE ua.status = %s AND ua.user_id = %s
            """
            cursor.execute(query, (status_filter, user_id))
        else:
            query = """
                SELECT ua.id, ua.email, ua.password, ua.consulate, ua.min_consulate_date, ua.max_consulate_date, 
                       ua.status, ua.min_consulate_time, ua.max_consulate_time, u.is_authorized, u.country
                FROM user_appointments ua
                LEFT JOIN users u ON ua.user_id = u.id
                WHERE ua.user_id = %s
            """
            cursor.execute(query, (user_id,))
        users = cursor.fetchall()
        conn.close()
        logging.info(f"Usuarios obtenidos para user_id {user_id}: {len(users)}")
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
        logging.info(f"Estado del usuario {user_id} actualizado a '{status}'")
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
        self.country = country.lower()  # Asegurar que el país esté en minúsculas

        # Configurar navegador para Chrome usando undetected-chromedriver
        chrome_options = uc.ChromeOptions()

        # Evitar detección de automatización
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36"
        )

        # Configuración específica según el modo del bot
        if bot_mode == "headless":
            #chrome_options.add_argument("--headless=new")
            chrome_options.add_argument("--disable-gpu")  # Optimización en headless

        # Configuración general
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("window-size=1920x1080")  # Simula un navegador estándar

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
            self.driver = uc.Chrome(options=chrome_options)
            logging.info(f"Navegador Chrome inicializado en modo: {self.bot_mode}.")
        except Exception as e:
            logging.error(f"Error al inicializar el navegador: {e}")
            raise

        # Eliminar la propiedad 'webdriver' para evitar la detección de bots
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
                logging.info(f"Intento {attempt}: Llenando el campo '{field_name}'.")
                field.click()
                time.sleep(delay)
                field.send_keys(Keys.CONTROL, 'a')
                field.send_keys(Keys.DELETE)
                time.sleep(delay)
                field.send_keys(text.strip())
                time.sleep(delay)
                
                # Verificar que el texto se ha ingresado correctamente
                typed_value = field.get_attribute('value')
                logging.info(f"Valor ingresado en '{field_name}': {repr(typed_value)}")
                
                if typed_value.strip() == text.strip():
                    logging.info(f"'{field_name}' se llenó correctamente en el intento {attempt}.")
                    return True
                else:
                    logging.warning(f"'{field_name}' no coincide con el valor esperado en el intento {attempt}.")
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
            logging.info("Navegando a la URL de inicio de sesión.")
            url = 'https://ais.usvisa-info.com/es-pe/niv/users/sign_in'
            self.driver.get(url)

            # Esperar campo "user_email"
            logging.info("Esperando que el campo 'user_email' sea clickeable.")
            email_field = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'user_email'))
            )
            logging.info("Campo 'user_email' encontrado.")

            # Logging para verificar contenido
            logging.info(f"Email extraído de DB: {repr(self.email)}")
            logging.info(f"Password extraído de DB (longitud={len(self.password)}): {repr(self.password)}")

            # LIMPIAR Y ESCRIBIR CORREO CON RETRIES
            if not self.fill_field_with_retry(email_field, self.email, "Correo Electrónico"):
                logging.error("No se pudo ingresar el correo electrónico correctamente después de varios intentos.")
                self.cerrar()
                raise Exception("Fallo al ingresar el correo electrónico.")

            # Hacer lo mismo para password
            logging.info("Esperando que el campo 'user_password' sea clickeable.")
            password_field = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'user_password'))
            )
            logging.info("Campo 'user_password' encontrado.")

            if not self.fill_field_with_retry(password_field, self.password, "Contraseña"):
                logging.error("No se pudo ingresar la contraseña correctamente después de varios intentos.")
                self.cerrar()
                raise Exception("Fallo al ingresar la contraseña.")

            # Checkbox de términos
            try:
                logging.info("Intentando localizar el checkbox de términos.")
                tc_checkbox = self.driver.find_element(By.ID, 'policy_confirmed')
                self.driver.execute_script("arguments[0].click();", tc_checkbox)
                logging.info("Checkbox de términos clickeado.")
                random_sleep()
            except NoSuchElementException:
                logging.warning("No se encontró el checkbox de términos.")

            # Botón 'Iniciar sesión'
            logging.info("Localizando el botón 'Iniciar sesión'.")
            login_button = self.driver.find_element(By.NAME, 'commit')
            self.driver.execute_script("arguments[0].click();", login_button)
            logging.info("Botón 'Iniciar sesión' clickeado.")

            # Verificar si entró
            logging.info("Verificando si el inicio de sesión fue exitoso.")
            try:
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located(
                        (By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]")
                    )
                )
                logging.info(f"Sesión iniciada exitosamente para: {self.email}")
            except TimeoutException:
                # Ver si hay mensaje de error
                logging.error("No se encontró el elemento de 'Continuar'. Verificando mensajes de error.")
                try:
                    error_element = self.driver.find_element(By.CLASS_NAME, 'error-message')
                    error_message = error_element.text
                    logging.error(f"Error al iniciar sesión con {self.email}: {error_message}")
                except NoSuchElementException:
                    logging.error(f"Error al iniciar sesión con {self.email}: no se encontró mensaje de error.")
                self.cerrar()
                raise Exception("Inicio de sesión fallido.")

        except Exception as e:
            logging.error(f"Error al iniciar sesión: {e}")
            raise

    def continuar_informacion_general(self):
        """Hace clic en el botón 'Continuar' de la pantalla de información general."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de continuar información general.")

        try:
            continue_button = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]"))
            )
            self.driver.execute_script("arguments[0].click();", continue_button)
            random_sleep(0.05, 0.15)
            logging.info("Se continuó correctamente en el proceso de información general.")
        except (NoSuchElementException, TimeoutException) as e:
            logging.error(f"Error al continuar en la información general: {e}")
            raise

    def seleccionar_opcion_programar_o_reprogramar(self):
        """
        Selecciona la opción de programar o reprogramar cita, según lo que
        aparezca primero. Si no está la opción “Programe la cita”,
        intenta con “Reprogramar cita”.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar opción programar o reprogramar.")

        random_sleep(0.05, 0.15)
        try:
            # Intentar con "Programe la cita"
            programar_cita_accordion = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='accordion-title' and contains(., 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", programar_cita_accordion)
            self.driver.execute_script("arguments[0].click();", programar_cita_accordion)
            random_sleep(0.05, 0.15)

            programar_cita_boton = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button small primary small-only-expanded' and contains(text(), 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", programar_cita_boton)
            self.driver.execute_script("arguments[0].click();", programar_cita_boton)
            random_sleep(0.05, 0.15)

        except (NoSuchElementException, TimeoutException) as e:
            logging.error("No se encontró la opción 'Programe la cita'. Intentando con 'Reprogramar cita'...")
            self.expandir_reprogramar_cita()
            try:
                self.click_boton_reprogramar()
            except NoSuchElementException:
                logging.error("No se encontró la opción 'Reprogramar cita'.")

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
            logging.info("Checkbox de confirmación de límite de intentos seleccionado correctamente.")
            random_sleep(0.05, 0.15)

            continue_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@name='commit' and @value='Continue']"))
            )
            self.driver.execute_script("arguments[0].click();", continue_button)
            logging.info("Botón Continuar clickeado correctamente.")
            random_sleep(0.05, 0.15)
        except (TimeoutException, NoSuchElementException):
            logging.info("No apareció el diálogo de límite de intentos. Continuando con el flujo normal.")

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
                logging.info("Botón 'Continuar' de citas familiares detectado y clickeado.")
                random_sleep(0.05, 0.15)
        except (TimeoutException, NoSuchElementException):
            logging.info("No se encontró el botón 'Continuar' para citas familiares. Continuando con el flujo normal.")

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
        except TimeoutException:
            logging.error("No se pudo encontrar el acordeón de 'Reprogramar cita'.")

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
            random_sleep(0.05, 0.15)
        except TimeoutException:
            logging.error("No se encontró el botón 'Reprogramar cita'.")
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            logging.info("Botón de 'Reprogramar cita' clickeado correctamente mediante JavaScript.")

    def seleccionar_consulado(self, consulado):
        """
        Selecciona el consulado en el dropdown. Retorna True si se logró,
        False en caso contrario.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar consulado.")

        try:
            random_sleep(0.05, 0.15)
            consulate_dropdown = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.ID, 'appointments_consulate_appointment_facility_id'))
            )
            select = Select(consulate_dropdown)

            opciones = [option.text for option in select.options]
            if consulado not in opciones:
                logging.error(f"Consulado '{consulado}' no está disponible. Opciones disponibles: {opciones}")
                return False

            select.select_by_visible_text(consulado)
            logging.info(f"Consulado seleccionado correctamente: {consulado}")
            random_sleep(0.05, 0.15)
            return True

        except TimeoutException:
            logging.error("No se encontró el dropdown del consulado dentro del tiempo esperado.")
            return False
        except Exception as e:
            logging.error(f"Error al seleccionar el consulado: {e}")
            return False

    def seleccionar_fecha(self, calendario_id, min_fecha, max_fecha):
        """
        Selecciona la primera fecha disponible dentro del rango [min_fecha, max_fecha]
        en el widget de calendario identificado por calendario_id.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar fecha.")

        try:
            date_field = WebDriverWait(self.driver, 2).until(
                EC.element_to_be_clickable((By.ID, calendario_id))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", date_field)
            self.driver.execute_script("arguments[0].click();", date_field)
            random_sleep(0.1, 0.3)

            while True:
                if stop_event.is_set():
                    raise Exception("Ejecución detenida durante la selección de fecha.")

                # Obtener el mes/año actual del datepicker
                try:
                    calendar_title_element = WebDriverWait(self.driver, 2).until(
                        EC.presence_of_element_located((By.CLASS_NAME, 'ui-datepicker-title'))
                    )
                    calendar_title = calendar_title_element.text
                    current_month_year = datetime.strptime(calendar_title, '%B %Y')
                except NoSuchElementException:
                    logging.error("No se pudo obtener el título del calendario.")
                    return
                except ValueError as ve:
                    logging.error(f"Error al parsear el título del calendario: {ve}")
                    return

                # Si ya estamos más allá del mes de max_fecha, salir
                if current_month_year.date() > max_fecha.replace(day=1):
                    logging.info("Se excedió el rango de fechas permitido. Deteniendo búsqueda.")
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
                        logging.warning(f"Fecha inválida encontrada: {date_element.text} {calendar_title}")
                        continue

                # Si hay fechas válidas, seleccionamos la más cercana
                if fechas_validas:
                    fecha_optima, fecha_elemento = min(fechas_validas, key=lambda x: x[0])
                    self.driver.execute_script("arguments[0].click();", fecha_elemento)
                    logging.info(f"Fecha seleccionada correctamente: {fecha_optima}")
                    return

                # Si no hay fechas en este mes, pasar al siguiente
                try:
                    next_button = self.driver.find_element(By.CLASS_NAME, "ui-datepicker-next")
                    siguiente_mes = current_month_year + timedelta(days=31)
                    if siguiente_mes.date() > max_fecha.replace(day=1):
                        logging.info("El siguiente mes está fuera del rango permitido. Deteniendo búsqueda.")
                        return
                    self.driver.execute_script("arguments[0].click();", next_button)
                    random_sleep(0.1, 0.3)
                except NoSuchElementException:
                    logging.error("No se encontró el botón para avanzar al siguiente mes.")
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
            time_dropdown_element = WebDriverWait(self.driver, 2).until(
                EC.presence_of_element_located((By.ID, time_dropdown_id))
            )
            
            time_dropdown = Select(time_dropdown_element)
            opciones_disponibles = time_dropdown.options
            for option in opciones_disponibles:
                valor_hora = option.get_attribute('value')
                if valor_hora:
                    hora = datetime.strptime(valor_hora, "%H:%M").time()
                    if min_hora <= hora <= max_hora:
                        time_dropdown.select_by_value(valor_hora)
                        logging.info(f"Hora seleccionada correctamente: {hora}")
                        return
            
            logging.warning("No se encontraron horas dentro del rango especificado.")
        except TimeoutException:
            logging.error("No se encontró el dropdown de tiempo dentro del tiempo de espera.")
        except Exception as e:
            logging.error(f"Error al seleccionar la hora: {e}")

    def seleccionar_cita(self, consulado, min_fecha, max_fecha, min_hora, max_hora):
        """
        Selecciona el consulado, fecha y hora de la cita; 
        posteriormente, confirma si aparece el modal.
        """
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar cita.")

        self.seleccionar_consulado(consulado)
        self.seleccionar_fecha('appointments_consulate_appointment_date', min_fecha, max_fecha)
        self.seleccionar_hora('appointments_consulate_appointment_time', min_hora, max_hora)

        # Clic en el botón de programar/reprogramar
        random_sleep(0.05, 0.15)
        try:
            reprogramar_button = self.driver.find_element(By.ID, 'appointments_submit')
            self.driver.execute_script("arguments[0].scrollIntoView(true);", reprogramar_button)
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            logging.info("Botón de programar/reprogramar cita clickeado correctamente.")
        except NoSuchElementException:
            logging.error("No se encontró el botón para programar/reprogramar la cita.")
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            logging.info("Botón de programar/reprogramar cita clickeado correctamente mediante JavaScript.")

        # Confirmar la cita si aparece un modal
        try:
            confirmar_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button alert' and text()='Confirmar']"))
            )
            self.driver.execute_script("arguments[0].click();", confirmar_button)
            logging.info("Botón de confirmación clickeado correctamente.")
            random_sleep(0.05, 0.15)

            self.cita_confirmada = True
            logging.info("Cita confirmada exitosamente.")
        except (TimeoutException, NoSuchElementException):
            logging.info("No apareció el modal de confirmación. Continuando con el flujo normal.")
            self.cita_confirmada = False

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
                logging.info("Cita programada exitosamente.")
                return True
        except (TimeoutException, NoSuchElementException):
            logging.error("No se pudo verificar la confirmación de la cita.")
            return False

    def cerrar(self):
        """Cierra el navegador."""
        logging.info(f"Cerrando navegador para el usuario: {self.email}")
        random_sleep(0.05, 0.15)
        self.driver.quit()

# Definir LogHandler una sola vez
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

# Función para ejecutar el flujo de agendamiento de citas para cada usuario
def ejecutar_flujo_usuario(user, bot_mode="headless"):
    """
    Ejecuta el flujo completo para un usuario:
    1. Iniciar sesión
    2. Continuar info general
    3. Seleccionar programar/reprogramar
    4. Seleccionar consulado, fecha, hora
    5. Confirmar y actualizar estado
    """
    if stop_event.is_set():
        logging.info(f"Ejecución detenida. No se ejecutará el bot para el usuario {user['email']}.")

    bot = None
    try:
        logging.info(f"Procesando al usuario: {user['email']} en modo {bot_mode}.")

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

        # Convertir horas a objetos time
        min_hora = convertir_hora(user['min_consulate_time'])
        max_hora = convertir_hora(user['max_consulate_time'])
        min_fecha = user['min_consulate_date']
        max_fecha = user['max_consulate_date']

        if not min_hora or not max_hora:
            logging.error(f"Horas inválidas para el usuario: {user['email']}.")
            return

        # Seleccionar cita
        bot.seleccionar_cita(
            user['consulate'], 
            min_fecha, 
            max_fecha, 
            min_hora, 
            max_hora
        )

        # Actualizar estado
        if bot.cita_confirmada:
            update_user_status(user['id'], 'agendado')
            logging.info(f"Cita programada y estado actualizado para el usuario: {user['email']}.")
        else:
            # Mantener en 'pending' para reintentar
            logging.info(f"No se pudo confirmar la cita para el usuario: {user['email']}. Se mantiene en 'pending'.")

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

        # Inicializar ThreadPoolExecutor como atributo de instancia
        self.executor = ThreadPoolExecutor(max_workers=int(2))  # Valor por defecto, puede ajustarse

        self.futures = []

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

        self.run_bot_all_button = QPushButton("Ejecutar Bot para Todos")
        self.run_bot_all_button.clicked.connect(self.run_bot_all)

        self.toggle_bot_button = QPushButton("Habilitar Ciclo Automático")
        self.toggle_bot_button.clicked.connect(self.toggle_bot)

        self.logout_button = QPushButton("Cerrar Sesión")
        self.logout_button.clicked.connect(self.cerrar_sesion)

        # Botón para modo headless (checkable)
        self.bot_mode_headless = QPushButton("Oculto (sin navegador)")
        self.bot_mode_headless.setCheckable(True)
        self.bot_mode_headless.clicked.connect(lambda: self.set_bot_mode("headless"))
        self.bot_mode_headless.setChecked(False)  # Por defecto en headless

        # Selección de número de navegadores paralelos
        self.browser_count_label = QLabel("Número de Navegadores Paralelos:")
        self.browser_count_combo = QComboBox()
        self.browser_count_combo.addItems(["1"])
        self.browser_count_combo.setCurrentText("2")  # Valor por defecto
        self.browser_count_combo.currentTextChanged.connect(self.actualizar_browser_count)

        # Añadirlos al sidebar
        sidebar.addWidget(self.users_button)
        sidebar.addWidget(self.run_bot_all_button)
        sidebar.addWidget(self.toggle_bot_button)

        mode_buttons_layout = QHBoxLayout()
        mode_buttons_layout.addWidget(self.bot_mode_headless)

        sidebar.addLayout(mode_buttons_layout)
        sidebar.addWidget(self.browser_count_label)
        sidebar.addWidget(self.browser_count_combo)
        sidebar.addWidget(self.logout_button)
        sidebar.addStretch()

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
        logging.getLogger().setLevel(logging.INFO)

        # Timer que revisa periódicamente si han terminado las tareas
        self.futures_check_timer = QTimer()
        self.futures_check_timer.timeout.connect(self.check_futures)
        self.futures_check_timer.start(1000)
        self.futures = []

        # Mostrar sección inicial
        self.mostrar_usuarios()

    def actualizar_browser_count(self, text):
        """Actualiza el número de navegadores paralelos según la selección."""
        try:
            new_count = int(text)
            if self.executor:
                self.executor.shutdown(wait=False)
            self.executor = ThreadPoolExecutor(max_workers=new_count)
            logging.info(f"Número de navegadores paralelos actualizado a: {new_count}")
        except ValueError:
            logging.error(f"Valor inválido para el número de navegadores: {text}")

    def set_bot_mode(self, mode):
        """Cambia el modo del bot y actualiza el estado visual de los botones."""
        self.bot_mode = mode
        if mode == "headless":
            self.bot_mode_headless.setChecked(False)
        else:
            self.bot_mode_headless.setChecked(False)
        logging.info(f"Modo del bot cambiado a: {self.bot_mode}")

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
            logging.info("Ejecución detenida. No se puede ejecutar el bot.")
            return

        # No se lanzan nuevos bots si aún hay tareas sin terminar
        if self.futures and any(not f.done() for f in self.futures):
            logging.warning("Aún hay tareas en ejecución. Espera a que terminen para lanzar nuevos navegadores.")
            return

        # Exclusivamente usuarios en estado pending
        users = self.get_users_from_db()  # Usará el método que fuerza 'pending'

        if not users:
            logging.info("No hay usuarios pendientes para procesar en este ciclo.")
            return

        browser_count = int(self.browser_count_combo.currentText())

        # Reiniciar el executor si está cerrado
        if self.executor is None or self.executor._shutdown:
            self.executor = ThreadPoolExecutor(max_workers=browser_count)
            logging.info("ThreadPoolExecutor reiniciado.")

        self.run_bot_all_button.setEnabled(False)
        self.futures = []
        for user in users:
            future = self.executor.submit(ejecutar_flujo_usuario, user, self.bot_mode)
            self.futures.append(future)

        logging.info(f"El bot ha sido ejecutado para {len(users)} usuario(s) (pending) con {browser_count} navegador(es) en paralelo.")

    def check_futures(self):
        """Revisa si todas las futures han finalizado, re-habilitando el botón al terminar."""
        if self.futures:
            if all(f.done() for f in self.futures):
                self.run_bot_all_button.setEnabled(True)
                self.futures = []

    def toggle_bot(self):
        """Alterna la activación del ciclo automático del bot."""
        if self.bot_running:
            self.stop_bot_cycle()
            self.toggle_bot_button.setText("Habilitar Ciclo Automático")
            self.run_bot_all_button.setEnabled(True)
        else:
            self.start_bot_cycle()
            self.toggle_bot_button.setText("Deshabilitar Ciclo Automático")
            self.run_bot_all_button.setEnabled(False)

    def start_bot_cycle(self):
        """Inicia el ciclo automático con un intervalo."""
        if self.bot_running:
            logging.warning("El ciclo automático ya está en ejecución.")
            return

        browser_count = int(self.browser_count_combo.currentText())

        if self.executor:
            if self.executor._shutdown:
                self.executor = ThreadPoolExecutor(max_workers=browser_count)
                logging.info("ThreadPoolExecutor reiniciado.")
        else:
            self.executor = ThreadPoolExecutor(max_workers=browser_count)

        # Añadir job 'bot_cycle' al scheduler si no existe
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)
            logging.info("Job 'bot_cycle' añadido al scheduler.")
        else:
            logging.info("Job 'bot_cycle' ya existe en el scheduler.")

        self.bot_running = True
        QMessageBox.information(self, "Ciclo Automático", "El ciclo automático del bot se ha habilitado.")
        self.run_bot_all_button.setEnabled(False)

    def stop_bot_cycle(self):
        """Detiene el ciclo automático del bot."""
        if self.scheduler.get_job('bot_cycle'):
            try:
                self.scheduler.remove_job('bot_cycle')
                logging.info("Job 'bot_cycle' removido del scheduler.")
            except Exception as e:
                logging.error(f"No se pudo detener el ciclo automático: {e}")
        else:
            logging.info("Job 'bot_cycle' no existe en el scheduler.")

        self.bot_running = False
        QMessageBox.information(self, "Ciclo Automático", "El ciclo automático del bot se ha deshabilitado.")
        self.run_bot_all_button.setEnabled(True)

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
            logging.info("Cerrando la aplicación. Deteniendo bots y limpiando recursos...")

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
        self.user_table.setHorizontalHeaderLabels(["ID", "Email", "Consulado", "Min Date", "Max Date", "Estado", "Autorizado"])
        layout.addWidget(self.user_table)

        # Botones de acción
        buttons_layout = QHBoxLayout()
        self.add_user_button = QPushButton("Añadir Usuario")
        self.add_user_button.clicked.connect(self.abrir_crear_usuario)

        self.edit_user_button = QPushButton("Editar Usuario")
        self.edit_user_button.clicked.connect(self.abrir_editar_usuario)

        self.delete_user_button = QPushButton("Eliminar Usuario")
        self.delete_user_button.clicked.connect(self.eliminar_usuario)

        self.authorize_user_button = QPushButton("Autorizar Usuario")
        self.authorize_user_button.clicked.connect(self.autorizar_usuario)

        self.refresh_button = QPushButton("Actualizar")
        self.refresh_button.clicked.connect(self.cargar_usuarios)

        buttons_layout.addWidget(self.add_user_button)
        buttons_layout.addWidget(self.edit_user_button)
        buttons_layout.addWidget(self.delete_user_button)
        buttons_layout.addWidget(self.authorize_user_button)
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
            self.user_table.setColumnCount(7)
            self.user_table.setHorizontalHeaderLabels(["ID", "Email", "Consulado", "Min Date", "Max Date", "Estado", "Autorizado"])

            for row_idx, row in enumerate(users):
                self.user_table.setItem(row_idx, 0, QTableWidgetItem(str(row["id"])))
                self.user_table.setItem(row_idx, 1, QTableWidgetItem(str(row["email"])))
                self.user_table.setItem(row_idx, 2, QTableWidgetItem(str(row["consulate"])))
                self.user_table.setItem(row_idx, 3, QTableWidgetItem(str(row["min_consulate_date"])))
                self.user_table.setItem(row_idx, 4, QTableWidgetItem(str(row["max_consulate_date"])))
                self.user_table.setItem(row_idx, 5, QTableWidgetItem(str(row["status"])))
                autorizado = "Sí" if row.get("is_authorized") else "No"
                self.user_table.setItem(row_idx, 6, QTableWidgetItem(autorizado))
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

        user_id = self.user_table.item(selected_row, 0).text()
        email = self.user_table.item(selected_row, 1).text()
        consulate = self.user_table.item(selected_row, 2).text()
        min_date = self.user_table.item(selected_row, 3).text()
        max_date = self.user_table.item(selected_row, 4).text()
        status = self.user_table.item(selected_row, 5).text()
        is_authorized = (self.user_table.item(selected_row, 6).text() == "Sí")

        user_data = {
            "id": user_id,
            "email": email,
            "consulate": consulate,
            "min_date": min_date,
            "max_date": max_date,
            "status": status,
            "is_authorized": is_authorized
        }

        dialog = EditUserDialog(user_data, self)
        dialog.exec_()
        self.cargar_usuarios()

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
        current_authorization = self.user_table.item(selected_row, 6).text() == "Sí"
        new_authorization = not current_authorization

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            query = """
                UPDATE users
                SET is_authorized = %s
                WHERE id = (SELECT user_id FROM user_appointments WHERE id = %s)
            """
            cursor.execute(query, (new_authorization, user_id))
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

class CreateUserDialog(QDialog):
    """Ventana para añadir un nuevo usuario."""
    def __init__(self, user_id):
        super().__init__()
        self.user_id = user_id
        self.setWindowTitle("Crear Usuario")
        self.setGeometry(400, 200, 400, 600)

        layout = QVBoxLayout()

        self.email_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)

        self.min_date_calendar = QCalendarWidget()
        self.max_date_calendar = QCalendarWidget()

        self.save_button = QPushButton("Guardar Usuario")
        self.save_button.clicked.connect(self.guardar_usuario)

        layout.addWidget(QLabel("Email:"))
        layout.addWidget(self.email_input)
        layout.addWidget(QLabel("Contraseña:"))
        layout.addWidget(self.password_input)

        layout.addWidget(QLabel("Fecha Mínima:"))
        layout.addWidget(self.min_date_calendar)
        layout.addWidget(QLabel("Fecha Máxima:"))
        layout.addWidget(self.max_date_calendar)

        layout.addWidget(self.save_button)
        self.setLayout(layout)

    def guardar_usuario(self):
        """Guarda un nuevo usuario en la base de datos con estado 'pending'."""
        if stop_event.is_set():
            logging.info("Ejecución detenida. No se puede crear un nuevo usuario.")
            return

        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        consulate = "Lima"
        status = "pending"
        country = 'pe'
        min_date = self.min_date_calendar.selectedDate().toString("yyyy-MM-dd")
        max_date = self.max_date_calendar.selectedDate().toString("yyyy-MM-dd")

        if not email or not password:
            QMessageBox.warning(self, "Advertencia", "Por favor, completa los campos de Email y Contraseña.")
            return

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            query = """
                INSERT INTO user_appointments (
                    user_id, email, password, consulate, 
                    min_consulate_date, max_consulate_date, 
                    status, min_consulate_time, max_consulate_time
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            default_min_time = "06:00"
            default_max_time = "19:00"
            cursor.execute(query, (
                self.user_id, email, password, consulate, 
                min_date, max_date, status, 
                default_min_time, default_max_time
            ))
            
            conn.commit()
            conn.close()
            QMessageBox.information(self, "Éxito", "Usuario creado exitosamente.")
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
        self.setGeometry(400, 200, 400, 600)

        layout = QVBoxLayout()

        self.email_input = QLineEdit()
        self.email_input.setText(self.user_data["email"])

        self.min_date_calendar = QCalendarWidget()
        self.min_date_calendar.setSelectedDate(QDate.fromString(self.user_data["min_date"], "yyyy-MM-dd"))

        self.max_date_calendar = QCalendarWidget()
        self.max_date_calendar.setSelectedDate(QDate.fromString(self.user_data["max_date"], "yyyy-MM-dd"))

        self.is_authorized_checkbox = QCheckBox("Autorizado para Acceder")
        self.is_authorized_checkbox.setChecked(self.user_data["is_authorized"])

        self.save_button = QPushButton("Guardar Cambios")
        self.save_button.clicked.connect(self.guardar_cambios)

        layout.addWidget(QLabel("Email:"))
        layout.addWidget(self.email_input)

        layout.addWidget(QLabel("Fecha Mínima:"))
        layout.addWidget(self.min_date_calendar)
        layout.addWidget(QLabel("Fecha Máxima:"))
        layout.addWidget(self.max_date_calendar)

        layout.addWidget(self.is_authorized_checkbox)
        layout.addWidget(self.save_button)

        self.setLayout(layout)

    def guardar_cambios(self):
        """Guarda los cambios realizados al usuario."""
        if stop_event.is_set():
            logging.info("Ejecución detenida. No se puede editar el usuario.")
            return

        new_email = self.email_input.text().strip()
        new_min_date = self.min_date_calendar.selectedDate().toString("yyyy-MM-dd")
        new_max_date = self.max_date_calendar.selectedDate().toString("yyyy-MM-dd")
        is_authorized = self.is_authorized_checkbox.isChecked()

        new_consulate = "Lima"
        new_status = "pending"
        country = 'pe'

        if not new_email:
            QMessageBox.warning(self, "Advertencia", "Por favor, completa el campo de Email.")
            return

        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            # Actualizar la cita en user_appointments
            query = """
                UPDATE user_appointments
                SET email = %s, consulate = %s, min_consulate_date = %s, max_consulate_date = %s, status = %s
                WHERE id = %s
            """
            cursor.execute(query, (
                new_email, new_consulate, new_min_date, 
                new_max_date, new_status, self.user_data["id"]
            ))

            # Actualizar la autorización y el país en la tabla users
            query_auth = """
                UPDATE users
                SET is_authorized = %s, country = %s
                WHERE id = (SELECT user_id FROM user_appointments WHERE id = %s)
            """
            cursor.execute(query_auth, (is_authorized, country, self.user_data["id"]))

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
