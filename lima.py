self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setStyleSheet("""
            QTextEdit {
                background: #1a1a1a;
                color: #00ff00;
                border: 1px solid #343a40;
                border-radius: 8px;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 11px;
                padding: 10px;
            }
        """)
        log_layout.addWidget(self.log_output)
        
        main_layout.addWidget(log_frame)

    def create_status_bar(self):
        """Crea una barra de estado profesional."""
        status_bar = self.statusBar()
        status_bar.setStyleSheet("""
            QStatusBar {
                background: #f8f9fa;
                border-top: 1px solid #dee2e6;
                padding: 5px;
                font-size: 12px;
            }
        """)
        
        self.connection_label = QLabel("🟢 Conectado")
        status_bar.addWidget(self.connection_label)
        
        status_bar.addWidget(QLabel(" | "))
        
        self.user_count_label = QLabel("👥 0 usuarios")
        status_bar.addWidget(self.user_count_label)
        
        status_bar.addWidget(QLabel(" | "))
        
        self.bot_status_label = QLabel("🤖 Bot inactivo")
        status_bar.addWidget(self.bot_status_label)
        
        self.time_label = QLabel()
        self.update_time()
        status_bar.addPermanentWidget(self.time_label)
        
        time_timer = QTimer()
        time_timer.timeout.connect(self.update_time)
        time_timer.start(1000)

    def update_time(self):
        """Actualiza la hora en la barra de estado."""
        current_time = datetime.now().strftime("🕐 %H:%M:%S")
        self.time_label.setText(current_time)

    def set_active_nav_button(self, button_text):
        """Establece el botón de navegación activo."""
        for text, btn in self.nav_buttons.items():
            btn.setChecked(text == button_text)

    def mostrar_dashboard(self):
        """Muestra el dashboard principal."""
        self.clear_content_area()
        dashboard = DashboardWidget(self.user_id)
        self.content_area.addWidget(dashboard)
        self.set_active_nav_button("📊 Dashboard")

    def mostrar_usuarios(self):
        """Muestra la gestión de usuarios."""
        self.clear_content_area()
        user_management = UserManagementWidget(self.user_id)
        self.content_area.addWidget(user_management)
        self.set_active_nav_button("👥 Gestión de Usuarios")

    def mostrar_configuracion(self):
        """Muestra la configuración."""
        self.clear_content_area()
        config_widget = ConfigurationWidget()
        self.content_area.addWidget(config_widget)
        self.set_active_nav_button("⚙️ Configuración")

    def clear_content_area(self):
        """Limpia el área de contenido."""
        while self.content_area.count() > 0:
            widget = self.content_area.widget(0)
            self.content_area.removeWidget(widget)
            widget.deleteLater()

    def cambiar_modo_bot(self, text):
        """Cambia el modo del bot según la selección."""
        if "Oculto" in text:
            self.bot_mode = "headless"
        else:
            self.bot_mode = "visible"
        logging.error(f"Modo del bot cambiado a: {self.bot_mode}")

    def actualizar_browser_count(self, text):
        """Actualiza el número de navegadores paralelos."""
        try:
            new_count = int(text)
            if self.executor:
                self.executor.shutdown(wait=False)
            self.executor = ThreadPoolExecutor(max_workers=new_count)
            logging.error(f"Número de navegadores paralelos actualizado a: {new_count}")
        except ValueError:
            logging.error(f"Valor inválido para el número de navegadores: {text}")

    def run_bot_all(self):
        """Ejecuta el bot para todos los usuarios pendientes."""
        if stop_event.is_set():
            logging.error("Ejecución detenida. No se puede ejecutar el bot.")
            return

        if self.futures and any(not f.done() for f in self.futures):
            QMessageBox.warning(self, "Bot en Ejecución", "El bot ya está en ejecución. Espera a que termine.")
            return

        users = self.get_users_from_db()
        if not users:
            QMessageBox.information(self, "Sin Usuarios", "No hay usuarios pendientes para procesar.")
            return

        browser_count = int(self.browser_combo.currentText())

        if self.executor is None or self.executor._shutdown:
            self.executor = ThreadPoolExecutor(max_workers=browser_count)

        self.futures = []
        for user in users:
            future = self.executor.submit(ejecutar_flujo_usuario, user, self.bot_mode)
            self.futures.append(future)

        self.bot_status_label.setText("🤖 Bot ejecutándose")
        QMessageBox.information(self, "Bot Iniciado", f"Bot ejecutado para {len(users)} usuario(s) con {browser_count} navegador(es).")

    def toggle_bot(self):
        """Alterna el ciclo automático del bot."""
        if self.bot_running:
            self.stop_bot_cycle()
        else:
            self.start_bot_cycle()

    def start_bot_cycle(self):
        """Inicia el ciclo automático."""
        if self.bot_running:
            return

        browser_count = int(self.browser_combo.currentText())

        if self.executor:
            if self.executor._shutdown:
                self.executor = ThreadPoolExecutor(max_workers=browser_count)
        else:
            self.executor = ThreadPoolExecutor(max_workers=browser_count)

        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)

        self.bot_running = True
        self.auto_toggle_btn.setText("🛑 Detener Ciclo")
        self.auto_toggle_btn.setChecked(True)
        self.bot_status_label.setText("🤖 Bot automático activo")
        QMessageBox.information(self, "Ciclo Automático", "El ciclo automático se ha habilitado.")

    def stop_bot_cycle(self):
        """Detiene el ciclo automático."""
        if self.scheduler.get_job('bot_cycle'):
            try:
                self.scheduler.remove_job('bot_cycle')
            except Exception as e:
                logging.error(f"No se pudo detener el ciclo automático: {e}")

        self.bot_running = False
        self.auto_toggle_btn.setText("🔄 Ciclo Automático")
        self.auto_toggle_btn.setChecked(False)
        self.bot_status_label.setText("🤖 Bot inactivo")
        QMessageBox.information(self, "Ciclo Automático", "El ciclo automático se ha deshabilitado.")

    def get_users_from_db(self):
        """Obtiene usuarios pendientes de la base de datos."""
        try:
            users = get_users_from_db(self.user_id, 'pending')
            self.user_count_label.setText(f"👥 {len(users)} usuarios")
            return users
        except mysql.connector.Error as e:
            logging.error(f"Error al obtener usuarios: {e}")
            self.connection_label.setText("🔴 Error de conexión")
            return []

    def check_futures(self):
        """Revisa el estado de las tareas del bot."""
        if self.futures:
            if all(f.done() for f in self.futures):
                self.bot_status_label.setText("🤖 Bot completado")
                self.futures = []

    def verificar_scheduler(self):
        """Verifica que el scheduler esté funcionando."""
        if not self.scheduler.get_job('bot_cycle') and self.bot_running:
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)

    def append_log(self, message):
        """Agrega mensaje al log."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}"
        self.log_output.append(formatted_message)
        
        cursor = self.log_output.textCursor()
        cursor.movePosition(cursor.Start)
        lines = self.log_output.toPlainText().split('\n')
        if len(lines) > 100:
            cursor.select(cursor.LineUnderCursor)
            cursor.removeSelectedText()

    def show_warning(self, message):
        """Muestra advertencia en la barra de estado."""
        self.statusBar().showMessage(f"⚠️ {message}", 5000)

    def show_error(self, message):
        """Muestra error en la barra de estado."""
        self.statusBar().showMessage(f"❌ {message}", 5000)

    def on_bot_completed(self, message):
        """Maneja la señal de bot completado."""
        QMessageBox.information(self, "✅ Completado", message)

    def on_bot_error(self, error_message):
        """Maneja errores del bot."""
        QMessageBox.critical(self, "❌ Error", f"Error en el bot: {error_message}")

    def on_bot_warning(self, warning_message):
        """Maneja advertencias del bot."""
        self.show_warning(warning_message)

    def cerrar_sesion(self):
        """Cierra la sesión actual."""
        reply = QMessageBox.question(
            self, "Confirmar Cierre",
            "¿Deseas cerrar sesión?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.stop_bot_cycle()
            if self.scheduler:
                self.scheduler.shutdown(wait=False)
            if self.executor:
                self.executor.shutdown(wait=True)
            
            self.close()
            login = LoginWindow()
            login.show()

    def closeEvent(self, event):
        """Maneja el evento de cierre."""
        reply = QMessageBox.question(
            self, 'Confirmar Cierre',
            "¿Estás seguro de que deseas cerrar la aplicación?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            stop_event.set()
            if self.bot_running:
                self.stop_bot_cycle()
            if self.scheduler:
                self.scheduler.shutdown(wait=False)
            if self.executor:
                self.executor.shutdown(wait=True)
            event.accept()
        else:
            event.ignore()

class UserManagementWidget(QWidget):
    """Widget moderno para gestión de usuarios."""
    def __init__(self, user_id, parent=None):
        super().__init__(parent)
        self.user_id = user_id
        self.init_ui()
        self.cargar_usuarios()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)
        
        title = QLabel("➕ Crear Nuevo Usuario")
        title.setStyleSheet("font-size: 20px; font-weight: 700; color: #212529; margin-bottom: 20px;")
        layout.addWidget(title)
        
        basic_group = QGroupBox("Información Básica")
        basic_layout = QGridLayout()
        
        basic_layout.addWidget(QLabel("Email:"), 0, 0)
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("usuario@example.com")
        basic_layout.addWidget(self.email_input, 0, 1)
        
        basic_layout.addWidget(QLabel("Contraseña:"), 1, 0)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("Contraseña del portal de citas")
        basic_layout.addWidget(self.password_input, 1, 1)
        
        basic_group.setLayout(basic_layout)
        layout.addWidget(basic_group)
        
        date_group = QGroupBox("Rango de Fechas")
        date_layout = QVBoxLayout()
        
        date_layout.addWidget(QLabel("Fecha Mínima:"))
        self.min_date_calendar = QCalendarWidget()
        self.min_date_calendar.setMaximumHeight(200)
        date_layout.addWidget(self.min_date_calendar)
        
        date_layout.addWidget(QLabel("Fecha Máxima:"))
        self.max_date_calendar = QCalendarWidget()
        self.max_date_calendar.setMaximumHeight(200)
        date_layout.addWidget(self.max_date_calendar)
        
        date_group.setLayout(date_layout)
        layout.addWidget(date_group)
        
        button_layout = QHBoxLayout()
        
        cancel_btn = ModernButton("❌ Cancelar", "secondary")
        cancel_btn.clicked.connect(self.reject)
        
        save_btn = ModernButton("💾 Guardar Usuario", "success")
        save_btn.clicked.connect(self.guardar_usuario)
        
        button_layout.addWidget(cancel_btn)
        button_layout.addStretch()
        button_layout.addWidget(save_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def guardar_usuario(self):
        """Guarda el nuevo usuario."""
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        
        if not email or not password:
            QMessageBox.warning(self, "Campos Requeridos", "Por favor completa email y contraseña.")
            return
        
        if "@" not in email:
            QMessageBox.warning(self, "Email Inválido", "Por favor ingresa un email válido.")
            return
        
        consulate = "Lima"
        status = "pending"
        min_date = self.min_date_calendar.selectedDate().toString("yyyy-MM-dd")
        max_date = self.max_date_calendar.selectedDate().toString("yyyy-MM-dd")
        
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
            cursor.execute(query, (
                self.user_id, email, password, consulate, 
                min_date, max_date, status, 
                "06:00", "19:00"
            ))
            
            conn.commit()
            conn.close()
            QMessageBox.information(self, "Éxito", "Usuario creado exitosamente.")
            self.accept()
            
        except mysql.connector.Error as e:
            logging.error(f"Error al guardar usuario: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo guardar el usuario: {e}")

class EditUserDialog(QDialog):
    """Diálogo moderno para editar usuarios."""
    def __init__(self, user_data, parent=None):
        super().__init__(parent)
        self.user_data = user_data
        self.setWindowTitle("Editar Usuario")
        self.setFixedSize(500, 650)
        self.setStyleSheet("""
            QDialog {
                background: white;
            }
            QGroupBox {
                font-weight: 600;
                border: 2px solid #dee2e6;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 10px 0 10px;
                background: white;
            }
        """)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)
        
        title = QLabel("✏️ Editar Usuario")
        title.setStyleSheet("font-size: 20px; font-weight: 700; color: #212529; margin-bottom: 20px;")
        layout.addWidget(title)
        
        basic_group = QGroupBox("Información Básica")
        basic_layout = QGridLayout()
        
        basic_layout.addWidget(QLabel("Email:"), 0, 0)
        self.email_input = QLineEdit()
        self.email_input.setText(self.user_data["email"])
        basic_layout.addWidget(self.email_input, 0, 1)
        
        basic_layout.addWidget(QLabel("Estado:"), 1, 0)
        self.status_combo = QComboBox()
        self.status_combo.addItems(["pending", "agendado", "authorized"])
        self.status_combo.setCurrentText(self.user_data["status"])
        basic_layout.addWidget(self.status_combo, 1, 1)
        
        basic_group.setLayout(basic_layout)
        layout.addWidget(basic_group)
        
        date_group = QGroupBox("Rango de Fechas")
        date_layout = QVBoxLayout()
        
        date_layout.addWidget(QLabel("Fecha Mínima:"))
        self.min_date_calendar = QCalendarWidget()
        self.min_date_calendar.setMaximumHeight(200)
        self.min_date_calendar.setSelectedDate(QDate.fromString(self.user_data["min_date"], "yyyy-MM-dd"))
        date_layout.addWidget(self.min_date_calendar)
        
        date_layout.addWidget(QLabel("Fecha Máxima:"))
        self.max_date_calendar = QCalendarWidget()
        self.max_date_calendar.setMaximumHeight(200)
        self.max_date_calendar.setSelectedDate(QDate.fromString(self.user_data["max_date"], "yyyy-MM-dd"))
        date_layout.addWidget(self.max_date_calendar)
        
        date_group.setLayout(date_layout)
        layout.addWidget(date_group)
        
        auth_group = QGroupBox("Autorización")
        auth_layout = QVBoxLayout()
        
        self.is_authorized_checkbox = QCheckBox("Usuario autorizado para acceder al sistema")
        self.is_authorized_checkbox.setChecked(self.user_data["is_authorized"])
        auth_layout.addWidget(self.is_authorized_checkbox)
        
        auth_group.setLayout(auth_layout)
        layout.addWidget(auth_group)
        
        button_layout = QHBoxLayout()
        
        cancel_btn = ModernButton("❌ Cancelar", "secondary")
        cancel_btn.clicked.connect(self.reject)
        
        save_btn = ModernButton("💾 Guardar Cambios", "success")
        save_btn.clicked.connect(self.guardar_cambios)
        
        button_layout.addWidget(cancel_btn)
        button_layout.addStretch()
        button_layout.addWidget(save_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def guardar_cambios(self):
        """Guarda los cambios del usuario."""
        email = self.email_input.text().strip()
        status = self.status_combo.currentText()
        min_date = self.min_date_calendar.selectedDate().toString("yyyy-MM-dd")
        max_date = self.max_date_calendar.selectedDate().toString("yyyy-MM-dd")
        is_authorized = self.is_authorized_checkbox.isChecked()
        
        if not email:
            QMessageBox.warning(self, "Campo Requerido", "Por favor completa el email.")
            return
        
        conn = conectar_db()
        if not conn:
            QMessageBox.critical(self, "Error", "No se pudo conectar a la base de datos.")
            return

        try:
            cursor = conn.cursor()
            
            query = """
                UPDATE user_appointments
                SET email = %s, min_consulate_date = %s, max_consulate_date = %s, status = %s
                WHERE id = %s
            """
            cursor.execute(query, (email, min_date, max_date, status, self.user_data["id"]))
            
            query_auth = """
                UPDATE users
                SET is_authorized = %s
                WHERE id = (SELECT user_id FROM user_appointments WHERE id = %s)
            """
            cursor.execute(query_auth, (is_authorized, self.user_data["id"]))
            
            conn.commit()
            conn.close()
            QMessageBox.information(self, "Éxito", "Usuario actualizado exitosamente.")
            self.accept()
            
        except mysql.connector.Error as e:
            logging.error(f"Error al actualizar usuario: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo actualizar el usuario: {e}")

if __name__ == "__main__":
    def exception_hook(exctype, value, tb):
        logging.error("Un error no manejado ocurrió:")
        logging.error("".join(traceback.format_exception(exctype, value, tb)))
        QMessageBox.critical(None, "Error Crítico", "Ocurrió un error inesperado. Consulta el log para más detalles.")
        sys.exit(1)

    sys.excepthook = exception_hook

    app = QApplication(sys.argv)
    
    app.setApplicationName("Visa Bot Manager")
    app.setApplicationVersion("1.0.0")
    
    app.setStyleSheet("""
        QApplication {
            font-family: 'Segoe UI', Arial, sans-serif;
        }
    """)
    
    login = LoginWindow()
    login.show()
    
    sys.exit(app.exec_())
        
        header_layout = QHBoxLayout()
        
        title = QLabel("Gestión de Usuarios")
        title.setStyleSheet("font-size: 24px; font-weight: 700; color: #212529;")
        header_layout.addWidget(title)
        
        header_layout.addStretch()
        
        add_btn = ModernButton("➕ Agregar Usuario", "success")
        add_btn.clicked.connect(self.abrir_crear_usuario)
        header_layout.addWidget(add_btn)
        
        layout.addLayout(header_layout)
        
        filter_frame = QFrame()
        filter_frame.setStyleSheet("""
            QFrame {
                background: #f8f9fa;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                padding: 15px;
            }
        """)
        
        filter_layout = QHBoxLayout(filter_frame)
        
        filter_label = QLabel("Filtrar por estado:")
        filter_label.setStyleSheet("font-weight: 600; color: #495057;")
        
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["Todos", "pending", "agendado", "authorized"])
        self.filter_combo.setFixedWidth(150)
        
        filter_btn = ModernButton("🔍 Filtrar", "secondary")
        filter_btn.clicked.connect(self.aplicar_filtro)
        
        refresh_btn = ModernButton("🔄 Actualizar", "secondary")
        refresh_btn.clicked.connect(self.cargar_usuarios)
        
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self.filter_combo)
        filter_layout.addWidget(filter_btn)
        filter_layout.addStretch()
        filter_layout.addWidget(refresh_btn)
        
        layout.addWidget(filter_frame)
        
        self.user_table = QTableWidget()
        self.user_table.setColumnCount(7)
        self.user_table.setHorizontalHeaderLabels([
            "ID", "Email", "Consulado", "Fecha Min", "Fecha Max", "Estado", "Autorizado"
        ])
        
        self.user_table.setStyleSheet("""
            QTableWidget {
                gridline-color: #dee2e6;
                background: white;
                alternate-background-color: #f8f9fa;
                border: 1px solid #dee2e6;
                border-radius: 8px;
                selection-background-color: #e3f2fd;
            }
            QHeaderView::section {
                background: #f8f9fa;
                padding: 12px 8px;
                border: none;
                border-bottom: 2px solid #007bff;
                font-weight: 600;
                color: #495057;
            }
        """)
        
        self.user_table.setAlternatingRowColors(True)
        self.user_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.user_table.horizontalHeader().setStretchLastSection(True)
        
        layout.addWidget(self.user_table)
        
        button_layout = QHBoxLayout()
        
        edit_btn = ModernButton("✏️ Editar", "primary")
        edit_btn.clicked.connect(self.abrir_editar_usuario)
        
        delete_btn = ModernButton("🗑️ Eliminar", "danger")
        delete_btn.clicked.connect(self.eliminar_usuario)
        
        authorize_btn = ModernButton("✅ Autorizar/Desautorizar", "secondary")
        authorize_btn.clicked.connect(self.autorizar_usuario)
        
        button_layout.addWidget(edit_btn)
        button_layout.addWidget(delete_btn)
        button_layout.addWidget(authorize_btn)
        button_layout.addStretch()
        
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def cargar_usuarios(self, status_filter=None):
        """Carga usuarios desde la base de datos."""
        try:
            if status_filter == "Todos" or status_filter is None:
                users = get_users_from_db(self.user_id)
            else:
                users = get_users_from_db(self.user_id, status_filter)
            
            self.user_table.setRowCount(len(users))
            
            for row_idx, user in enumerate(users):
                self.user_table.setItem(row_idx, 0, QTableWidgetItem(str(user["id"])))
                self.user_table.setItem(row_idx, 1, QTableWidgetItem(str(user["email"])))
                self.user_table.setItem(row_idx, 2, QTableWidgetItem(str(user["consulate"])))
                self.user_table.setItem(row_idx, 3, QTableWidgetItem(str(user["min_consulate_date"])))
                self.user_table.setItem(row_idx, 4, QTableWidgetItem(str(user["max_consulate_date"])))
                
                status_item = QTableWidgetItem(str(user["status"]))
                if user["status"] == "pending":
                    status_item.setBackground(QColor("#fff3cd"))
                elif user["status"] == "agendado":
                    status_item.setBackground(QColor("#d4edda"))
                self.user_table.setItem(row_idx, 5, status_item)
                
                autorizado = "✅ Sí" if user.get("is_authorized") else "❌ No"
                self.user_table.setItem(row_idx, 6, QTableWidgetItem(autorizado))
                
        except Exception as e:
            logging.error(f"Error al cargar usuarios: {e}")
            QMessageBox.critical(self, "Error", f"Error al cargar usuarios: {e}")

    def aplicar_filtro(self):
        """Aplica el filtro seleccionado."""
        status_filter = self.filter_combo.currentText()
        self.cargar_usuarios(status_filter)

    def abrir_crear_usuario(self):
        """Abre el diálogo para crear usuario."""
        dialog = CreateUserDialog(self.user_id)
        if dialog.exec_() == QDialog.Accepted:
            self.cargar_usuarios()

    def abrir_editar_usuario(self):
        """Abre el diálogo para editar usuario."""
        selected_row = self.user_table.currentRow()
        if selected_row == -1:
            QMessageBox.warning(self, "Selección Requerida", "Por favor selecciona un usuario para editar.")
            return

        user_id = self.user_table.item(selected_row, 0).text()
        email = self.user_table.item(selected_row, 1).text()
        consulate = self.user_table.item(selected_row, 2).text()
        min_date = self.user_table.item(selected_row, 3).text()
        max_date = self.user_table.item(selected_row, 4).text()
        status = self.user_table.item(selected_row, 5).text()
        is_authorized = "✅" in self.user_table.item(selected_row, 6).text()

        user_data = {
            "id": user_id,
            "email": email,
            "consulate": consulate,
            "min_date": min_date,
            "max_date": max_date,
            "status": status,
            "is_authorized": is_authorized
        }

        dialog = EditUserDialog(user_data)
        if dialog.exec_() == QDialog.Accepted:
            self.cargar_usuarios()

    def eliminar_usuario(self):
        """Elimina el usuario seleccionado."""
        selected_row = self.user_table.currentRow()
        if selected_row == -1:
            QMessageBox.warning(self, "Selección Requerida", "Por favor selecciona un usuario para eliminar.")
            return

        user_id = self.user_table.item(selected_row, 0).text()
        email = self.user_table.item(selected_row, 1).text()

        reply = QMessageBox.question(
            self, "Confirmar Eliminación",
            f"¿Estás seguro de eliminar al usuario {email}?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.Yes:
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
        """Autoriza o desautoriza el usuario seleccionado."""
        selected_row = self.user_table.currentRow()
        if selected_row == -1:
            QMessageBox.warning(self, "Selección Requerida", "Por favor selecciona un usuario.")
            return

        user_id = self.user_table.item(selected_row, 0).text()
        current_auth = "✅" in self.user_table.item(selected_row, 6).text()
        new_auth = not current_auth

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
            cursor.execute(query, (new_auth, user_id))
            conn.commit()
            conn.close()
            
            action = "autorizado" if new_auth else "desautorizado"
            QMessageBox.information(self, "Éxito", f"Usuario {action} correctamente.")
            self.cargar_usuarios()
            
        except mysql.connector.Error as e:
            logging.error(f"Error al actualizar autorización: {e}")
            QMessageBox.critical(self, "Error", f"No se pudo actualizar la autorización: {e}")

class ConfigurationWidget(QWidget):
    """Widget de configuración moderna."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)
        
        title = QLabel("⚙️ Configuración del Sistema")
        title.setStyleSheet("font-size: 24px; font-weight: 700; color: #212529; margin-bottom: 20px;")
        layout.addWidget(title)
        
        bot_group = QGroupBox("Configuración del Bot")
        bot_layout = QGridLayout()
        
        bot_layout.addWidget(QLabel("Intervalo de ejecución (segundos):"), 0, 0)
        self.interval_input = QLineEdit("12")
        self.interval_input.setFixedWidth(100)
        bot_layout.addWidget(self.interval_input, 0, 1)
        
        bot_layout.addWidget(QLabel("Timeout de conexión (segundos):"), 1, 0)
        self.timeout_input = QLineEdit("10")
        self.timeout_input.setFixedWidth(100)
        bot_layout.addWidget(self.timeout_input, 1, 1)
        
        bot_layout.addWidget(QLabel("Reintentos máximos:"), 2, 0)
        self.retries_input = QLineEdit("3")
        self.retries_input.setFixedWidth(100)
        bot_layout.addWidget(self.retries_input, 2, 1)
        
        bot_group.setLayout(bot_layout)
        layout.addWidget(bot_group)
        
        db_group = QGroupBox("Configuración de Base de Datos")
        db_layout = QGridLayout()
        
        test_btn = ModernButton("🔗 Probar Conexión", "primary")
        test_btn.clicked.connect(self.test_database_connection)
        db_layout.addWidget(test_btn, 0, 0)
        
        self.db_status_label = QLabel("Estado: No probado")
        db_layout.addWidget(self.db_status_label, 0, 1)
        
        db_group.setLayout(db_layout)
        layout.addWidget(db_group)
        
        log_group = QGroupBox("Configuración de Logs")
        log_layout = QVBoxLayout()
        
        level_layout = QHBoxLayout()
        level_layout.addWidget(QLabel("Nivel de log:"))
        
        self.log_level_combo = QComboBox()
        self.log_level_combo.addItems(["ERROR", "WARNING", "INFO", "DEBUG"])
        self.log_level_combo.setCurrentText("ERROR")
        level_layout.addWidget(self.log_level_combo)
        level_layout.addStretch()
        
        log_layout.addLayout(level_layout)
        
        log_btn_layout = QHBoxLayout()
        
        clear_log_btn = ModernButton("🧹 Limpiar Logs", "secondary")
        clear_log_btn.clicked.connect(self.clear_logs)
        
        export_log_btn = ModernButton("📤 Exportar Logs", "secondary")
        export_log_btn.clicked.connect(self.export_logs)
        
        log_btn_layout.addWidget(clear_log_btn)
        log_btn_layout.addWidget(export_log_btn)
        log_btn_layout.addStretch()
        
        log_layout.addLayout(log_btn_layout)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)
        
        system_group = QGroupBox("Información del Sistema")
        system_layout = QGridLayout()
        
        system_layout.addWidget(QLabel("Versión:"), 0, 0)
        system_layout.addWidget(QLabel("1.0.0"), 0, 1)
        
        system_layout.addWidget(QLabel("Python:"), 1, 0)
        system_layout.addWidget(QLabel(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"), 1, 1)
        
        system_layout.addWidget(QLabel("Device ID:"), 2, 0)
        device_id = obtener_device_id()[:16] + "..."
        system_layout.addWidget(QLabel(device_id), 2, 1)
        
        system_group.setLayout(system_layout)
        layout.addWidget(system_group)
        
        layout.addStretch()
        self.setLayout(layout)

    def test_database_connection(self):
        """Prueba la conexión a la base de datos."""
        try:
            conn = conectar_db()
            if conn:
                conn.close()
                self.db_status_label.setText("Estado: ✅ Conexión exitosa")
                self.db_status_label.setStyleSheet("color: #28a745; font-weight: 600;")
                QMessageBox.information(self, "Conexión Exitosa", "La conexión a la base de datos es correcta.")
            else:
                self.db_status_label.setText("Estado: ❌ Error de conexión")
                self.db_status_label.setStyleSheet("color: #dc3545; font-weight: 600;")
                QMessageBox.critical(self, "Error de Conexión", "No se pudo conectar a la base de datos.")
        except Exception as e:
            self.db_status_label.setText("Estado: ❌ Error de conexión")
            self.db_status_label.setStyleSheet("color: #dc3545; font-weight: 600;")
            QMessageBox.critical(self, "Error", f"Error al conectar: {e}")

    def clear_logs(self):
        """Limpia los archivos de log."""
        reply = QMessageBox.question(
            self, "Confirmar",
            "¿Estás seguro de que deseas limpiar todos los logs?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            try:
                with open("app.log", "w") as f:
                    f.write("")
                QMessageBox.information(self, "Éxito", "Logs limpiados correctamente.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"No se pudieron limpiar los logs: {e}")

    def export_logs(self):
        """Exporta los logs a un archivo."""
        filename, _ = QFileDialog.getSaveFileName(
            self, "Exportar Logs", f"visa_bot_logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            "Archivos de texto (*.txt)"
        )
        
        if filename:
            try:
                shutil.copy("app.log", filename)
                QMessageBox.information(self, "Éxito", f"Logs exportados a: {filename}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"No se pudieron exportar los logs: {e}")

class CreateUserDialog(QDialog):
    """Diálogo moderno para crear usuarios."""
    def __init__(self, user_id, parent=None):
        super().__init__(parent)
        self.user_id = user_id
        self.setWindowTitle("Crear Nuevo Usuario")
        self.setFixedSize(500, 650)
        self.setStyleSheet("""
            QDialog {
                background: white;
            }
            QGroupBox {
                font-weight: 600;
                border: 2px solid #dee2e6;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 10px 0 10px;
                background: white;
            }
        """)
        
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)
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
    QStackedWidget, QComboBox, QCheckBox, QFrame, QSplitter, QTabWidget, QGroupBox,
    QGridLayout, QProgressBar, QScrollArea, QSpacerItem, QSizePolicy, QToolButton, QMenu,
    QFileDialog
)
from PyQt5.QtCore import Qt, QDate, pyqtSignal, QObject, pyqtSlot, QTimer, QPropertyAnimation, QEasingCurve, QRect
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon, QPainter, QBrush, QLinearGradient

from apscheduler.schedulers.background import BackgroundScheduler
from concurrent.futures import ThreadPoolExecutor, wait

import time
import random
import pytz
import traceback
import shutil

# Configurar logger
logging.basicConfig(
    level=logging.ERROR,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
    ]
)

# Definir la zona horaria
timezone = pytz.timezone('America/Mexico_City')

# Evento global para detener los bots
stop_event = threading.Event()
CONSULADOS = ["Lima"]

# Funciones del bot (mantenidas iguales)
def random_sleep(min_seconds=0.05, max_seconds=0.15):
    if stop_event.is_set():
        raise Exception("Ejecución detenida por el cierre de la aplicación.")
    time.sleep(random.uniform(min_seconds, max_seconds))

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
    'host': 'bot-agend.cz4q84ygixlh.us-east-2.rds.amazonaws.com',
    'user': 'admin',
    'password': 'Cvpbdd..2022',
    'database': 'visa_bot_db'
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
    """Obtiene los usuarios de la tabla user_appointments."""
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

# Clase VisaAppointmentBot (mantenida igual)
class VisaAppointmentBot:
    """Clase principal para la automatización del agendamiento de citas."""
    def __init__(self, email, password, bot_mode="headless", country="pe"):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de iniciar el bot.")

        self.email = email
        self.password = password
        self.bot_mode = bot_mode
        self.country = country.lower()

        chrome_options = uc.ChromeOptions()
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument(
            "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36"
        )

        if bot_mode == "headless":
            chrome_options.add_argument("--disable-gpu")

        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("window-size=1920x1080")
        chrome_options.add_argument("--blink-settings=imagesEnabled=false")
        chrome_options.add_argument("--disk-cache-size=10485760")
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
        except Exception as e:
            logging.error(f"Error al inicializar el navegador: {e}")
            raise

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
        except Exception as e:
            logging.error(f"Error al configurar CDP: {e}")

        self.cita_confirmada = False

    def fill_field_with_retry(self, field, text, field_name, max_retries=3, delay=0.2):
        """Intenta llenar un campo de entrada con el texto proporcionado."""
        for attempt in range(1, max_retries + 1):
            try:
                field.click()
                time.sleep(delay)
                field.send_keys(Keys.CONTROL, 'a')
                field.send_keys(Keys.DELETE)
                time.sleep(delay)
                field.send_keys(text.strip())
                time.sleep(delay)
                
                typed_value = field.get_attribute('value')
                
                if typed_value.strip() == text.strip():
                    return True
            except Exception as e:
                logging.error(f"Error al llenar el campo '{field_name}' en el intento {attempt}: {e}")
            
            time.sleep(delay)
        
        logging.error(f"Falló al llenar el campo '{field_name}' después de {max_retries} intentos.")
        return False

    def iniciar_sesion(self):
        """Inicia sesión en el portal de citas."""
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de iniciar sesión.")

        try:
            url = 'https://ais.usvisa-info.com/es-pe/niv/users/sign_in'
            self.driver.get(url)

            email_field = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'user_email'))
            )

            if not self.fill_field_with_retry(email_field, self.email, "Correo Electrónico"):
                self.cerrar()
                raise Exception("Fallo al ingresar el correo electrónico.")

            password_field = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.ID, 'user_password'))
            )

            if not self.fill_field_with_retry(password_field, self.password, "Contraseña"):
                self.cerrar()
                raise Exception("Fallo al ingresar la contraseña.")

        except Exception as e:
            logging.error(f"Error durante el inicio de sesión: {e}")
            raise Exception("Error durante el inicio de sesión.")

        try:
            tc_checkbox = self.driver.find_element(By.ID, 'policy_confirmed')
            self.driver.execute_script("arguments[0].click();", tc_checkbox)
            random_sleep()
        except NoSuchElementException:
            pass

        try:
            login_button = self.driver.find_element(By.NAME, 'commit')
            self.driver.execute_script("arguments[0].click();", login_button)
        except NoSuchElementException as e:
            logging.error(f"No se encontró el botón de 'Iniciar sesión': {e}")
            self.cerrar()
            raise Exception("Botón de inicio de sesión no encontrado.")

        try:
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(
                    (By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]")
                )
            )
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
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de continuar información general.")
        try:
            continue_button = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[contains(@class, 'button primary small') and contains(text(), 'Continuar')]"))
            )
            self.driver.execute_script("arguments[0].click();", continue_button)
            random_sleep(0.05, 0.15)
        except (NoSuchElementException, TimeoutException) as e:
            logging.error(f"Error al continuar en la información general: {e}")
            raise Exception("No se pudo continuar en la información general.")

    def seleccionar_opcion_programar_o_reprogramar(self):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar opción programar o reprogramar.")
        random_sleep(0.05, 0.15)
        try:
            programar_cita_accordion = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='accordion-title' and contains(., 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].click();", programar_cita_accordion)
            random_sleep(0.05, 0.15)
            programar_cita_boton = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button small primary small-only-expanded' and contains(text(), 'Programe la cita')]"))
            )
            self.driver.execute_script("arguments[0].click();", programar_cita_boton)
            random_sleep(0.05, 0.15)
        except (NoSuchElementException, TimeoutException) as e:
            self.expandir_reprogramar_cita()
            try:
                self.click_boton_reprogramar()
            except NoSuchElementException as e:
                logging.error(f"No se encontró la opción 'Reprogramar cita': {e}")
        self.verificar_dialogo_intentos()
        self.verificar_y_continuar_citas_familiares()

    def verificar_dialogo_intentos(self):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de verificar diálogo de intentos.")
        try:
            checkbox = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.ID, 'confirmed_limit_message'))
            )
            self.driver.execute_script("arguments[0].click();", checkbox)
            random_sleep(0.05, 0.15)
            continue_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//input[@name='commit' and @value='Continue']"))
            )
            self.driver.execute_script("arguments[0].click();", continue_button)
            random_sleep(0.05, 0.15)
        except (TimeoutException, NoSuchElementException):
            pass

    def verificar_y_continuar_citas_familiares(self):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de verificar citas familiares.")
        random_sleep(0.05, 0.15)
        try:
            continuar_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//input[@name='commit' and @value='Continuar']"))
            )
            if continuar_button:
                self.driver.execute_script("arguments[0].click();", continuar_button)
                random_sleep(0.05, 0.15)
        except (TimeoutException, NoSuchElementException):
            pass

    def expandir_reprogramar_cita(self):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de expandir reprogramar cita.")
        random_sleep(0.05, 0.15)
        try:
            reprogramar_accordion = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//a[@class='accordion-title' and contains(., 'Reprogramar cita')]"))
            )
            self.driver.execute_script("arguments[0].click();", reprogramar_accordion)
        except TimeoutException as e:
            logging.error(f"No se pudo encontrar el acordeón de 'Reprogramar cita': {e}")

    def click_boton_reprogramar(self):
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
        except TimeoutException as e:
            logging.error(f"No se encontró el botón 'Reprogramar cita': {e}")
        except ElementClickInterceptedException as e:
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            random_sleep(0.05, 0.15)

    def seleccionar_consulado(self, consulado):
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
            random_sleep(0.05, 0.15)
            return True
        except TimeoutException as e:
            logging.error(f"No se encontró el dropdown del consulado dentro del tiempo esperado: {e}")
            return False
        except Exception as e:
            logging.error(f"Error al seleccionar el consulado: {e}")
            return False

    def seleccionar_fecha(self, calendario_id, min_fecha, max_fecha):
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
                try:
                    calendar_title_element = WebDriverWait(self.driver, 2).until(
                        EC.presence_of_element_located((By.CLASS_NAME, 'ui-datepicker-title'))
                    )
                    calendar_title = calendar_title_element.text
                    current_month_year = datetime.strptime(calendar_title, '%B %Y')
                except NoSuchElementException as e:
                    logging.error(f"No se pudo obtener el título del calendario: {e}")
                    return
                except ValueError as ve:
                    logging.error(f"Error al parsear el título del calendario: {ve}")
                    return
                if current_month_year.date() > max_fecha.replace(day=1):
                    return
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
                if fechas_validas:
                    fecha_optima, fecha_elemento = min(fechas_validas, key=lambda x: x[0])
                    self.driver.execute_script("arguments[0].click();", fecha_elemento)
                    return
                try:
                    next_button = self.driver.find_element(By.CLASS_NAME, "ui-datepicker-next")
                    siguiente_mes = current_month_year + timedelta(days=31)
                    if siguiente_mes.date() > max_fecha.replace(day=1):
                        return
                    self.driver.execute_script("arguments[0].click();", next_button)
                    random_sleep(0.1, 0.3)
                except NoSuchElementException as e:
                    logging.error(f"No se encontró el botón para avanzar al siguiente mes: {e}")
                    return
        except NoSuchElementException as e:
            logging.error(f"No se pudo encontrar el campo de fecha: {e}")
            return

    def seleccionar_hora(self, time_dropdown_id, min_hora, max_hora):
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
                        return True
            logging.error("No se encontraron horas dentro del rango especificado.")
            return False
        except TimeoutException as e:
            logging.error(f"No se encontró el dropdown de tiempo dentro del tiempo de espera: {e}")
            return False
        except Exception as e:
            logging.error(f"Error al seleccionar la hora: {e}")
            return False

    def seleccionar_cita(self, consulado, min_fecha, max_fecha, min_hora, max_hora):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de seleccionar cita.")
        self.seleccionar_consulado(consulado)
        self.seleccionar_fecha('appointments_consulate_appointment_date', min_fecha, max_fecha)
        self.seleccionar_hora('appointments_consulate_appointment_time', min_hora, max_hora)
        random_sleep(0.05, 0.15)
        try:
            reprogramar_button = self.driver.find_element(By.ID, 'appointments_submit')
            self.driver.execute_script("arguments[0].scrollIntoView(true);", reprogramar_button)
            self.driver.execute_script("arguments[0].click();", reprogramar_button)
            random_sleep(0.05, 0.15)
        except NoSuchElementException as e:
            logging.error(f"No se encontró el botón para programar/reprogramar la cita: {e}")
        except ElementClickInterceptedException as e:
            logging.error(f"Error al hacer clic en el botón de programar/reprogramar cita: {e}")
        try:
            confirmar_button = WebDriverWait(self.driver, 3, poll_frequency=0.1).until(
                EC.element_to_be_clickable((By.XPATH, "//a[@class='button alert' and text()='Confirmar']"))
            )
            self.driver.execute_script("arguments[0].click();", confirmar_button)
            random_sleep(0.05, 0.15)
            self.cita_confirmada = True
        except (TimeoutException, NoSuchElementException):
            self.cita_confirmada = False

    def verificar_confirmacion(self):
        if stop_event.is_set():
            raise Exception("Ejecución detenida antes de verificar confirmación.")
        random_sleep(0.05, 0.15)
        try:
            confirmation_message = WebDriverWait(self.driver, 5, poll_frequency=0.1).until(
                EC.presence_of_element_located((By.XPATH, "//div[contains(@class, 'confirmation')]"))
            )
            if confirmation_message:
                return True
        except (TimeoutException, NoSuchElementException):
            logging.error("No se pudo verificar la confirmación de la cita.")
            return False

    def cerrar(self):
        random_sleep(0.05, 0.15)
        self.driver.quit()

