@echo off
rem Обёртка фильтра Fore для Doxygen: Doxygen вызывает «команда <файл>».
rem Нужна, чтобы путь к скрипту с пробелами не ломал командную строку.
python "%~dp0doxyfore.py" %*
