@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"
title AIGC 头像平台 - 一键启动

echo ============================================
echo   AIGC 头像平台 - 一键启动
echo ============================================
echo.

:: 读取 ComfyUI 地址（ComfyUI地址.txt 第一行有效内容，默认 127.0.0.1:8000）
set "COMFYUI_ADDRESS=127.0.0.1:8000"
if exist "ComfyUI地址.txt" (
    for /f "usebackq eol=# delims=" %%a in ("ComfyUI地址.txt") do (
        set "ADDR=%%a"
        if not "!ADDR!"=="" (
            set "COMFYUI_ADDRESS=!ADDR!"
            goto :got_addr
        )
    )
)
:got_addr
:: 解析端口用于 netstat 检测
for /f "tokens=2 delims=:" %%p in ("%COMFYUI_ADDRESS%") do set "COMFYUI_PORT=%%p"
if not defined COMFYUI_PORT set "COMFYUI_PORT=8000"
set "COMFYUI_PORT=%COMFYUI_PORT: =%"
echo [配置] ComfyUI 地址: %COMFYUI_ADDRESS%
echo.

:: 检查 ComfyUI 端口是否已在监听
netstat -ano 2>nul | findstr ":%COMFYUI_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] %COMFYUI_PORT% 端口已有程序在监听，视为 ComfyUI 已运行。
    goto start_backend
)

:: 从配置文件读取路径：取第一个不以 # 开头且非空的行
set "COMFYUI_PATH="
if exist "ComfyUI路径.txt" (
    for /f "usebackq eol=# delims=" %%a in ("ComfyUI路径.txt") do (
        set "LINE=%%a"
        if not "!LINE!"=="" (
            set "COMFYUI_PATH=!LINE!"
            goto :got_path
        )
    )
)
:got_path

if not defined COMFYUI_PATH (
    echo [提示] 未找到 ComfyUI 路径。请编辑「ComfyUI路径.txt」，在最后一行填写 ComfyUI 根目录并保存。
    if not exist "ComfyUI路径.txt" (
        echo # ComfyUI 根目录，必须含有 main.py > "ComfyUI路径.txt"
        echo # 例如 C:\comfy\ComfyUI，不要填 resources\ComfyUI 子目录 >> "ComfyUI路径.txt"
        echo C:\comfy\ComfyUI >> "ComfyUI路径.txt"
        echo 已生成 ComfyUI路径.txt，请修改最后一行的路径后重试。
    )
    goto start_backend
)

:: 若当前路径无 main.py，尝试上一级目录
if not exist "%COMFYUI_PATH%\main.py" (
    set "PARENT_OK="
    for %%P in ("%COMFYUI_PATH%\..") do (
        if exist "%%~fP\main.py" (
            set "COMFYUI_PATH=%%~fP"
            set "PARENT_OK=1"
            echo [自动] 已改用上一级目录: %%~fP
        )
    )
    if not defined PARENT_OK (
        echo [错误] 该目录及上一级均无 main.py: %COMFYUI_PATH%
        echo        请将 ComfyUI路径.txt 改为含 main.py 的 ComfyUI 根目录。
        pause
        exit /b 1
    )
)

echo [启动] 正在新窗口启动 ComfyUI: %COMFYUI_PATH%
set "LAUNCHER=%~dp0启动ComfyUI_内部.bat"
if not exist "%LAUNCHER%" (
    echo [错误] 未找到 启动ComfyUI_内部.bat
    pause
    exit /b 1
)
start "ComfyUI" cmd /k "call ""%LAUNCHER%"" ""%COMFYUI_PATH%"""

:: 轮询等待 ComfyUI 就绪，最多约 45 秒
echo [等待] 等待 ComfyUI 就绪（%COMFYUI_ADDRESS%）...
set /a WAIT_COUNT=0
:wait_loop
ping -n 4 127.0.0.1 >nul 2>&1
netstat -ano 2>nul | findstr ":%COMFYUI_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] ComfyUI 已就绪。
    goto start_backend
)
set /a WAIT_COUNT+=1
if %WAIT_COUNT% geq 15 (
    echo [注意] 超时未检测到 %COMFYUI_PORT% 端口。请查看 ComfyUI 窗口是否有报错，路径应为含 main.py 的根目录。
    goto start_backend
)
goto wait_loop

:start_backend
echo.
echo [启动] 正在启动本平台后端（将连接 ComfyUI %COMFYUI_ADDRESS%）...
echo.
set "COMFYUI_ADDRESS=%COMFYUI_ADDRESS%"
python backend\main.py
if errorlevel 1 (
    echo.
    echo 若提示找不到 python，请用完整路径运行，例如: H:\python\python.exe backend\main.py
    pause
)
