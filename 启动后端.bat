@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"
:: 读取 ComfyUI 地址
set "COMFYUI_ADDRESS=127.0.0.1:8188"
if exist "ComfyUI地址.txt" (
    for /f "usebackq eol=# delims=" %%a in ("ComfyUI地址.txt") do (
        set "ADDR=%%a"
        if not "!ADDR!"=="" (
            set "COMFYUI_ADDRESS=!ADDR!"
            goto :run_backend
        )
    )
)
:run_backend
echo 正在启动 AIGC 头像平台后端 ...
echo 将连接 ComfyUI: %COMFYUI_ADDRESS%
echo 本平台使用端口 8188；ComfyUI 保持 8000，在 ComfyUI地址.txt 中为 127.0.0.1:8000。
echo.
set "COMFYUI_ADDRESS=%COMFYUI_ADDRESS%"
python backend\main.py
if errorlevel 1 (
    echo.
    echo 若提示找不到 python，请用完整路径，例如： H:\python\python.exe backend\main.py
    pause
)
