@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"
:: 读取 ComfyUI 地址（与 一键启动/启动后端 一致）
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
for /f "tokens=2 delims=:" %%p in ("%COMFYUI_ADDRESS%") do set "COMFYUI_PORT=%%p"
if not defined COMFYUI_PORT set "COMFYUI_PORT=8000"
set "COMFYUI_PORT=%COMFYUI_PORT: =%"
echo 正在检测 ComfyUI 是否在 %COMFYUI_PORT% 端口运行（%COMFYUI_ADDRESS%）...
netstat -ano 2>nul | findstr ":%COMFYUI_PORT% " | findstr "LISTENING" >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo [提示] 未检测到 %COMFYUI_PORT% 端口有程序在监听，ComfyUI 可能未启动。
    echo 请先启动 ComfyUI（或在 ComfyUI 设置中确认端口为 %COMFYUI_PORT%），
    echo 再重新运行本脚本进行连接测试与生成。
    echo.
    pause
    exit /b 1
)
echo [OK] 检测到 %COMFYUI_PORT% 端口已监听，开始运行调用脚本...
echo.
set "COMFYUI_ADDRESS=%COMFYUI_ADDRESS%"
python scripts\call_comfyui_template.py
if errorlevel 1 pause