class LogHandler(QObject, logging.Handler):
    """LogHandler para redirigir mensajes de logging hacia señales de PyQt5."""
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
        self.timer.start(100)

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

def ejecutar_flujo_usuario(user, bot_mode="headless"):
    """Ejecuta el flujo completo para un usuario."""
    if stop_event.is_set():
        logging.error(f"Ejecución detenida. No se ejecutará el bot para el usuario {user['email']}.")
        return

    bot = None
    try:
        if 'password' not in user or not user['password']:
            logging.error(f"El usuario {user['email']} no tiene una contraseña válida.")
            return

        required_fields = [
            'consulate', 'min_consulate_time', 'max_consulate_time', 
            'min_consulate_date', 'max_consulate_date', 'country'
        ]
        missing_fields = [field for field in required_fields if field not in user or not user[field]]
        if missing_fields:
            logging.error(f"El usuario {user['email']} no tiene los campos necesarios: {', '.join(missing_fields)}.")
            return

        country = user['country'].lower()
        bot = VisaAppointmentBot(user['email'], user['password'], bot_mode, country)
        bot.iniciar_sesion()
        bot.continuar_informacion_general()
        bot.seleccionar_opcion_programar_o_reprogramar()

        min_hora = convertir_hora(user['min_consulate_time'])
        max_hora = convertir_hora(user['max_consulate_time'])
        min_fecha = user['min_consulate_date']
        max_fecha = user['max_consulate_date']

        if not min_hora or not max_hora:
            logging.error(f"Horas inválidas para el usuario: {user['email']}.")
            return

        bot.seleccionar_cita(
            user['consulate'], 
            min_fecha, 
            max_fecha, 
            min_hora, 
            max_hora
        )

        if bot.cita_confirmada:
            update_user_status(user['id'], 'agendado')

    except Exception as e:
        logging.error(f"Error procesando al usuario {user['email']}: {e}")
    finally:
        if bot:
            bot.cerrar()

