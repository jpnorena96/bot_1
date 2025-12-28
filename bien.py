# selenium_bot.py

import time
import random
import logging
import subprocess
import os
import mysql.connector
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.common.exceptions import (
    NoSuchElementException, TimeoutException, ElementNotInteractableException, 
    ElementClickInterceptedException
)
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium import webdriver
from datetime import datetime, time as dt_time, timedelta
import pytz

# Configurar logger
logging.basicConfig(level=logging.INFO)

# Definir la zona horaria
timezone = pytz.timezone('America/Mexico_City')

# Función para agregar retrasos controlados
def random_sleep(min_seconds=0.5, max_seconds=1):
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

# Conectar a la base de datos MySQL
def get_users_from_db():
    """Obtiene todos los usuarios con el estado 'pending'."""
    try:
        conn = mysql.connector.connect(
            host='database-1.c3ms4mcgg48s.us-east-1.rds.amazonaws.com',
            user='root',
            password='Maria123',  # Asegúrate de que la contraseña es correcta
            database='visa_bot_db'
        )
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM user_appointments WHERE status = 'pending'")
        users = cursor.fetchall()  # fetchall para obtener todos los registros
        conn.close()
        return users
    except mysql.connector.Error as err:
        logging.error(f"Error conectando a la base de datos: {err}")
        return []

# Función para actualizar el estado del usuario en la base de datos
def update_user_status(user_id, status):
    """Actualiza el estado de un usuario en la tabla user_appointments."""
    try:
        conn = mysql.connector.connect(
            host='database-1.c3ms4mcgg48s.us-east-1.rds.amazonaws.com',
            user='root',
            password='Maria123',  # Asegúrate de que la contraseña es correcta
            database='visa_bot_db'
        )
        cursor = conn.cursor()
        query = "UPDATE user_appointments SET status = %s WHERE id = %s"
        cursor.execute(query, (status, user_id))
        conn.commit()
        logging.info(f"Estado del usuario {user_id} actualizado a '{status}'")
        conn.close()
    except mysql.connector.Error as err:
        logging.error(f"Error actualizando el estado del usuario {user_id}: {err}")

# Función para ejecutar el script de AutoHotkey para cambiar la IP
def cambiar_ip_windows():
    try:
        # Obtén la ruta completa del script AHK desde la ubicación actual
        script_path = os.path.join(os.path.dirname(__file__), 'PROTON_SCRIPT.ahk')
        
        # Ejecuta el script AutoHotkey para desconectar y reconectar ProtonVPN
        subprocess.run([script_path], check=True)
        
        logging.info("Cambio de IP ejecutado correctamente.")
    except subprocess.CalledProcessError as e:
        logging.error(f"Error al cambiar IP: {e}")

