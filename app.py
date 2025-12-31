from flask import Flask, render_template, request, redirect, url_for
import requests

app = Flask(__name__)

BASE_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"


def build_prompt(single_style, styles, fusion_mode, weights, dominant_index):
    base = "以中国传统香包为主题，生成适合刺绣/印染的平面图案。整体构图适合正方形布面，主体包含香包轮廓、结绳与流苏，纹样清晰，对称性良好，细节精致，适合工艺落地。"
    styles = [s.strip() for s in styles or [] if s and s.strip()]
    if not styles and single_style:
        styles = [single_style.strip()]
    if len(styles) <= 1:
        s = styles[0] if styles else single_style
        return f"{base} 风格参考：{s}。"
    wm = []
    if weights and len(weights) == len(styles):
        for i, w in enumerate(weights):
            wm.append(f"{styles[i]}={w}")
    ratio = f"权重比例：{'、'.join(wm)}。" if wm else ""
    if fusion_mode == "dominant":
        d = styles[dominant_index] if 0 <= dominant_index < len(styles) else styles[0]
        mode_text = f"融合策略：主从融合，主风格为：{d}，其他风格用于纹样与配色。"
    elif fusion_mode == "gradient":
        mode_text = "融合策略：渐变融合，图案风格从中心到边缘逐步过渡。"
    else:
        mode_text = "融合策略：叠加融合，综合体现多风格元素的统一与协调。"
    return f"{base} 融合风格：{('、'.join(styles))}。{mode_text} {ratio}"


def call_qwen_image(api_key, prompt, size, negative_prompt, watermark, prompt_extend):
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": "qwen-image-plus",
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "text": prompt
                        }
                    ]
                }
            ]
        },
        "parameters": {
            "negative_prompt": negative_prompt or "",
            "prompt_extend": bool(prompt_extend),
            "watermark": bool(watermark),
            "size": size or "1328*1328"
        }
    }
    resp = requests.post(BASE_URL, headers=headers, json=body, timeout=120)
    return resp


def extract_image_urls(resp_json):
    urls = []
    output = resp_json.get("output") or {}
    choices = output.get("choices") or []
    if choices:
        content = choices[0].get("message", {}).get("content") or []
        for item in content:
            if isinstance(item, dict):
                if "image" in item and isinstance(item["image"], str):
                    urls.append(item["image"])
                elif "image_url" in item:
                    if isinstance(item["image_url"], str):
                        urls.append(item["image_url"])
                    elif isinstance(item["image_url"], dict) and "url" in item["image_url"]:
                        urls.append(item["image_url"]["url"])
                elif "url" in item and isinstance(item["url"], str):
                    urls.append(item["url"])
    return urls


@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    api_key = request.form.get("api_key", "").strip()
    style = request.form.get("style", "").strip()
    styles_text = request.form.get("styles", "").strip()
    fusion_mode = request.form.get("fusion_mode", "blend").strip()
    weights_text = request.form.get("weights", "").strip()
    dominant_raw = request.form.get("dominant_index", "1").strip()
    size = request.form.get("size", "1328*1328").strip()
    negative_prompt = request.form.get("negative_prompt", "").strip()
    watermark = request.form.get("watermark") == "on"
    prompt_extend = request.form.get("prompt_extend") != "off"

    if not api_key or not style:
        return render_template("index.html", error="请填写API Key和香包风格")

    try:
        styles_list = []
        if styles_text:
            styles_list = [s.strip() for s in styles_text.replace("，", ",").split(",") if s.strip()]
        weights = []
        if weights_text:
            try:
                weights = [str(float(w.strip())) for w in weights_text.replace("，", ",").split(",") if w.strip()]
            except Exception:
                weights = []
        try:
            dominant_idx = max(0, int(dominant_raw) - 1)
        except Exception:
            dominant_idx = 0
        prompt = build_prompt(style, styles_list, fusion_mode, weights, dominant_idx)
        resp = call_qwen_image(api_key, prompt, size, negative_prompt, watermark, prompt_extend)
    except Exception as e:
        return render_template("index.html", error=f"请求失败：{str(e)}")

    if resp.status_code != 200:
        try:
            data = resp.json()
            msg = data.get("message") or f"HTTP {resp.status_code}"
        except Exception:
            msg = f"HTTP {resp.status_code}"
        return render_template("index.html", error=f"生成失败：{msg}")

    try:
        data = resp.json()
    except Exception:
        return render_template("index.html", error="响应解析失败")

    image_urls = extract_image_urls(data)
    if not image_urls:
        return render_template("index.html", error="未从响应中提取到图像URL")

    style_display = styles_text or style
    return render_template("index.html", image_urls=image_urls, style=style_display, size=size)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