# ESTILOS PROFESIONALES
MAIN_STYLE = """
QMainWindow {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, 
                               stop:0 #f8f9fa, stop:1 #e9ecef);
    color: #212529;
}

QWidget {
    font-family: 'Segoe UI', Arial, sans-serif;
}

QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #007bff, stop:1 #0056b3);
    color: white;
    border: none;
    padding: 12px 20px;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 600;
    min-height: 20px;
}

QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #0056b3, stop:1 #004085);
}

QPushButton:pressed {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #004085, stop:1 #002752);
}

QPushButton:disabled {
    background: #6c757d;
    color: #adb5bd;
}

QFrame#sidebar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                               stop:0 #343a40, stop:1 #495057);
    border-right: 3px solid #007bff;
    min-width: 280px;
    max-width: 280px;
}

QLineEdit {
    border: 2px solid #ced4da;
    border-radius: 6px;
    padding: 10px 12px;
    font-size: 14px;
    background: white;
    selection-background-color: #007bff;
}

QLineEdit:focus {
    border-color: #007bff;
    outline: none;
}

QComboBox {
    border: 2px solid #ced4da;
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 14px;
    background: white;
    min-height: 20px;
}

QComboBox:focus {
    border-color: #007bff;
}

QTableWidget {
    gridline-color: #dee2e6;
    background: white;
    alternate-background-color: #f8f9fa;
    border: 1px solid #dee2e6;
    border-radius: 8px;
}

QTableWidget::item {
    padding: 12px 8px;
    border-bottom: 1px solid #dee2e6;
}

QTableWidget::item:selected {
    background: #e3f2fd;
    color: #1976d2;
}

QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #f8f9fa, stop:1 #e9ecef);
    padding: 12px 8px;
    border: none;
    border-bottom: 2px solid #007bff;
    font-weight: 600;
    color: #495057;
}

QTextEdit {
    border: 2px solid #ced4da;
    border-radius: 8px;
    background: #000;
    color: #00ff00;
    font-family: 'Consolas', 'Monaco', monospace;
    font-size: 12px;
    padding: 10px;
}

QCheckBox {
    font-size: 14px;
    color: #495057;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 2px solid #ced4da;
    border-radius: 4px;
    background: white;
}

QCheckBox::indicator:checked {
    background: #007bff;
    border-color: #007bff;
}

QGroupBox {
    font-size: 16px;
    font-weight: 600;
    color: #495057;
    border: 2px solid #ced4da;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 15px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 15px;
    padding: 0 10px 0 10px;
    background: white;
}

QCalendarWidget {
    background: white;
    border: 2px solid #ced4da;
    border-radius: 8px;
}

QCalendarWidget QTableView {
    background: white;
    gridline-color: #e9ecef;
    selection-background-color: #007bff;
}
"""

