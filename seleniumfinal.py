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

from apscheduler.schedulers.background import BackgroundScheduler
from concurrent.futures import ThreadPoolExecutor

import time
import random
import pytz
import traceback
import os

# Configurar logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()  # Ahora SÍ queremos ver los logs en consola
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
    'host': '65.109.226.22',
    'user': 'admin',
    'password': 'Cvpbd..2022',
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
            chrome_options.add_argument("--headless")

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
# Agregar al final de tu script principal
def ejecutar_bot_para_usuario(user_id, bot_mode="headless"):
    """
    Ejecuta el bot SECUENCIALMENTE para todas las citas pendientes de un usuario específico.
    Cada navegador se cierra completamente antes de abrir el siguiente.
    
    Args:
        user_id: ID del usuario en la tabla users
        bot_mode: 'headless' o 'visible'
    """
    try:
        # Obtener todas las citas pendientes del usuario
        users = get_users_from_db(user_id, status_filter="pending")
        
        if not users:
            logging.warning(f"No se encontraron citas pendientes para user_id={user_id}")
            print(f"❌ No hay citas pendientes para el usuario {user_id}")
            return
        
        print(f"✅ Se encontraron {len(users)} cita(s) pendiente(s) para user_id={user_id}")
        print(f"⚙️  Las citas se procesarán SECUENCIALMENTE (una por una)\n")
        
        resultados = {
            'exitosas': 0,
            'fallidas': 0,
            'total': len(users)
        }
        
        # Ejecutar el bot para cada cita SECUENCIALMENTE
        for idx, user in enumerate(users, 1):
            print(f"\n{'='*50}")
            print(f"🔄 Procesando cita {idx}/{len(users)}")
            print(f"📧 Email: {user['email']}")
            print(f"🏢 Consulado: {user['consulate']}")
            if user.get('consulate_asc'):
                print(f"🏢 Consulado ASC: {user['consulate_asc']}")
            print(f"📅 Rango de fechas: {user['min_consulate_date']} a {user['max_consulate_date']}")
            print(f"{'='*50}\n")
            
            bot_instance = None
            
            try:
                # EJECUTAR FLUJO COMPLETO PARA ESTA CITA
                logging.info(f"Iniciando procesamiento de cita {idx} para {user['email']}")
                ejecutar_flujo_usuario(user, bot_mode=bot_mode)
                
                resultados['exitosas'] += 1
                print(f"✅ Cita {idx} procesada exitosamente")
                
            except Exception as e:
                logging.error(f"Error ejecutando cita {idx} para {user['email']}: {e}")
                logging.error(traceback.format_exc())
                print(f"❌ Error en cita {idx}: {e}")
                resultados['fallidas'] += 1
                
            finally:
                # ASEGURAR QUE EL NAVEGADOR SE CIERRE COMPLETAMENTE
                # antes de pasar a la siguiente cita
                if bot_instance:
                    try:
                        bot_instance.cerrar()
                        logging.info(f"Navegador cerrado para cita {idx}")
                    except:
                        pass
                
                # Forzar limpieza de recursos
                import gc
                gc.collect()
                
                logging.info(f"Cita {idx} completada. Recursos liberados.")
            
            # Pausa entre ejecuciones (excepto después de la última)
            if idx < len(users):
                tiempo_espera = random.uniform(5, 10)
                print(f"\n⏳ Esperando {tiempo_espera:.1f} segundos antes de procesar la siguiente cita...\n")
                time.sleep(tiempo_espera)
        
        # Resumen final
        print(f"\n{'='*60}")
        print(f"📊 RESUMEN DE EJECUCIÓN")
        print(f"{'='*60}")
        print(f"✅ Citas exitosas: {resultados['exitosas']}/{resultados['total']}")
        print(f"❌ Citas fallidas: {resultados['fallidas']}/{resultados['total']}")
        print(f"{'='*60}\n")
        
        logging.info(f"Proceso completado para user_id={user_id}. Exitosas: {resultados['exitosas']}, Fallidas: {resultados['fallidas']}")
        
    except Exception as e:
        logging.error(f"Error general al ejecutar bot para user_id={user_id}: {e}")
        logging.error(traceback.format_exc())
        print(f"❌ Error general: {e}")


if __name__ == "__main__":
    logging.info("="*60)
    logging.info("INICIANDO BOT DE AGENDAMIENTO DE CITAS - MODO SECUENCIAL")
    logging.info("="*60)
    
    # Obtener USER_ID de variable de entorno o usar valor por defecto
    USER_ID = int(os.getenv('USER_ID', '1'))
    BOT_MODE = os.getenv('BOT_MODE', 'headless')
    
    logging.info(f"Configuración: USER_ID={USER_ID}, BOT_MODE={BOT_MODE}")
    logging.info("Modo: SECUENCIAL (un navegador a la vez)")
    
    try:
        # Verificar conexión a BD
        conn = conectar_db()
        if not conn:
            logging.error("No se pudo conectar a la base de datos")
            sys.exit(1)
        conn.close()
        logging.info("✅ Conexión a base de datos exitosa")
        
        # Ejecutar el bot SECUENCIALMENTE
        ejecutar_bot_para_usuario(USER_ID, bot_mode=BOT_MODE)
        
    except KeyboardInterrupt:
        logging.info("\n⚠️  Proceso interrumpido por el usuario")
        stop_event.set()
        print("\n⚠️  Deteniendo proceso...")
    except Exception as e:
        logging.error(f"❌ Error fatal: {e}")
        logging.error(traceback.format_exc())
    finally:
        logging.info("🏁 Bot finalizado")
        print("\n🏁 Proceso finalizado")