class VisaAppointmentBot:
    def __init__(self, email, password, bot_mode="headless"):
        self.email = email
        self.password = password
        self.bot_mode = bot_mode

        # Configurar navegador para Chrome
        service = Service(ChromeDriverManager().install())
        chrome_options = webdriver.ChromeOptions()

        # Evitar detección de automatización
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36"
        )

        # Configuración específica según el modo del bot
        if bot_mode == "headless":
            chrome_options.add_argument("--headless")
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
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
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

    def iniciar_sesion(self):
        try:
            self.driver.get('https://ais.usvisa-info.com/es-pe/niv/users/sign_in')

            # Ingresar el correo
            email_field = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'user_email'))
            )
            email_field.send_keys(self.email)
            random_sleep(0.5, 1)  # Pausa de 0.5 a 1 segundo

            # Ingresar la contraseña
            password_field = self.driver.find_element(By.ID, 'user_password')
            password_field.send_keys(self.password)
            random_sleep(0.5, 1)  # Pausa de 0.5 a 1 segundo

            # Aceptar los términos y condiciones
            tc_checkbox = self.driver.find_element(By.ID, 'policy_confirmed')
            self.driver.execute_script("arguments[0].click();", tc_checkbox)
            random_sleep(0.5, 1)  # Pausa de 0.5 a 1 segundo

            # Hacer clic en "Iniciar sesión"
            login_button = self.driver.find_element(By.NAME, 'commit')
            login_button.click()

            logging.info(f"Sesión iniciada para el usuario: {self.email}")
        except Exception as e:
            logging.error(f"Error al iniciar sesión: {e}")
            raise

    def continuar_informacion_general(self):
        try:
            continue_button = WebDriverWait(self.driver, 10, poll_frequency=0.5).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]"))
            )
            continue_button.click()
            random_sleep(1, 1.5)  # Pausa de 1 a 1.5 segundos
            logging.info("Se continuó correctamente en el proceso de información general.")
        except (NoSuchElementException, TimeoutException) as e:
            logging.error(f"Error al continuar en la información general: {e}")

    def seleccionar_opcion_programar_o_reprogramar(self):
        random_sleep(0.5, 1)  # Pausa de 0.5 a 1 segundo
        try:
            programar_cita_accordion = WebDriverWait(self.driver, 10, poll_frequency=0.5).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='accordion-title' and contains(., 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", programar_cita_accordion)
            programar_cita_accordion.click()
            random_sleep(1, 1.5)  # Pausa de 1 a 1.5 segundos

            programar_cita_boton = WebDriverWait(self.driver, 10, poll_frequency=0.5).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button small primary small-only-expanded' and contains(text(), 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", programar_cita_boton)
            programar_cita_boton.click()
            random_sleep(0.5, 1)  # Pausa de 0.5 a 1 segundo

        except (NoSuchElementException, TimeoutException):
            logging.error("No se encontró la opción 'Programe la cita'. Intentando con 'Reprogramar cita'...")
            self.expandir_reprogramar_cita()

            try:
                self.click_boton_reprogramar()
            except NoSuchElementException:
                logging.error("No se encontró la opción 'Reprogramar cita'.")

        # Verificar si aparece el diálogo de intentos y aceptar
        self.verificar_dialogo_intentos()

        # Agregar aquí la verificación para el botón de "Continuar" de citas familiares
        self.verificar_y_continuar_citas_familiares()

    def verificar_dialogo_intentos(self):
        """Verifica si aparece el diálogo de intentos y selecciona el checkbox y el botón Continuar."""
        try:
            # Seleccionar el checkbox si está presente
            checkbox = WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.ID, 'confirmed_limit_message'))
            )
            self.driver.execute_script("arguments[0].click();", checkbox)
            logging.info("Checkbox de confirmación de límite de intentos seleccionado correctamente.")
            random_sleep(0.5, 1)

            # Hacer clic en el botón Continuar
            continue_button = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@name='commit' and @value='Continue']"))
            )
            continue_button.click()
            logging.info("Botón Continuar clickeado correctamente.")
            random_sleep(0.5, 1)
        except (TimeoutException, NoSuchElementException):
            logging.info("No apareció el diálogo de límite de intentos. Continuando con el flujo normal.")

    def verificar_y_continuar_citas_familiares(self):
        """Verifica si aparece el botón 'Continuar' para citas familiares y lo selecciona si está presente."""
        random_sleep(0.5, 1)
        try:
            continuar_button = WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.XPATH, "//input[@name='commit' and @value='Continuar']"))
            )
            if continuar_button:
                continuar_button.click()
                logging.info("Botón 'Continuar' de citas familiares detectado y clickeado.")
                random_sleep(0.5, 1)
        except (TimeoutException, NoSuchElementException):
            logging.info("No se encontró el botón 'Continuar' para citas familiares. Continuando con el flujo normal.")

    def expandir_reprogramar_cita(self):
        random_sleep(0.5, 1)
        try:
            reprogramar_accordion = WebDriverWait(self.driver, 10, poll_frequency=0.5).until(
                EC.presence_of_element_located((By.XPATH, "//a[@class='accordion-title' and contains(., 'Reprogramar cita')]"))
            )
            reprogramar_accordion.click()
        except TimeoutException:
            logging.error("No se pudo encontrar el acordeón de 'Reprogramar cita'.")

    def click_boton_reprogramar(self):
        try:
            random_sleep(0.5, 1)
            reprogramar_button = WebDriverWait(self.driver, 10, poll_frequency=0.5).until(
                EC.presence_of_element_located((By.XPATH, "//a[contains(@href, 'appointment') and contains(text(), 'Reprogramar cita')]"))
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", reprogramar_button)
            reprogramar_button.click()
        except TimeoutException:
            logging.error("No se encontró el botón 'Reprogramar cita'.")
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", reprogramar_button)

    def seleccionar_consulado(self, consulado):
        """Selecciona el consulado especificado en el dropdown."""
        try:
            random_sleep(0.5, 1)

            # Encuentra el dropdown del consulado
            consulate_dropdown = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'appointments_consulate_appointment_facility_id'))
            )
            select = Select(consulate_dropdown)

            # Verifica si el consulado está disponible en las opciones
            opciones = [option.text for option in select.options]
            if consulado not in opciones:
                logging.error(f"Consulado '{consulado}' no está disponible. Opciones disponibles: {opciones}")
                return False

            # Selecciona el consulado
            select.select_by_visible_text(consulado)
            logging.info(f"Consulado seleccionado correctamente: {consulado}")
            random_sleep(0.5, 1)
            return True

        except TimeoutException:
            logging.error("No se encontró el dropdown del consulado dentro del tiempo esperado.")
            return False

        except Exception as e:
            logging.error(f"Error al seleccionar el consulado: {e}")
            return False

    def seleccionar_fecha(self, calendario_id, min_fecha, max_fecha):
        random_sleep(0.5, 1)
        try:
            date_field = self.driver.find_element(By.ID, calendario_id)
            self.driver.execute_script("arguments[0].scrollIntoView(true);", date_field)

            try:
                date_field.click()
            except ElementNotInteractableException:
                logging.warning("Elemento no interactuable, intentando con JavaScript")
                self.driver.execute_script("arguments[0].click();", date_field)

            while True:
                # Obtener el título del calendario (mes y año actuales)
                try:
                    calendar_title = self.driver.find_element(By.CLASS_NAME, 'ui-datepicker-title').text
                    current_month_year = datetime.strptime(calendar_title, '%B %Y')  # Convertir título a fecha
                except NoSuchElementException:
                    logging.error("No se pudo obtener el título del calendario.")
                    return

                # Verificar si el mes y año actuales están dentro del rango permitido
                if current_month_year.date() > max_fecha:
                    logging.info("Se excedió el rango de fechas permitido. Deteniendo búsqueda.")
                    return  # Salir del bucle si el mes/año actual está fuera del rango

                # Buscar fechas disponibles dentro del rango
                available_dates = self.driver.find_elements(By.XPATH, "//a[contains(@class, 'ui-state-default') and not(contains(@class, 'ui-state-disabled'))]")
                for date in available_dates:
                    try:
                        fecha_seleccionada = datetime.strptime(f"{date.text} {calendar_title}", '%d %B %Y').date()
                    except ValueError:
                        logging.warning(f"Fecha inválida encontrada: {date.text} {calendar_title}")
                        continue

                    if min_fecha <= fecha_seleccionada <= max_fecha:
                        self.driver.execute_script("arguments[0].click();", date)
                        logging.info(f"Fecha seleccionada correctamente: {fecha_seleccionada}")
                        return

                # Si no se encuentra una fecha, avanzar al siguiente mes
                try:
                    next_button = self.driver.find_element(By.CLASS_NAME, "ui-datepicker-next")
                    siguiente_mes = current_month_year + timedelta(days=31)
                    if siguiente_mes.date() > max_fecha:
                        logging.info("El siguiente mes está fuera del rango permitido. Deteniendo búsqueda.")
                        return
                    next_button.click()
                    random_sleep(0.5, 1)
                except NoSuchElementException:
                    logging.error("No se encontró el botón para avanzar al siguiente mes.")
                    return

        except NoSuchElementException as e:
            logging.error(f"No se pudo encontrar el campo de fecha: {e}")
            return

    def seleccionar_hora(self, time_dropdown_id, min_hora, max_hora):
        try:
            random_sleep(0.5, 1)
            
            # Asegurarse de que el dropdown está presente y accesible
            time_dropdown_element = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, time_dropdown_id))
            )
            
            # Obtener el dropdown como un objeto Select
            time_dropdown = Select(time_dropdown_element)
            
            # Iterar sobre las opciones del dropdown
            opciones_disponibles = time_dropdown.options
            for option in opciones_disponibles:
                valor_hora = option.get_attribute('value')
                if valor_hora:  # Ignorar opciones vacías
                    hora = datetime.strptime(valor_hora, "%H:%M").time()
                    if min_hora <= hora <= max_hora:
                        # Seleccionar la opción válida
                        time_dropdown.select_by_value(valor_hora)
                        logging.info(f"Hora seleccionada correctamente: {hora}")
                        return
            
            logging.warning("No se encontraron horas dentro del rango especificado.")
        except TimeoutException:
            logging.error("No se encontró el dropdown de tiempo dentro del tiempo de espera.")
        except Exception as e:
            logging.error(f"Error al seleccionar la hora: {e}")

    def seleccionar_cita(self, consulado, min_fecha, max_fecha, min_hora, max_hora):
        self.seleccionar_consulado(consulado)
        self.seleccionar_fecha('appointments_consulate_appointment_date', min_fecha, max_fecha)
        self.seleccionar_hora('appointments_consulate_appointment_time', min_hora, max_hora)

        # Hacer clic en el botón de programar/reprogramar una vez seleccionada la hora
        random_sleep(0.5, 1)
        try:
            reprogramar_button = self.driver.find_element(By.ID, 'appointments_submit')
            self.driver.execute_script("arguments[0].scrollIntoView(true);", reprogramar_button)
            reprogramar_button.click()
            logging.info("Botón de programar/reprogramar cita clickeado correctamente.")
        except NoSuchElementException:
            logging.error("No se encontró el botón para programar/reprogramar la cita.")
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            logging.info("Botón de programar/reprogramar cita clickeado correctamente mediante JavaScript.")

        # Confirmar la cita si aparece un modal de confirmación
        try:
            confirmar_button = WebDriverWait(self.driver, 5, poll_frequency=0.5).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button alert' and text()='Confirmar']"))
            )
            confirmar_button.click()
            logging.info("Botón de confirmación clickeado correctamente.")
            random_sleep(0.5, 1)

            # Actualizar el estado del usuario a 'agendado' después de confirmar
            update_user_status(self.email, 'agendado')
        except (TimeoutException, NoSuchElementException):
            logging.info("No apareció el modal de confirmación. Continuando con el flujo normal.")

    def confirmar_cita(self):
        random_sleep(0.5, 1)
        try:
            submit_button = self.driver.find_element(By.ID, 'appointments_submit')
            submit_button.click()
            logging.info("Botón de confirmación de cita clickeado.")
        except NoSuchElementException:
            logging.error("No se encontró el botón para confirmar la cita.")

    def verificar_confirmacion(self):
        random_sleep(0.5, 1)
        try:
            # Verificar algún elemento que confirme la cita
            confirmation_message = WebDriverWait(self.driver, 10, poll_frequency=0.5).until(
                EC.presence_of_element_located((By.XPATH, "//div[contains(@class, 'confirmation')]"))
            )
            if confirmation_message:
                logging.info("Cita programada exitosamente.")
        except (TimeoutException, NoSuchElementException):
            logging.error("No se pudo verificar la confirmación de la cita.")

    def cerrar(self):
        random_sleep(0.5, 1)
        self.driver.quit()

