from cx_Freeze import setup, Executable

# Configuración de las opciones de compilación
build_exe_options = {
    "packages": [
        "sys", "threading", "logging", "uuid", "hashlib", "datetime", "time", "random", "pytz",
        "mysql.connector", "selenium", "selenium.webdriver.common.by", "selenium.webdriver.support.ui",
        "selenium.webdriver.support.expected_conditions", "selenium.webdriver.edge.service",
        "selenium.webdriver.edge.options", "webdriver_manager.microsoft",
        "apscheduler.schedulers.background", "concurrent.futures", 
        "PyQt5", "PyQt5.QtWidgets", "PyQt5.QtCore", "PyQt5.QtGui", "undetected_chromedriver"
    ],
    "includes": [
        "selenium.common.exceptions", "apscheduler.triggers.interval", 
        "apscheduler.triggers.date", "apscheduler.triggers.cron",
    ],
    "excludes": ["tkinter", "unittest", "PyQt5.QtQml", "PyQt5.QtQuick"],
    "include_files": ["app.log", "ip.py", "chromedriver.exe"],  # Archivos adicionales necesarios
    "optimize": 2,  # Optimizar el ejecutable
}

# Configuración específica para MSI
bdist_msi_options = {
    "upgrade_code": "{12345678-1234-5678-9ABC-123456789012}",  # Genera un GUID único
    "add_to_path": False,
    "initial_target_dir": r"[ProgramFilesFolder]\VisaBotApp",
    "install_icon": None,  # Opcional: path a un ícono .ico
    "summary_data": {
        "author": "Tu Nombre",
        "comments": "Aplicación automatizada para manejo de bots de visas",
        "keywords": "visa, bot, automation"
    }
}

# Configuración para ocultar la consola en Windows
base = "Win32GUI"
executables = [ 
    Executable(
        script="revisando.py",
        base=base,
        target_name="VisaBotApp.exe",
        icon=None
    )
]

# Configuración del setup
setup(
    name="VisaBotApp",
    version="1.0",
    description="Aplicación automatizada para manejo de bots de visas.",
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options
    },
    executables=executables
)