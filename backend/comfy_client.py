import json
import uuid
import websocket
import urllib.request
import urllib.parse
import os

class ComfyUIClient:
    def __init__(self, server_address="127.0.0.1:8188"):
        self.server_address = server_address
        self.client_id = str(uuid.uuid4())

    def is_available(self):
        """检查 ComfyUI 服务是否可连接（兼容多种 ComfyUI 版本）"""
        for path in ("/system_stats", "/object_info", "/queue", "/"):
            try:
                req = urllib.request.Request(f"http://{self.server_address}{path}")
                with urllib.request.urlopen(req, timeout=8) as _:
                    return True
            except Exception:
                continue
        return False

    def upload_image(self, image_path):
        """将图片上传到 ComfyUI 的 input 目录，返回 ComfyUI 使用的文件名"""
        if not os.path.isfile(image_path):
            raise FileNotFoundError(f"图片不存在: {image_path}")
        url = f"http://{self.server_address}/upload/image"
        with open(image_path, "rb") as f:
            data = f.read()
        filename = os.path.basename(image_path)
        # multipart/form-data
        boundary = uuid.uuid4().hex.encode()
        body = (
            b"--" + boundary + b"\r\n"
            b'Content-Disposition: form-data; name="image"; filename="' + filename.encode("utf-8") + b'"\r\n'
            b"Content-Type: application/octet-stream\r\n\r\n"
            + data + b"\r\n"
            b"--" + boundary + b"--\r\n"
        )
        req = urllib.request.Request(
            url, data=body,
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary.decode()}
        )
        req.method = "POST"
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode()
                try:
                    out = json.loads(raw)
                    return out.get("name", filename)
                except json.JSONDecodeError:
                    return raw.strip() or filename
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace").strip()
                if body and len(body) < 300:
                    body = " " + body
            except Exception:
                pass
            raise Exception(f"ComfyUI 上传图片失败 HTTP {e.code}: {e.reason}{body}")
        except urllib.error.URLError as e:
            raise Exception(f"无法连接 ComfyUI ({self.server_address})，请先启动 ComfyUI: {e.reason}")

    def queue_prompt(self, prompt):
        """提交工作流到 ComfyUI。标准端点为 /prompt，部分变体为 /queue/prompt，自动兼容。"""
        p = {"prompt": prompt, "client_id": self.client_id}
        data = json.dumps(p).encode("utf-8")
        for endpoint in ("/prompt", "/queue/prompt"):
            try:
                req = urllib.request.Request(
                    f"http://{self.server_address}{endpoint}",
                    data=data,
                    headers={"Content-Type": "application/json"},
                )
                return json.loads(urllib.request.urlopen(req, timeout=120).read())
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    continue
                body = ""
                try:
                    body = e.read().decode("utf-8", errors="replace").strip()
                    if body and len(body) < 500:
                        body = " " + body
                    elif body:
                        body = " " + body[:500] + "..."
                except Exception:
                    pass
                raise Exception(f"ComfyUI HTTP Error: {e.code} {e.reason}{body}")
            except urllib.error.URLError as e:
                raise Exception(f"ComfyUI Connection Error: {e.reason}")
        raise Exception("ComfyUI 未响应 /prompt 或 /queue/prompt，请确认 ComfyUI 已启动且版本兼容")

    def get_image(self, filename, subfolder, folder_type):
        data = {"filename": filename, "subfolder": subfolder or "", "type": folder_type or "output"}
        url_values = urllib.parse.urlencode(data)
        try:
            with urllib.request.urlopen(f"http://{self.server_address}/view?{url_values}", timeout=120) as response:
                return response.read()
        except Exception as e:
            raise Exception(f"Failed to fetch image from ComfyUI: {e}")

    def get_history(self, prompt_id):
        try:
            with urllib.request.urlopen(f"http://{self.server_address}/history/{prompt_id}", timeout=120) as response:
                return json.loads(response.read())
        except Exception as e:
            raise Exception(f"Failed to fetch history from ComfyUI: {e}")

    def _fetch_output_images(self, history_resp, prompt_id, output_node_id):
        """从 history 中取出指定节点的图片列表"""
        history = history_resp.get(prompt_id) or (next(iter(history_resp.values())) if history_resp else None)
        if not history or 'outputs' not in history:
            return []
        out_node_id = str(output_node_id)
        output_images = []
        for nid, node_out in history['outputs'].items():
            if nid != out_node_id or 'images' not in node_out:
                continue
            for img in node_out['images']:
                fn, sub = img.get('filename'), img.get('subfolder', '')
                typ = img.get('type', 'output')
                if not fn:
                    continue
                try:
                    output_images.append(self.get_image(fn, sub, typ))
                except Exception:
                    pass
        return output_images

    def generate_image(self, workflow_json, output_node_id):
        import time
        prompt_id = self.queue_prompt(workflow_json)['prompt_id']
        deadline = time.time() + 600
        poll_interval = 3  # 每 3 秒轮询一次 history，不依赖 WebSocket 消息
        last_poll = 0
        output_images = []

        while time.time() < deadline:
            if time.time() - last_poll >= poll_interval:
                last_poll = time.time()
                try:
                    history_resp = self.get_history(prompt_id)
                    output_images = self._fetch_output_images(history_resp, prompt_id, output_node_id)
                    if output_images:
                        return output_images
                except Exception:
                    pass
            time.sleep(1)

        # 超时前再试一次
        try:
            history_resp = self.get_history(prompt_id)
            output_images = self._fetch_output_images(history_resp, prompt_id, output_node_id)
            if output_images:
                return output_images
        except Exception:
            pass
        raise Exception("ComfyUI 生成超时或未返回图片。若 ComfyUI 已保存到 c:\\ComfySave\\output，后端将尝试从该目录读取并返回。")