# Función para ejecutar el flujo de agendamiento de citas para cada usuario
def ejecutar_flujo_usuario(user, bot_mode="headless"):
    """
    Ejecuta el flujo completo para un usuario.
    :param user: Datos del usuario.
    :param bot_mode: Modo de ejecución del bot ("headless" o "with_browser").
    """
    bot = None  # Inicializar el bot fuera del bloque try para usarlo en finally
    try:
        logging.info(f"Procesando al usuario: {user['email']} en modo {bot_mode}.")

        # Crear una instancia del bot e iniciar sesión
        bot = VisaAppointmentBot(user['email'], user['password'], bot_mode)
        bot.iniciar_sesion()

        # Continuar el flujo del usuario
        bot.continuar_informacion_general()
        bot.seleccionar_opcion_programar_o_reprogramar()

        # Convertir las horas a objetos de tiempo
        min_hora = convertir_hora(user['min_consulate_time'])
        max_hora = convertir_hora(user['max_consulate_time'])

        # Seleccionar la cita consular
        bot.seleccionar_cita(
            user['consulate'], 
            user['min_consulate_date'], 
            user['max_consulate_date'], 
            min_hora, 
            max_hora
        )

        # Confirmar la cita
        bot.confirmar_cita()
        bot.verificar_confirmacion()

        # Actualizar el estado del usuario a "agendado"
        update_user_status(user['id'], 'agendado')

        logging.info(f"Cita programada y estado actualizado para el usuario: {user['email']}.")
    except Exception as e:
        logging.error(f"Error procesando al usuario {user['email']}: {e}")
    finally:
        if bot:
            bot.cerrar()