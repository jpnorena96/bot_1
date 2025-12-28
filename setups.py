from cx_Freeze import setup, Executable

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
    "include_files": ["app.log", "ip.py", "chromedriver.exe"],
    "optimize": 2,
    "build_exe": "VisaBotApp_Portable",  # Nombre de la carpeta de salida
}

base = "Win32GUI"

setup(
    name="VisaBotApp",
    version="1.0.0",
    description="Aplicación portable para manejo de bots de visas",
    options={"build_exe": build_exe_options},
    executables=[
        Executable(
            script="revisando.py",
            base=base,
            target_name="VisaBotApp.exe"
        )
    ]
)