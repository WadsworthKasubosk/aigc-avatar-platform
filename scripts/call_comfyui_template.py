# -*- coding: utf-8 -*-
"""
ComfyUI 通用调用模板 - 与本项目配置一致。
用法：先启动 ComfyUI（默认 127.0.0.1:8188），再在本项目根目录运行：
  python scripts/call_comfyui_template.py
端口或地址不同时设置环境变量：COMFYUI_ADDRESS=127.0.0.1:8188
"""
import os
import sys
import time
import json
import requests
from pathlib import Path

# 项目根目录（本脚本在 scripts/ 下）
BASE_DIR = Path(__file__).resolve().parent.parent

# -------------------------- 配置项（与 backend 一致）--------------------------
COMFYUI_API_URL = os.environ.get("COMFYUI_ADDRESS", "127.0.0.1:8000")
if not COMFYUI_API_URL.startswith("http"):
    COMFYUI_API_URL = "http://127.0.0.1:8000"

WORKFLOW_PATH = BASE_DIR / "workflows" / "canny_workflow.json"
OUTPUT_DIR = BASE_DIR / "static" / "generated"
# -----------------------------------------------------------

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def check_connection():
    """检查 ComfyUI 是否可连接"""
    for path in ("/system_stats", "/queue", "/"):
        try:
            r = requests.get(f"{COMFYUI_API_URL}{path}", timeout=5)
            if r.status_code == 200:
                return True
        except Exception:
            continue
    return False


def load_workflow(workflow_path):
    """加载工作流 JSON 文件"""
    with open(workflow_path, "r", encoding="utf-8") as f:
        return json.load(f)


def update_workflow_params(workflow, prompt="", negative_prompt="", width=512, height=512, input_image_name=None):
    """
    按工作流节点 _meta.title 更新参数（与 backend/main.py 逻辑一致）。
    若提供 input_image_name，会写入 Load Image 节点（需先通过 /upload/image 上传）。
    """
    for node_id, node_data in workflow.items():
        if not isinstance(node_data, dict):
            continue
        meta = node_data.get("_meta") or {}
        title = meta.get("title", "")
        inputs = node_data.get("inputs", {})

        if title == "CLIP Text Encode (Prompt)" and "text" in inputs:
            inputs["text"] = prompt or inputs.get("text", "")
        elif title == "CLIP Text Encode (Negative)" and "text" in inputs:
            inputs["text"] = negative_prompt or inputs.get("text", "")
        elif title == "Empty Latent Image":
            inputs["width"] = width
            inputs["height"] = height
        elif title == "Load Image" and input_image_name is not None:
            inputs["image"] = input_image_name
    return workflow


def submit_prompt(workflow):
    """提交工作流到 ComfyUI（标准端点为 /prompt，与 backend 一致）"""
    payload = {
        "prompt": workflow,
        "client_id": f"python_api_{int(time.time())}",
    }
    # 标准 ComfyUI 为 /prompt；部分变体为 /queue/prompt，先试 /prompt
    for endpoint in ("/prompt", "/queue/prompt"):
        try:
            response = requests.post(
                f"{COMFYUI_API_URL}{endpoint}",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=60,
            )
            if response.status_code == 200:
                return response.json()["prompt_id"]
            if response.status_code != 404:
                response.raise_for_status()
        except requests.exceptions.RequestException:
            continue
    raise RuntimeError("ComfyUI 未响应 /prompt 或 /queue/prompt")


def get_generation_result(prompt_id, timeout=120):
    """轮询 /history 获取生成结果"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            response = requests.get(f"{COMFYUI_API_URL}/history/{prompt_id}", timeout=10)
            response.raise_for_status()
            history = response.json()
            if prompt_id in history and history[prompt_id].get("outputs"):
                return history[prompt_id]["outputs"]
        except Exception:
            pass
        time.sleep(1)
    raise TimeoutError("等待生成超时")


def download_image(image_filename, subfolder, folder_type):
    """从 ComfyUI /view 下载图片并保存到 OUTPUT_DIR"""
    params = {"filename": image_filename, "subfolder": subfolder, "type": folder_type}
    response = requests.get(f"{COMFYUI_API_URL}/view", params=params, stream=True, timeout=60)
    response.raise_for_status()
    save_path = OUTPUT_DIR / image_filename
    with open(save_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)
    print(f"图片已保存: {save_path}")
    return save_path


# 本工作流中 Save Image 节点 ID（与 backend 一致）
OUTPUT_NODE_ID = "9"


if __name__ == "__main__":
    try:
        if not check_connection():
            print(f"无法连接 ComfyUI: {COMFYUI_API_URL}")
            print()
            print("原因：本机 8188 端口未有 ComfyUI 在运行。")
            print("请按下面任选一种方式先启动 ComfyUI，再重新运行本脚本：")
            print("  1. 双击运行本项目根目录下的「一键启动.bat」（会先启 ComfyUI 再启后端）")
            print("  2. 或先运行「仅启动ComfyUI.bat」，等 ComfyUI 窗口出现后，再运行本脚本")
            print("若 ComfyUI 使用其他端口，请先设置：set COMFYUI_ADDRESS=127.0.0.1:端口")
            sys.exit(1)
        print(f"已连接 ComfyUI: {COMFYUI_API_URL}")

        if not WORKFLOW_PATH.exists():
            print(f"工作流文件不存在: {WORKFLOW_PATH}")
            sys.exit(1)

        workflow = load_workflow(WORKFLOW_PATH)
        workflow = update_workflow_params(
            workflow,
            prompt="一只可爱的柯基，草地，阳光，卡通风格",
            negative_prompt="模糊，低分辨率，变形",
            width=512,
            height=512,
        )

        prompt_id = submit_prompt(workflow)
        print(f"已提交，任务 ID: {prompt_id}")

        print("生成中，请稍候...")
        outputs = get_generation_result(prompt_id)

        for node_output in outputs.values():
            if "images" in node_output:
                for img in node_output["images"]:
                    download_image(img["filename"], img.get("subfolder", ""), img.get("type", "output"))

        print("生成完成。")
    except Exception as e:
        print(f"调用失败: {e}")
        sys.exit(1)
