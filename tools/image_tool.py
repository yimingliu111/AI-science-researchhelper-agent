"""科研配图生成工具 — 使用 Pollinations.ai 免费 API 生成图片"""

import os
import time
import requests
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent.parent / "output"


def get_image_function_def():
    return {
        "type": "function",
        "function": {
            "name": "generate_image",
            "description": "根据文字描述生成科研示意图、流程图、架构图。适合生成概念图、模型结构图、实验流程示意图等。",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {
                        "type": "string",
                        "description": "图片描述，越详细越好。建议英文以获得更好效果，例如 'A clean diagram of Transformer neural network architecture with encoder and decoder, academic illustration style, white background'",
                    },
                    "width": {
                        "type": "integer",
                        "description": "图片宽度(像素)，默认1024",
                        "default": 1024,
                    },
                    "height": {
                        "type": "integer",
                        "description": "图片高度(像素)，默认1024",
                        "default": 1024,
                    },
                },
                "required": ["prompt"],
            },
        },
    }


def generate_image(prompt: str, width: int = 1024, height: int = 1024) -> str:
    """
    使用 Pollinations.ai 免费 API 生成图片。
    网址: https://pollinations.ai
    模型会在每次请求时随机选择，也可以指定。
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        # Pollinations.ai 免费 API
        # 格式: https://image.pollinations.ai/prompt/{prompt}?width=1024&height=1024&model=flux
        import urllib.parse

        encoded_prompt = urllib.parse.quote(prompt)
        url = (
            f"https://image.pollinations.ai/prompt/{encoded_prompt}"
            f"?width={width}&height={height}&model=flux&nologo=true"
        )

        print(f"[GEN] 正在生成图片: {prompt[:80]}...")

        resp = requests.get(url, timeout=120)
        resp.raise_for_status()

        timestamp = int(time.time())
        filename = f"image_{timestamp}.png"
        save_path = OUTPUT_DIR / filename
        save_path.write_bytes(resp.content)

        file_size_kb = len(resp.content) / 1024
        return (
            f"✅ 图片已生成！\n"
            f"📁 保存路径: output/{filename}\n"
            f"📏 尺寸: {width}x{height}\n"
            f"📦 大小: {file_size_kb:.1f} KB\n"
            f"📝 提示词: {prompt}"
        )

    except requests.exceptions.Timeout:
        return "❌ 图片生成超时，请简化提示词或缩小尺寸后重试。"
    except Exception as e:
        return f"❌ 图片生成出错: {str(e)}"
