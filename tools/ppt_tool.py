"""学术 PPT 生成工具 — LLM 构思内容 + python-pptx 生成文件"""

import os
import time
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

OUTPUT_DIR = Path(__file__).parent.parent / "output"

# PPT 幻灯片尺寸（16:9）
SLIDE_WIDTH = 13.333  # inches
SLIDE_HEIGHT = 7.5

# 学术配色
COLOR_PRIMARY = (0x1A, 0x56, 0xDB)  # 深蓝
COLOR_SECONDARY = (0x2D, 0x3A, 0x4A)  # 深灰
COLOR_ACCENT = (0xE8, 0x6F, 0x2C)  # 橙色强调
COLOR_LIGHT_BG = (0xF5, 0xF7, 0xFA)  # 浅灰背景
COLOR_WHITE = (0xFF, 0xFF, 0xFF)
COLOR_BLACK = (0x00, 0x00, 0x00)
COLOR_TEXT = (0x33, 0x33, 0x33)


def get_ppt_function_def():
    return {
        "type": "function",
        "function": {
            "name": "generate_ppt",
            "description": "根据主题自动生成学术汇报PPT（组会、开题、答辩等）。生成 .pptx 文件并保存到 output/ 目录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "PPT 主题/标题，例如 'Transformer架构及其在NLP中的应用' 或 '基于深度学习的图像分割方法研究'",
                    },
                    "slide_count": {
                        "type": "integer",
                        "description": "幻灯片页数（不含封面和目录），建议6-15页",
                        "default": 8,
                    },
                    "style": {
                        "type": "string",
                        "enum": ["组会汇报", "开题报告", "论文答辩", "学术分享"],
                        "description": "PPT 风格/场合",
                        "default": "学术分享",
                    },
                },
                "required": ["topic"],
            },
        },
    }


def _generate_slides_content(topic: str, slide_count: int, style: str) -> list[dict]:
    """
    调用 LLM 生成 PPT 每页的内容。
    返回格式: [{title, bullets: [str, ...]}, ...]
    """
    api_key = os.getenv("API_KEY", "")
    base_url = os.getenv("BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("MODEL_NAME", "gpt-4o")

    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url)

    prompt = f"""请为一个学术PPT生成内容，主题：「{topic}」，场合：{style}。

要求：
- 共 {slide_count} 页内容页（不含封面和目录）
- 每页包含：标题 + 3-5个要点（bullets）
- 内容要专业、有条理，适合学术汇报
- 返回严格的JSON格式

返回格式示例：
[
  {{"title": "研究背景", "bullets": ["深度学习发展迅速...", "在CV领域取得突破...", "然而仍存在挑战..."]}},
  {{"title": "问题定义", "bullets": ["给定输入X...", "目标是学习映射f...", "评价指标包括..."]}}
]

请只返回JSON数组，不要包含其他文字。"""

    messages = [{"role": "user", "content": prompt}]

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.7,
        max_tokens=4000,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content

    # 解析 JSON
    try:
        # 可能包裹在 {"slides": [...]} 中
        data = json.loads(content)
        if isinstance(data, dict):
            slides = data.get("slides", list(data.values())[0] if data else [])
        else:
            slides = data
        return slides
    except json.JSONDecodeError:
        # 尝试修复
        import re
        match = re.search(r"\[.*\]", content, re.DOTALL)
        if match:
            return json.loads(match.group())
        raise


