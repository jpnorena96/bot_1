# selenium_bot.py

import time
import logging
import mysql.connector
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
import random 
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    NoSuchElementException, TimeoutException, ElementNotInteractableException,
    ElementClickInterceptedException
)
from datetime import datetime, time as dt_time, timedelta
import pytz

# Configurar logger
logging.basicConfig(
    filename='selenium_bot.log',  # Archivo de log
    filemode='a',
    format='%(asctime)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Configuración de la zona horaria
timezone = pytz.timezone('America/Mexico_City')

# Función para agregar retrasos aleatorios
def random_sleep(min_seconds=1, max_seconds=3):
    """Agrega un retraso aleatorio entre min_seconds y max_seconds."""
    time.sleep(random.uniform(min_seconds, max_seconds))

# Función para conectar a la base de datos MySQL
def conectar_db():
    """Establece una conexión con la base de datos MySQL."""
    try:
        conn = mysql.connector.connect(
            host='database-1.c3ms4mcgg48s.us-east-1.rds.amazonaws.com',
            user='root',
            password='Maria123',
            database='visa_bot_dbpe4'
        )
        return conn
    except mysql.connector.Error as err:
        logging.error(f"Error conectando a la base de datos: {err}")
        return None

class VisaAppointmentBot:
    """Clase que maneja la automatización del agendamiento de citas."""

    def __init__(self, email, password, profile):
        """
        Inicializa el bot con las credenciales del usuario y el perfil específico.

        Args:
            email (str): Correo electrónico del usuario.
            password (str): Contraseña del usuario.
            profile (dict): Diccionario con la información del perfil.
        """
        self.email = email
        self.password = password
        self.profile = profile  # Diccionario con los detalles del perfil
        self.driver = None

    def iniciar_navegador(self):
        """Inicializa el navegador Chrome con opciones configuradas."""
        chrome_options = webdriver.ChromeOptions()
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--start-maximized")
        chrome_options.add_argument("--disable-infobars")
        # chrome_options.add_argument("--headless")  # Descomenta si deseas modo headless
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--disable-popup-blocking")
        chrome_options.add_argument("--disable-notifications")

        try:
            self.driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
            self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                'source': '''
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    })
                '''
            })
            logging.info("Navegador Chrome inicializado correctamente.")
        except Exception as e:
            logging.error(f"Error al inicializar el navegador: {e}")
            raise

    def iniciar_sesion(self):
        """Inicia sesión en el sitio de agendamiento de citas."""
        try:
            self.driver.get('https://ais.usvisa-info.com/es-mx/niv/users/sign_in')
            logging.info("Navegado a la página de inicio de sesión.")

            # Esperar a que los campos de email y password estén presentes
            email_field = WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.ID, 'user_email'))
            )
            password_field = self.driver.find_element(By.ID, 'user_password')

            # Ingresar credenciales
            email_field.send_keys(self.email)
            password_field.send_keys(self.password)
            logging.info("Credenciales ingresadas.")

            # Aceptar términos y condiciones si es necesario
            try:
                tc_checkbox = self.driver.find_element(By.ID, 'policy_confirmed')
                if not tc_checkbox.is_selected():
                    tc_checkbox.click()
                    logging.info("Términos y condiciones aceptados.")
            except NoSuchElementException:
                logging.warning("Checkbox de términos y condiciones no encontrado.")

            # Hacer clic en "Iniciar sesión"
            login_button = self.driver.find_element(By.NAME, 'commit')
            login_button.click()
            logging.info("Botón de inicio de sesión clicado.")

            # Esperar a que la página principal cargue
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div.application"))
            )
            logging.info("Inicio de sesión exitoso.")
        except TimeoutException:
            logging.error("Timeout al intentar iniciar sesión.")
            self.driver.quit()
            raise
        except Exception as e:
            logging.error(f"Error durante el inicio de sesión: {e}")
            self.driver.quit()
            raise

    def obtener_perfiles(self):
        """
        Obtiene todos los perfiles disponibles después del inicio de sesión.

        Returns:
            list: Lista de diccionarios con información de cada perfil.
        """
        perfiles = []
        try:
            # Esperar a que los perfiles estén presentes
            profiles_elements = WebDriverWait(self.driver, 20).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.application"))
            )
            logging.info(f"Encontrados {len(profiles_elements)} perfiles.")

            for profile_element in profiles_elements:
                try:
                    # Extraer el IVR ID
                    ivr_element = profile_element.find_element(
                        By.XPATH, ".//div[contains(text(), 'Número de identificación de cuenta IVR')]/strong"
                    )
                    ivr_id = ivr_element.text.strip()

                    # Extraer el Schedule ID del enlace 'Continuar'
                    continuar_element = profile_element.find_element(
                        By.XPATH, ".//a[contains(@href, '/continue_actions')]"
                    )
                    continue_url = continuar_element.get_attribute('href')
                    schedule_id = continue_url.split('/schedule/')[1].split('/continue_actions')[0]

                    perfiles.append({
                        'ivr_id': ivr_id,
                        'schedule_id': schedule_id,
                        'continue_url': continue_url
                    })
                    logging.info(f"Perfil encontrado: IVR ID={ivr_id}, Schedule ID={schedule_id}")
                except NoSuchElementException:
                    logging.warning("No se pudo extraer información de un perfil.")
        except TimeoutException:
            logging.error("No se encontraron perfiles después del inicio de sesión.")
        except Exception as e:
            logging.error(f"Error al obtener perfiles: {e}")

        return perfiles

    def navegar_a_continue(self, continue_url):
        """
        Navega a la URL de continuar para un perfil específico.

        Args:
            continue_url (str): URL de continuación para el perfil.

        Returns:
            bool: True si la navegación fue exitosa, False en caso contrario.
        """
        try:
            self.driver.get(continue_url)
            logging.info(f"Navegado a {continue_url}")
            random_sleep()
            # Verificar que la página cargó correctamente
            WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div.application"))
            )
            return True
        except TimeoutException:
            logging.error(f"Timeout al navegar a {continue_url}")
            return False
        except Exception as e:
            logging.error(f"Error al navegar a {continue_url}: {e}")
            return False

    def seleccionar_opcion_programar_o_reprogramar(self):
        """
        Selecciona la opción de programar o reprogramar cita.
        """
        random_sleep()
        try:
            # Intentar expandir el acordeón de "Programe la cita"
            programar_cita_accordion = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'accordion-title') and contains(text(), 'Programe la cita')]"))
            )
            programar_cita_accordion.click()
            logging.info("Acordeón 'Programe la cita' expandido.")
            random_sleep()

            # Hacer clic en el botón "Programe la cita"
            programar_cita_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button') and contains(text(), 'Programe la cita')]"))
            )
            programar_cita_button.click()
            logging.info("Botón 'Programe la cita' clicado.")
            random_sleep()

            # Verificar y hacer clic en el botón "Continuar" si aparece
            self.verificar_y_hacer_click_continuar()

        except TimeoutException:
            logging.error("No se encontró la opción 'Programe la cita'. Intentando con 'Reprogramar cita'.")
            self.expandir_reprogramar_cita()
        except Exception as e:
            logging.error(f"Error al seleccionar opción de agendamiento: {e}")

    def expandir_reprogramar_cita(self):
        """
        Expande el acordeón de 'Reprogramar cita' y selecciona la opción correspondiente.
        """
        random_sleep()
        try:
            reprogramar_cita_accordion = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'accordion-title') and contains(text(), 'Reprogramar cita')]"))
            )
            reprogramar_cita_accordion.click()
            logging.info("Acordeón 'Reprogramar cita' expandido.")
            random_sleep()

            # Hacer clic en el botón "Reprogramar cita"
            reprogramar_cita_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button') and contains(text(), 'Reprogramar cita')]"))
            )
            reprogramar_cita_button.click()
            logging.info("Botón 'Reprogramar cita' clicado.")
            random_sleep()

            # Verificar y hacer clic en el botón "Continuar" si aparece
            self.verificar_y_hacer_click_continuar()

        except TimeoutException:
            logging.error("No se encontró la opción 'Reprogramar cita'.")
        except Exception as e:
            logging.error(f"Error al expandir y seleccionar 'Reprogramar cita': {e}")

    def verificar_y_hacer_click_continuar(self):
        """
        Verifica si el botón 'Continuar' está presente y hace clic en él.
        """
        try:
            continuar_button = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@type='submit' and @name='commit' and @value='Continuar']"))
            )
            continuar_button.click()
            logging.info("Botón 'Continuar' clicado.")
            random_sleep()
        except TimeoutException:
            logging.info("Botón 'Continuar' no encontrado, continuando sin él.")
        except Exception as e:
            logging.error(f"Error al hacer clic en 'Continuar': {e}")

    def seleccionar_consulado(self):
        """
        Selecciona el consulado especificado en el perfil.
        """
        consulado = self.profile['consulate']
        try:
            consulate_dropdown = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'appointments_consulate_appointment_facility_id'))
            )
            consulate_dropdown.clear()
            consulate_dropdown.send_keys(consulado)
            logging.info(f"Consulado seleccionado: {consulado}")
            random_sleep()
        except TimeoutException:
            logging.error("No se pudo encontrar el desplegable de consulado.")
            raise
        except Exception as e:
            logging.error(f"Error al seleccionar el consulado: {e}")
            raise

    def seleccionar_fecha(self, calendar_id, min_fecha, max_fecha):
        """
        Selecciona una fecha en el calendario dentro del rango especificado.

        Args:
            calendar_id (str): ID del elemento del calendario.
            min_fecha (str): Fecha mínima en formato 'YYYY-MM-DD'.
            max_fecha (str): Fecha máxima en formato 'YYYY-MM-DD'.
        """
        try:
            date_field = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, calendar_id))
            )
            date_field.click()
            logging.info(f"Campo de fecha '{calendar_id}' clicado.")
            random_sleep()

            # Convertir las fechas a objetos datetime
            min_date = datetime.strptime(min_fecha, "%Y-%m-%d").date()
            max_date = datetime.strptime(max_fecha, "%Y-%m-%d").date()

            while True:
                # Obtener el mes y año actuales del calendario
                calendar_title = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.CLASS_NAME, 'ui-datepicker-title'))
                ).text
                current_date = datetime.strptime(calendar_title, '%B %Y').date()

                if current_date < min_date.replace(day=1):
                    # Avanzar al siguiente mes
                    next_button = self.driver.find_element(By.CLASS_NAME, 'ui-datepicker-next')
                    next_button.click()
                    logging.info("Avanzando al siguiente mes en el calendario.")
                    random_sleep()
                elif current_date > max_date.replace(day=1):
                    # Retroceder al mes anterior
                    prev_button = self.driver.find_element(By.CLASS_NAME, 'ui-datepicker-prev')
                    prev_button.click()
                    logging.info("Retrocediendo al mes anterior en el calendario.")
                    random_sleep()
                else:
                    # Buscar fechas disponibles dentro del rango
                    available_dates = self.driver.find_elements(By.XPATH, "//a[contains(@class, 'ui-state-default') and not(contains(@class, 'ui-state-disabled'))]")
                    fecha_seleccionada = None

                    for date_element in available_dates:
                        day = int(date_element.text)
                        fecha = datetime(current_date.year, current_date.month, day).date()

                        if min_date <= fecha <= max_date:
                            date_element.click()
                            fecha_seleccionada = fecha
                            logging.info(f"Fecha seleccionada: {fecha}")
                            random_sleep()
                            break

                    if fecha_seleccionada:
                        break
                    else:
                        logging.warning("No se encontraron fechas válidas en el mes actual.")
                        # Intentar avanzar al siguiente mes
                        next_button = self.driver.find_element(By.CLASS_NAME, 'ui-datepicker-next')
                        next_button.click()
                        random_sleep()
        except TimeoutException:
            logging.error(f"Timeout al seleccionar fecha con ID '{calendar_id}'.")
            raise
        except Exception as e:
            logging.error(f"Error al seleccionar fecha: {e}")
            raise

    def seleccionar_hora(self, time_dropdown_id, min_hora, max_hora):
        """
        Selecciona una hora en el desplegable dentro del rango especificado.

        Args:
            time_dropdown_id (str): ID del elemento desplegable de horas.
            min_hora (str): Hora mínima en formato 'HH:MM'.
            max_hora (str): Hora máxima en formato 'HH:MM'.
        """
        try:
            time_dropdown = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, time_dropdown_id))
            )
            time_dropdown.click()
            logging.info(f"Desplegable de hora '{time_dropdown_id}' clicado.")
            random_sleep()

            # Obtener las opciones de hora disponibles
            time_options = time_dropdown.find_elements(By.TAG_NAME, 'option')
            selected = False

            for option in time_options:
                hora_text = option.get_attribute('value')
                if hora_text:
                    hora = datetime.strptime(hora_text, "%H:%M").time()
                    min_time_obj = datetime.strptime(min_hora, "%H:%M").time()
                    max_time_obj = datetime.strptime(max_hora, "%H:%M").time()

                    if min_time_obj <= hora <= max_time_obj:
                        option.click()
                        logging.info(f"Hora seleccionada: {hora_text}")
                        selected = True
                        break

            if not selected:
                logging.warning(f"No se encontró una hora dentro del rango {min_hora} - {max_hora}.")
        except TimeoutException:
            logging.error(f"Timeout al seleccionar hora con ID '{time_dropdown_id}'.")
            raise
        except Exception as e:
            logging.error(f"Error al seleccionar hora: {e}")
            raise

    def seleccionar_cita(self):
        """
        Selecciona la cita para el consulado especificado en el perfil.
        """
        consulate = self.profile['consulate']
        min_date = self.profile['min_consulate_date']
        max_date = self.profile['max_consulate_date']
        min_time = self.profile['min_consulate_time']
        max_time = self.profile['max_consulate_time']

        try:
            self.seleccionar_consulado()
            self.seleccionar_fecha('appointments_consulate_appointment_date', min_date, max_date)
            self.seleccionar_hora('appointments_consulate_appointment_time', min_time, max_time)
            logging.info(f"Cita para consulado '{consulate}' seleccionada.")
        except Exception as e:
            logging.error(f"Error al seleccionar cita para consulado: {e}")
            raise

    def seleccionar_cita_asc(self):
        """
        Selecciona la cita para el Consulado ASC especificado en el perfil.
        """
        asc_consulate = self.profile['consulate_asc']
        min_date = self.profile['min_asc_date']
        max_date = self.profile['max_asc_date']
        min_time = self.profile['min_asc_time']
        max_time = self.profile['max_asc_time']

        try:
            asc_dropdown = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.ID, 'appointments_asc_appointment_facility_id'))
            )
            asc_dropdown.clear()
            asc_dropdown.send_keys(asc_consulate)
            logging.info(f"Consulado ASC seleccionado: {asc_consulate}")
            random_sleep()

            self.seleccionar_fecha('appointments_asc_appointment_date', min_date, max_date)
            self.seleccionar_hora('appointments_asc_appointment_time', min_time, max_time)
            logging.info(f"Cita para Consulado ASC '{asc_consulate}' seleccionada.")
        except TimeoutException:
            logging.error("No se pudo encontrar el desplegable de Consulado ASC.")
            raise
        except Exception as e:
            logging.error(f"Error al seleccionar cita para Consulado ASC: {e}")
            raise

    def confirmar_agendamiento(self):
        """
        Hace clic en el botón 'Confirmar' en la ventana de confirmación.
        """
        try:
            confirmar_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button') and contains(text(), 'Confirmar')]"))
            )
            confirmar_button.click()
            logging.info("Botón 'Confirmar' clicado.")
            random_sleep()
        except TimeoutException:
            logging.error("No se encontró el botón 'Confirmar' en la ventana de confirmación.")
            raise
        except Exception as e:
            logging.error(f"Error al hacer clic en 'Confirmar': {e}")
            raise

    def confirmar_cita(self):
        """
        Hace clic en el botón de programación/reprogramación y confirma la cita.
        """
        try:
            # Hacer clic en el botón de programación/reprogramación
            submit_button = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'appointments_submit'))
            )
            submit_button.click()
            logging.info("Botón de programación/reprogramación clicado.")
            random_sleep()

            # Confirmar el agendamiento si aparece la ventana de confirmación
            self.confirmar_agendamiento()

        except TimeoutException:
            logging.error("No se pudo hacer clic en el botón de programación/reprogramación.")
            raise
        except Exception as e:
            logging.error(f"Error al confirmar cita: {e}")
            raise

    def actualizar_estado_cita(self, nuevo_estado):
        """
        Actualiza el estado de la cita en la base de datos.

        Args:
            nuevo_estado (str): Nuevo estado de la cita (por ejemplo, 'Agendado').
        """
        email = self.profile['email']
        ivr_id = self.profile['ivr_id']
        schedule_id = self.profile['schedule_id']

        conn = conectar_db()
        if not conn:
            logging.error("No se pudo conectar a la base de datos para actualizar el estado.")
            return

        try:
            cursor = conn.cursor()
            query = """
                UPDATE user_appointments
                SET status = %s
                WHERE email = %s AND ivr_id = %s AND schedule_id = %s
            """
            cursor.execute(query, (nuevo_estado, email, ivr_id, schedule_id))
            conn.commit()
            logging.info(f"Estado de la cita actualizado a '{nuevo_estado}' para {email}.")
            conn.close()
        except mysql.connector.Error as err:
            logging.error(f"Error al actualizar el estado de la cita: {err}")
            conn.close()

    def ejecutar_agendamiento(self):
        """
        Ejecuta el flujo completo de agendamiento de citas.
        """
        try:
            self.iniciar_navegador()
            self.iniciar_sesion()
            perfiles_disponibles = self.obtener_perfiles()

            # Verificar si el perfil actual está en los perfiles disponibles
            perfil_objetivo = next(
                (p for p in perfiles_disponibles if p['ivr_id'] == self.profile['ivr_id'] and p['schedule_id'] == self.profile['schedule_id']),
                None
            )

            if not perfil_objetivo:
                logging.error("Perfil objetivo no encontrado en la lista de perfiles disponibles.")
                return

            # Navegar a la URL de continuar
            navegacion_exitosa = self.navegar_a_continue(perfil_objetivo['continue_url'])
            if not navegacion_exitosa:
                logging.error("No se pudo navegar a la URL de continuar.")
                return

            # Seleccionar opciones de agendamiento
            self.seleccionar_opcion_programar_o_reprogramar()

            # Seleccionar cita para el consulado
            self.seleccionar_cita()

            # Seleccionar cita para el Consulado ASC
            self.seleccionar_cita_asc()

            # Confirmar la cita
            self.confirmar_cita()

            # Actualizar el estado de la cita en la base de datos
            self.actualizar_estado_cita("Agendado")

            logging.info(f"Agendamiento completado exitosamente para {self.profile['email']}.")

        except Exception as e:
            logging.error(f"Error durante el agendamiento: {e}")
        finally:
            if self.driver:
                self.driver.quit()
                logging.info("Navegador cerrado.")

def ejecutar_bot(email, password, profile):
    """
    Función externa para ejecutar el bot de agendamiento.

    Args:
        email (str): Correo electrónico del usuario.
        password (str): Contraseña del usuario.
        profile (dict): Diccionario con la información del perfil.
    """
    bot = VisaAppointmentBot(email, password, profile)
    bot.ejecutar_agendamiento()
