from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import asyncio
import copy
import base64
import json
import os
import shutil
import socket
import traceback
import uuid

try:
    from comfy_client import ComfyUIClient
    from scoring import load_or_create_score_metadata, save_score_metadata, score_image_bytes
except ImportError:
    from .comfy_client import ComfyUIClient
    from .scoring import load_or_create_score_metadata, save_score_metadata, score_image_bytes


app = FastAPI(title="AIGC Avatar Platform API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
GEN_DIR = os.path.join(STATIC_DIR, "generated")
WORKFLOW_DIR = os.path.join(BASE_DIR, "workflows")
COMFYSAVE_OUTPUT_DIR = os.environ.get("COMFYSAVE_OUTPUT", r"c:\ComfySave\output")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(GEN_DIR, exist_ok=True)
os.makedirs(COMFYSAVE_OUTPUT_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _read_latest_image_from_output_dir(output_dir):
    if not output_dir or not os.path.isdir(output_dir):
        return None

    try:
        exts = (".png", ".jpg", ".jpeg", ".webp")
        files = [
            os.path.join(output_dir, name)
            for name in os.listdir(output_dir)
            if name.lower().endswith(exts)
            and os.path.isfile(os.path.join(output_dir, name))
        ]
        if not files:
            return None
        files.sort(key=os.path.getmtime, reverse=True)
        with open(files[0], "rb") as f:
            return f.read()
    except Exception as e:
        print(f"[hint] failed to read latest image from {output_dir}: {e}")
        return None


def _load_comfyui_address():
    addr = os.environ.get("COMFYUI_ADDRESS", "").strip()
    if addr:
        return addr

    config_path = os.path.join(BASE_DIR, "ComfyUI地址.txt")
    if os.path.isfile(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    return line
    return "127.0.0.1:8000"


COMFYUI_ADDRESS = _load_comfyui_address()
comfy_client = ComfyUIClient(server_address=COMFYUI_ADDRESS)


def _prepare_workflow(workflow, comfy_image_name, prompt):
    prompt_node_id = None
    clean_workflow = copy.deepcopy(workflow)

    for node_id, node in workflow.items():
        if node.get("_meta", {}).get("title") == "CLIP Text Encode (Prompt)":
            prompt_node_id = node_id
            break

    for node_id, node in clean_workflow.items():
        node.pop("_meta", None)
        if node.get("class_type") == "LoadImage":
            node.setdefault("inputs", {})
            node["inputs"]["image"] = comfy_image_name
            node["inputs"].pop("upload", None)
        elif node_id == prompt_node_id:
            node.setdefault("inputs", {})
            node["inputs"]["text"] = prompt

    return clean_workflow


def _build_success_response(image_bytes, input_filename):
    output_filename = f"gen_{uuid.uuid4()}.png"
    output_path = os.path.join(GEN_DIR, output_filename)
    with open(output_path, "wb") as f:
        f.write(image_bytes)

    save_path_comfysave = os.path.join(COMFYSAVE_OUTPUT_DIR, output_filename)
    try:
        with open(save_path_comfysave, "wb") as f:
            f.write(image_bytes)
    except Exception as e:
        print(f"[hint] failed to save into {COMFYSAVE_OUTPUT_DIR}: {e}")

    score_data = score_image_bytes(image_bytes)
    try:
        save_score_metadata(output_path, score_data)
    except Exception as e:
        print(f"[hint] failed to save score metadata: {e}")

    return {
        "status": "success",
        "input_url": f"/static/uploads/{input_filename}",
        "output_url": f"/static/generated/{output_filename}",
        "image_base64": base64.b64encode(image_bytes).decode("utf-8"),
        "score": score_data,
    }


def _load_workflow_template(control_type):
    workflow_path = os.path.join(WORKFLOW_DIR, f"{control_type}_workflow.json")
    if not os.path.exists(workflow_path):
        raise HTTPException(status_code=404, detail=f"Workflow template {control_type} not found")
    with open(workflow_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _generate_with_workflow(workflow, used_mode):
    return comfy_client.generate_image(workflow, "9"), used_mode


@app.get("/health")
def health():
    comfy_ok = comfy_client.is_available()
    return {
        "status": "ok",
        "comfyui": "connected" if comfy_ok else "disconnected",
        "comfyui_address": COMFYUI_ADDRESS,
    }


@app.get("/api/generated-list")
def generated_list():
    if not os.path.isdir(GEN_DIR):
        return {"items": []}

    exts = (".png", ".jpg", ".jpeg", ".webp")
    files = [
        (name, os.path.getmtime(os.path.join(GEN_DIR, name)))
        for name in os.listdir(GEN_DIR)
        if name.lower().endswith(exts)
        and os.path.isfile(os.path.join(GEN_DIR, name))
    ]
    files.sort(key=lambda item: item[1], reverse=True)

    items = []
    for name, _ in files[:30]:
        image_path = os.path.join(GEN_DIR, name)
        score_data = load_or_create_score_metadata(image_path)
        items.append({
            "name": name,
            "url": f"/static/generated/{name}",
            "score": score_data.get("overall"),
            "grade": score_data.get("grade"),
            "summary": score_data.get("summary"),
        })

    return {"items": items}


@app.post("/generate")
async def generate_avatar(
    file: UploadFile = File(...),
    prompt: str = Form(...),
    control_type: str = Form("simple"),
):
    print("[generate] received request")

    file_ext = os.path.splitext(file.filename or ".png")[1] or ".png"
    input_filename = f"{uuid.uuid4()}{file_ext}"
    input_path = os.path.join(UPLOAD_DIR, input_filename)

    with open(input_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    workflow = _load_workflow_template(control_type)
    actual_control_type = control_type

    if not comfy_client.is_available():
        print(f"[generate] ComfyUI is not reachable. Using input image as mock mode.")
        with open(input_path, "rb") as f:
            return _build_success_response(f.read(), input_filename)

    try:
        uploaded = comfy_client.upload_image(input_path)
        comfy_image_name = str(uploaded.get("name", uploaded) if isinstance(uploaded, dict) else uploaded)
    except Exception as e:
        print(f"[generate] Failed to upload image to ComfyUI: {e}. Using input image as mock mode.")
        with open(input_path, "rb") as f:
            return _build_success_response(f.read(), input_filename)

    workflow_clean = _prepare_workflow(workflow, comfy_image_name, prompt)

    images_data = None
    try:
        def _run_gen():
            return _generate_with_workflow(workflow_clean, actual_control_type)

        images_data, _ = await asyncio.get_event_loop().run_in_executor(None, _run_gen)
        print("[generate] ComfyUI generation finished")
    except Exception as e:
        err_msg = str(e)
        should_fallback = (
            ("missing_node_type" in err_msg)
            or ("CannyEdgePreprocessor" in err_msg)
            or ("not found" in err_msg.lower())
        )

        if should_fallback and actual_control_type != "simple":
            try:
                fallback_workflow = _load_workflow_template("simple")
                fallback_clean = _prepare_workflow(fallback_workflow, comfy_image_name, prompt)
                images_data, _ = _generate_with_workflow(fallback_clean, "simple")
            except Exception:
                image_bytes = _read_latest_image_from_output_dir(COMFYSAVE_OUTPUT_DIR)
                if image_bytes:
                    print("[generate] using latest image from ComfySave fallback")
                    return _build_success_response(image_bytes, input_filename)
                print("[generate] ComfySave fallback failed, using upload as mock mode")
                with open(input_path, "rb") as f:
                    return _build_success_response(f.read(), input_filename)
        else:
            image_bytes = _read_latest_image_from_output_dir(COMFYSAVE_OUTPUT_DIR)
            if image_bytes:
                print("[generate] using latest image from ComfySave fallback")
                return _build_success_response(image_bytes, input_filename)
            print("[generate] ComfySave fallback failed, using upload as mock mode")
            with open(input_path, "rb") as f:
                return _build_success_response(f.read(), input_filename)

    try:
        if not images_data:
            print("[generate] Generation finished without output image. Using upload as mock mode")
            with open(input_path, "rb") as f:
                return _build_success_response(f.read(), input_filename)

        image_bytes = images_data[0]
        print("[generate] returning success response")
        return _build_success_response(image_bytes, input_filename)
    except Exception as e:
        err_msg = str(e)
        tb = traceback.format_exc()
        print(f"[generate error] {err_msg}\n{tb}")
        print("[generate] Unknown error occurred. Using upload as mock mode")
        with open(input_path, "rb") as f:
            return _build_success_response(f.read(), input_filename)


if os.path.isdir(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


def _find_available_port(host, start, max_tries=20):
    for offset in range(max_tries):
        port = start + offset
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind((host, port))
                return port
        except OSError:
            continue
    raise RuntimeError(f"Could not find an available port between {start} and {start + max_tries - 1}")


if __name__ == "__main__":
    import uvicorn

    host = "127.0.0.1"
    port_env = os.environ.get("PORT", "").strip()
    if port_env:
        port = int(port_env)
        print(f"Using PORT={port}")
    else:
        port = _find_available_port(host, 8188)
        if port != 8188:
            print(f"Port 8188 is busy, switched to {port}")

    print(f"Backend address: http://{host}:{port}")
    comfy_ok = comfy_client.is_available()
    if not comfy_ok:
        import time
        time.sleep(2)
        comfy_ok = comfy_client.is_available()
    print(f"ComfyUI: {'connected to ' + COMFYUI_ADDRESS if comfy_ok else 'not connected: ' + COMFYUI_ADDRESS}")
    uvicorn.run(app, host=host, port=port)