LOGIN_STYLE = """
QMainWindow {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                               stop:0 #667eea, stop:1 #764ba2);
}

QWidget {
    font-family: 'Segoe UI', Arial, sans-serif;
}

QFrame#loginFrame {
    background: rgba(255, 255, 255, 0.95);
    border-radius: 15px;
    padding: 30px;
}

QLineEdit {
    border: 2px solid #ecf0f1;
    border-radius: 8px;
    padding: 15px;
    font-size: 16px;
    background: white;
    margin: 5px 0;
}

QLineEdit:focus {
    border-color: #667eea;
    outline: none;
}

QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #667eea, stop:1 #764ba2);
    color: white;
    border: none;
    padding: 15px;
    border-radius: 8px;
    font-size: 16px;
    font-weight: 600;
    margin-top: 20px;
}

QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                               stop:0 #5a67d8, stop:1 #6b46c1);
}
"""

class StatusIndicator(QWidget):
    """Widget indicador de estado visual."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.status = "inactive"
        self.setFixedSize(12, 12)
    
    def set_status(self, status):
        self.status = status
        self.update()
    
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        colors = {
            "inactive": QColor("#6c757d"),
            "active": QColor("#ffc107"),
            "success": QColor("#28a745"),
            "error": QColor("#dc3545")
        }
        
        painter.setBrush(QBrush(colors.get(self.status, colors["inactive"])))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, 12, 12)

class StatsCard(QFrame):
    """Tarjeta de estadísticas profesional."""
    def __init__(self, title, value, icon=None, color="#007bff", parent=None):
        super().__init__(parent)
        self.setFrameStyle(QFrame.Box)
        self.setStyleSheet(f"""
            QFrame {{
                background: white;
                border: 1px solid #e9ecef;
                border-radius: 12px;
                padding: 20px;
                margin: 5px;
            }}
            QFrame:hover {{
                border-color: {color};
                box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
            }}
        """)
        
        layout = QVBoxLayout()
        
        title_label = QLabel(title)
        title_label.setStyleSheet(f"""
            font-size: 14px;
            font-weight: 600;
            color: #6c757d;
            margin-bottom: 5px;
        """)
        
        value_label = QLabel(str(value))
        value_label.setStyleSheet(f"""
            font-size: 32px;
            font-weight: 700;
            color: {color};
            margin: 5px 0;
        """)
        
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addStretch()
        
        self.setLayout(layout)
        self.title_label = title_label
        self.value_label = value_label
    
    def update_value(self, value):
        self.value_label.setText(str(value))

class ModernButton(QPushButton):
    """Botón moderno con estilos específicos."""
    def __init__(self, text, button_type="primary", parent=None):
        super().__init__(text, parent)
        self.button_type = button_type
        self.setStyleSheet(self.get_style())
    
    def get_style(self):
        styles = {
            "primary": """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                               stop:0 #007bff, stop:1 #0056b3);
                    color: white;
                    border: none;
                    padding: 12px 24px;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                               stop:0 #0056b3, stop:1 #004085);
                }
            """,
            "success": """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                               stop:0 #28a745, stop:1 #1e7e34);
                    color: white;
                    border: none;
                    padding: 12px 24px;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                               stop:0 #1e7e34, stop:1 #155724);
                }
            """,
            "danger": """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                               stop:0 #dc3545, stop:1 #c82333);
                    color: white;
                    border: none;
                    padding: 12px 24px;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                               stop:0 #c82333, stop:1 #a02622);
                }
            """,
            "secondary": """
                QPushButton {
                    background: white;
                    color: #6c757d;
                    border: 2px solid #6c757d;
                    padding: 10px 22px;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background: #6c757d;
                    color: white;
                }
            """
        }
        return styles.get(self.button_type, styles["primary"])

class LoginWindow(QMainWindow):
    """Ventana de login moderna y profesional."""
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Visa Bot Manager - Iniciar Sesión")
        self.setFixedSize(450, 600)
        self.setStyleSheet(LOGIN_STYLE)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(50, 50, 50, 50)
        
        login_frame = QFrame()
        login_frame.setObjectName("loginFrame")
        
        frame_layout = QVBoxLayout(login_frame)
        frame_layout.setSpacing(20)
        
        title = QLabel("Visa Bot Manager")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("QLabel { font-size: 28px; font-weight: 700; color: #2c3e50; margin-bottom: 10px; }")
        
        subtitle = QLabel("Sistema de Gestión de Citas")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("QLabel { font-size: 16px; color: #7f8c8d; margin-bottom: 30px; }")
        
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Correo electrónico")
        
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Contraseña")
        self.password_input.setEchoMode(QLineEdit.Password)
        
        self.login_button = ModernButton("Iniciar Sesión", "primary")
        self.login_button.clicked.connect(self.verificar_credenciales)
        
        frame_layout.addWidget(title)
        frame_layout.addWidget(subtitle)
        frame_layout.addWidget(QLabel(""))
        frame_layout.addWidget(self.email_input)
        frame_layout.addWidget(self.password_input)
        frame_layout.addWidget(self.login_button)
        frame_layout.addStretch()
        
        main_layout.addWidget(login_frame)
        
        self.email_input.returnPressed.connect(self.verificar_credenciales)
        self.password_input.returnPressed.connect(self.verificar_credenciales)

    def verificar_credenciales(self):
        """Verifica las credenciales ingresadas por el usuario."""
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        
        if not email or not password:
            QMessageBox.warning(self, "Campos vacíos", "Por favor ingresa email y contraseña.")
            return
        
        conn = conectar_db()
        
        if not conn:
            QMessageBox.critical(self, "Error de Conexión", "No se pudo conectar a la base de datos.")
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
    """Clase para manejar señales referentes al bot."""
    bot_completed = pyqtSignal(str)
    bot_error = pyqtSignal(str)
    bot_warning = pyqtSignal(str)

class DashboardWidget(QWidget):
    """Dashboard principal con estadísticas."""
    def __init__(self, user_id, parent=None):
        super().__init__(parent)
        self.user_id = user_id
        self.init_ui()
        self.update_stats()
        
        self.stats_timer = QTimer()
        self.stats_timer.timeout.connect(self.update_stats)
        self.stats_timer.start(30000)
    
    def init_ui(self):
        layout = QVBoxLayout()
        
        title = QLabel("Panel de Control")
        title.setStyleSheet("font-size: 24px; font-weight: 700; color: #212529; margin: 20px 0;")
        layout.addWidget(title)
        
        stats_layout = QGridLayout()
        
        self.total_users_card = StatsCard("Total de Usuarios", "0", color="#007bff")
        self.pending_users_card = StatsCard("Usuarios Pendientes", "0", color="#ffc107")
        self.scheduled_users_card = StatsCard("Citas Agendadas", "0", color="#28a745")
        self.authorized_users_card = StatsCard("Usuarios Autorizados", "0", color="#17a2b8")
        
        stats_layout.addWidget(self.total_users_card, 0, 0)
        stats_layout.addWidget(self.pending_users_card, 0, 1)
        stats_layout.addWidget(self.scheduled_users_card, 1, 0)
        stats_layout.addWidget(self.authorized_users_card, 1, 1)
        
        layout.addLayout(stats_layout)
        
        system_group = QGroupBox("Estado del Sistema")
        system_layout = QVBoxLayout()
        
        status_layout = QHBoxLayout()
        
        self.db_status = StatusIndicator()
        db_label = QLabel("Base de Datos")
        status_layout.addWidget(self.db_status)
        status_layout.addWidget(db_label)
        status_layout.addStretch()
        
        self.bot_status = StatusIndicator()
        bot_label = QLabel("Bot Automático")
        status_layout.addWidget(self.bot_status)
        status_layout.addWidget(bot_label)
        status_layout.addStretch()
        
        system_layout.addLayout(status_layout)
        system_group.setLayout(system_layout)
        layout.addWidget(system_group)
        
        layout.addStretch()
        self.setLayout(layout)
    
    def update_stats(self):
        """Actualiza las estadísticas del dashboard."""
        try:
            users = get_users_from_db(self.user_id)
            
            total_users = len(users)
            pending_users = len([u for u in users if u.get('status') == 'pending'])
            scheduled_users = len([u for u in users if u.get('status') == 'agendado'])
            authorized_users = len([u for u in users if u.get('is_authorized')])
            
            self.total_users_card.update_value(total_users)
            self.pending_users_card.update_value(pending_users)
            self.scheduled_users_card.update_value(scheduled_users)
            self.authorized_users_card.update_value(authorized_users)
            
            conn = conectar_db()
            if conn:
                self.db_status.set_status("success")
                conn.close()
            else:
                self.db_status.set_status("error")
                
        except Exception as e:
            logging.error(f"Error actualizando estadísticas: {e}")

class MainApp(QMainWindow):
    """Aplicación principal moderna y profesional."""
    def __init__(self, user_id, email):
        super().__init__()
        self.setWindowTitle("Visa Bot Manager - Panel Principal")
        self.setGeometry(100, 100, 1400, 900)
        self.user_id = user_id
        self.email = email
        self.bot_mode = "headless"
        self.setStyleSheet(MAIN_STYLE)

        self.signal_handler = BotSignalHandler()
        self.signal_handler.bot_completed.connect(self.on_bot_completed)
        self.signal_handler.bot_error.connect(self.on_bot_error)
        self.signal_handler.bot_warning.connect(self.on_bot_warning)

        self.scheduler = BackgroundScheduler()
        self.scheduler.start()
        self.bot_running = False
        
        if not self.scheduler.get_job('bot_cycle'):
            self.scheduler.add_job(self.run_bot_all, 'interval', seconds=12, id='bot_cycle', replace_existing=True)

        self.scheduler_verification_timer = QTimer()
        self.scheduler_verification_timer.timeout.connect(self.verificar_scheduler)
        self.scheduler_verification_timer.start(60000)

        self.executor = ThreadPoolExecutor(max_workers=2)
        self.futures = []

        self.init_ui()

        self.log_handler = LogHandler()
        self.log_handler.log_message.connect(self.append_log)
        self.log_handler.log_warning.connect(self.show_warning)
        self.log_handler.log_error.connect(self.show_error)
        logging.getLogger().addHandler(self.log_handler)
        logging.getLogger().setLevel(logging.ERROR)

        self.futures_check_timer = QTimer()
        self.futures_check_timer.timeout.connect(self.check_futures)
        self.futures_check_timer.start(1000)

    def init_ui(self):
        """Inicializa la interfaz de usuario moderna."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        self.create_sidebar(main_layout)
        self.create_main_content(main_layout)
        self.create_log_panel(main_layout)
        self.create_status_bar()
        
        self.mostrar_dashboard()

    def create_sidebar(self, main_layout):
        """Crea el sidebar moderno."""
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(280)
        
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(20, 30, 20, 20)
        sidebar_layout.setSpacing(15)
        
        logo_label = QLabel("🤖 Visa Bot Manager")
        logo_label.setStyleSheet("""
            color: white;
            font-size: 20px;
            font-weight: 700;
            margin-bottom: 20px;
            padding: 10px;
            background: rgba(255, 255, 255, 0.1);
            border-radius: 8px;
        """)
        logo_label.setAlignment(Qt.AlignCenter)
        sidebar_layout.addWidget(logo_label)
        
        user_info = QLabel(f"👤 {self.email}")
        user_info.setStyleSheet("""
            color: #adb5bd;
            font-size: 12px;
            margin-bottom: 20px;
            padding: 5px;
        """)
        sidebar_layout.addWidget(user_info)
        
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setStyleSheet("background: rgba(255, 255, 255, 0.2); margin: 10px 0;")
        sidebar_layout.addWidget(separator)
        
        nav_buttons = [
            ("📊 Dashboard", self.mostrar_dashboard),
            ("👥 Gestión de Usuarios", self.mostrar_usuarios),
            ("🚀 Ejecutar Bot", self.run_bot_all),
            ("⚙️ Configuración", self.mostrar_configuracion),
        ]
        
        self.nav_buttons = {}
        for text, callback in nav_buttons:
            btn = self.create_nav_button(text, callback)
            sidebar_layout.addWidget(btn)
            self.nav_buttons[text] = btn
        
        sidebar_layout.addSpacing(20)
        
        bot_group = QLabel("Control del Bot")
        bot_group.setStyleSheet("QLabel { color: white; font-weight: 600; font-size: 14px; margin: 10px 0; }")
        sidebar_layout.addWidget(bot_group)
        
        self.auto_toggle_btn = self.create_nav_button("🔄 Ciclo Automático", self.toggle_bot, checkable=True)
        sidebar_layout.addWidget(self.auto_toggle_btn)
        
        mode_label = QLabel("Modo del Bot:")
        mode_label.setStyleSheet("color: #adb5bd; font-size: 12px; margin-top: 15px;")
        sidebar_layout.addWidget(mode_label)
        
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["🔍 Oculto (Headless)", "👁 Visible"])
        self.mode_combo.setStyleSheet("""
            QComboBox {
                background: rgba(255, 255, 255, 0.1);
                color: white;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 6px;
                padding: 8px;
                font-size: 12px;
            }
        """)
        self.mode_combo.currentTextChanged.connect(self.cambiar_modo_bot)
        sidebar_layout.addWidget(self.mode_combo)
        
        browser_label = QLabel("Navegadores Paralelos:")
        browser_label.setStyleSheet("color: #adb5bd; font-size: 12px; margin-top: 10px;")
        sidebar_layout.addWidget(browser_label)
        
        self.browser_combo = QComboBox()
        self.browser_combo.addItems(["1", "2", "3", "4"])
        self.browser_combo.setCurrentText("2")
        self.browser_combo.setStyleSheet("""
            QComboBox {
                background: rgba(255, 255, 255, 0.1);
                color: white;
                border: 1px solid rgba(255, 255, 255, 0.3);
                border-radius: 6px;
                padding: 8px;
                font-size: 12px;
            }
        """)
        self.browser_combo.currentTextChanged.connect(self.actualizar_browser_count)
        sidebar_layout.addWidget(self.browser_combo)
        
        sidebar_layout.addStretch()
        
        logout_btn = self.create_nav_button("🚪 Cerrar Sesión", self.cerrar_sesion, button_type="danger")
        sidebar_layout.addWidget(logout_btn)
        
        main_layout.addWidget(sidebar)

    def create_nav_button(self, text, callback, checkable=False, button_type="nav"):
        """Crea un botón de navegación estilizado."""
        btn = QPushButton(text)
        btn.setCheckable(checkable)
        btn.clicked.connect(callback)
        
        if button_type == "nav":
            btn.setStyleSheet("""
                QPushButton {
                    text-align: left;
                    padding: 12px 15px;
                    border: none;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: 500;
                    color: #adb5bd;
                    background: transparent;
                }
                QPushButton:hover {
                    background: rgba(255, 255, 255, 0.1);
                    color: white;
                }
                QPushButton:checked {
                    background: #007bff;
                    color: white;
                }
                QPushButton:pressed {
                    background: rgba(255, 255, 255, 0.2);
                }
            """)
        elif button_type == "danger":
            btn.setStyleSheet("""
                QPushButton {
                    text-align: center;
                    padding: 10px 15px;
                    border: none;
                    border-radius: 8px;
                    font-size: 14px;
                    font-weight: 600;
                    color: white;
                    background: #dc3545;
                }
                QPushButton:hover {
                    background: #c82333;
                }
            """)
        
        return btn

    def create_main_content(self, main_layout):
        """Crea el área de contenido principal."""
        self.content_area = QStackedWidget()
        self.content_area.setStyleSheet("""
            QStackedWidget {
                background: white;
                border-radius: 12px;
                margin: 10px;
            }
        """)
        main_layout.addWidget(self.content_area, 2)

    def create_log_panel(self, main_layout):
        """Crea el panel de logs moderno."""
        log_frame = QFrame()
        log_frame.setFixedWidth(350)
        log_frame.setStyleSheet("""
            QFrame {
                background: white;
                border-radius: 12px;
                margin: 10px 10px 10px 0;
            }
        """)
        
        log_layout = QVBoxLayout(log_frame)
        log_layout.setContentsMargins(15, 15, 15, 15)
        
        log_title = QLabel("📋 Registro de Actividad")
        log_title.setStyleSheet("""
            font-size: 16px;
            font-weight: 600;
            color: #495057;
            margin-bottom: 10px;
        """)
        log_layout.addWidget(log_title)
        
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setStyleSheet("""
            QTextEdit {
                background: #1a1a1a;
                color: #00ff00;
                border: 1px solid #343a40;
                border-radius: 8px;
                font-family: 'Cons