def _create_pptx(slides_content: list[dict], topic: str, style: str) -> str:
    """根据内容生成 .pptx 文件"""
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_WIDTH)
    prs.slide_height = Inches(SLIDE_HEIGHT)

    # 使用空白布局
    blank_layout = prs.slide_layouts[6]

    # ====== 封面 ======
    slide = prs.slides.add_slide(blank_layout)
    # 背景
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(*COLOR_PRIMARY)

    # 标题
    left = Inches(1.5)
    top = Inches(2.0)
    width = Inches(10.3)
    height = Inches(2.0)
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = topic
    p.font.size = Pt(40)
    p.font.bold = True
    p.font.color.rgb = RGBColor(*COLOR_WHITE)
    p.alignment = PP_ALIGN.LEFT

    # 副标题
    top2 = Inches(4.2)
    txBox2 = slide.shapes.add_textbox(left, top2, width, Inches(1.0))
    tf2 = txBox2.text_frame
    p2 = tf2.paragraphs[0]
    p2.text = f"—— {style} ——"
    p2.font.size = Pt(22)
    p2.font.color.rgb = RGBColor(0xCC, 0xD5, 0xE8)
    p2.alignment = PP_ALIGN.LEFT

    # 日期
    top3 = Inches(5.5)
    txBox3 = slide.shapes.add_textbox(left, top3, width, Inches(0.6))
    tf3 = txBox3.text_frame
    p3 = tf3.paragraphs[0]
    p3.text = time.strftime("%Y年%m月%d日")
    p3.font.size = Pt(16)
    p3.font.color.rgb = RGBColor(0xAA, 0xBB, 0xDD)
    p3.alignment = PP_ALIGN.LEFT

    # ====== 目录页 ======
    slide = prs.slides.add_slide(blank_layout)
    # 左侧色条
    shape = slide.shapes.add_shape(
        1,  # MSO_SHAPE.RECTANGLE
        Inches(0), Inches(0), Inches(0.4), Inches(SLIDE_HEIGHT),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(*COLOR_PRIMARY)
    shape.line.fill.background()

    # 目录标题
    txBox = slide.shapes.add_textbox(Inches(1.2), Inches(0.8), Inches(10), Inches(1.0))
    tf = txBox.text_frame
    p = tf.paragraphs[0]
    p.text = "目  录"
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = RGBColor(*COLOR_PRIMARY)

    # 目录项
    toc_items = [s["title"] for s in slides_content]
    txBox2 = slide.shapes.add_textbox(Inches(1.5), Inches(2.2), Inches(10), Inches(4.5))
    tf2 = txBox2.text_frame
    tf2.word_wrap = True
    for i, item in enumerate(toc_items):
        if i == 0:
            p = tf2.paragraphs[0]
        else:
            p = tf2.add_paragraph()
        p.text = f"{i + 1}.  {item}"
        p.font.size = Pt(20)
        p.font.color.rgb = RGBColor(*COLOR_TEXT)
        p.space_after = Pt(12)

    # ====== 内容页 ======
    for slide_data in slides_content:
        slide = prs.slides.add_slide(blank_layout)

        title = slide_data.get("title", "")
        bullets = slide_data.get("bullets", [])

        # 顶部色条
        shape = slide.shapes.add_shape(
            1, Inches(0), Inches(0), Inches(SLIDE_WIDTH), Inches(0.08),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(*COLOR_PRIMARY)
        shape.line.fill.background()

        # 页面标题
        txBox = slide.shapes.add_textbox(Inches(1.0), Inches(0.4), Inches(11.3), Inches(0.9))
        tf = txBox.text_frame
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(30)
        p.font.bold = True
        p.font.color.rgb = RGBColor(*COLOR_PRIMARY)

        # 标题下划线
        shape2 = slide.shapes.add_shape(
            1, Inches(1.0), Inches(1.35), Inches(1.5), Inches(0.04),
        )
        shape2.fill.solid()
        shape2.fill.fore_color.rgb = RGBColor(*COLOR_ACCENT)
        shape2.line.fill.background()

        # 要点列表
        txBox2 = slide.shapes.add_textbox(Inches(1.2), Inches(1.8), Inches(10.8), Inches(5.0))
        tf2 = txBox2.text_frame
        tf2.word_wrap = True

        for j, bullet in enumerate(bullets):
            if j == 0:
                p = tf2.paragraphs[0]
            else:
                p = tf2.add_paragraph()

            # 用 • 做 bullet
            p.text = f"•  {bullet}"
            p.font.size = Pt(18)
            p.font.color.rgb = RGBColor(*COLOR_TEXT)
            p.space_after = Pt(14)
            p.level = 0

    # ====== 感谢页 ======
    slide = prs.slides.add_slide(blank_layout)
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(*COLOR_PRIMARY)

    txBox = slide.shapes.add_textbox(Inches(2), Inches(2.8), Inches(9.3), Inches(2.0))
    tf = txBox.text_frame
    p = tf.paragraphs[0]
    p.text = "感谢聆听"
    p.font.size = Pt(48)
    p.font.bold = True
    p.font.color.rgb = RGBColor(*COLOR_WHITE)
    p.alignment = PP_ALIGN.CENTER

    p2 = tf.add_paragraph()
    p2.text = "欢迎提问与交流"
    p2.font.size = Pt(24)
    p2.font.color.rgb = RGBColor(0xCC, 0xD5, 0xE8)
    p2.alignment = PP_ALIGN.CENTER
    p2.space_before = Pt(20)

    # 保存
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_topic = topic.replace("/", "_").replace("\\", "_").replace(":", "：")[:30]
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    filename = f"{safe_topic}_{timestamp}.pptx"
    save_path = OUTPUT_DIR / filename

    prs.save(str(save_path))
    return str(save_path)


def generate_ppt(topic: str, slide_count: int = 8, style: str = "学术分享") -> str:
    """生成学术PPT"""
    api_key = os.getenv("API_KEY", "")
    if not api_key or api_key == "sk-your-api-key-here":
        return "❌ 请先在 .env 文件中配置 API_KEY"

    print(f"[PPT] 正在生成PPT: {topic}")
    print(f"  [STEP1] 步骤1/2: LLM 构思内容...")

    try:
        slides_content = _generate_slides_content(topic, slide_count, style)
    except Exception as e:
        return f"❌ LLM 生成内容失败: {str(e)}"

    if not slides_content:
        return "❌ LLM 未能生成有效的PPT内容，请重试。"

    print(f"  [STEP2] 步骤2/2: 生成 .pptx 文件（共{len(slides_content)}页内容）...")

    try:
        save_path = _create_pptx(slides_content, topic, style)
        filename = Path(save_path).name
        return (
            f"✅ PPT 已生成！\n"
            f"📁 保存路径: output/{filename}\n"
            f"📊 共 {len(slides_content) + 3} 页（封面 + 目录 + {len(slides_content)}页内容 + 感谢页）\n"
            f"📋 内容概览:\n" +
            "\n".join(f"  {i + 1}. {s['title']}" for i, s in enumerate(slides_content))
        )
    except Exception as e:
        return f"❌ PPT 生成失败: {str(e)}"
