#!/usr/bin/env python3
"""
科研学习 Agent 系统 — 基于大模型的多工具智能助手
工具: 论文RAG | 科研配图 | 学术PPT | 网页搜索
"""

import os
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from openai import OpenAI
from tools import get_all_tool_definitions, get_all_tool_handlers
from tools.rag_tool import build_index, upload_and_index

# ── 配置 ──────────────────────────────────────────────
API_KEY = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://ws-h8rlcyejwh5llhgj.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "qwen-plus")

# ── System Prompt ─────────────────────────────────────
SYSTEM_PROMPT = """你是一个专业的科研学习助手，名叫"科研小助手"。你帮助研究生和科研人员进行：

📄 **论文阅读**：调用 rag_search 搜索本地论文知识库，回答关于论文的问题
🖼️ **科研配图**：调用 generate_image 生成示意图、流程图、架构图
📊 **学术PPT**：调用 generate_ppt 自动生成学术汇报PPT（组会、开题、答辩）
🌐 **文献检索**：调用 web_search 搜索最新的研究进展和学术资料

行为准则：
- 根据用户的问题自动选择合适的工具，可以组合使用多个工具
- 用专业、准确的中文回答，有学术深度
- 如果用户问论文相关的问题，优先使用 rag_search 查找本地论文
- 如果用户要最新进展，使用 web_search 搜索
- 回答要结构化，条理清晰
- 当调用工具时，简要告知用户你正在做什么"""

# ── 初始化 ─────────────────────────────────────────────
client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
tool_definitions = get_all_tool_definitions()
tool_handlers = get_all_tool_handlers()


def print_banner():
    print("""
╔══════════════════════════════════════════════════╗
║         🎓 科研学习 Agent 系统 v1.0              ║
║                                                  ║
║  📄 论文RAG  🖼️ 科研配图  📊 学术PPT  🌐 搜索   ║
║                                                  ║
║  输入 /help 查看命令  |  /exit 退出              ║
╚══════════════════════════════════════════════════╝
""")


def print_help():
    print("""
📋 可用命令：
  /help          - 显示帮助
  /upload <路径> - 上传文档到知识库（支持 PDF/TXT/MD/DOCX）
  /clear         - 清空对话历史
  /reindex       - 重建论文知识库索引
  /exit          - 退出

💡 直接输入问题，Agent 会自动调用合适的工具：

  📄 RAG问答：
    "这篇论文的创新点是什么？"
    "论文中用了什么实验方法？"

  🖼️ 科研配图：
    "生成一张Transformer架构的示意图"
    "画一张神经网络训练流程图"

  📊 学术PPT：
    "帮我把这篇论文做成组会汇报PPT"
    "生成一个关于大模型的开题答辩PPT"

  🌐 学术搜索：
    "搜索一下NeRF的最新研究进展"
    "找几篇关于联邦学习的综述"

  🔗 多工具组合：
    "搜一下对比学习的最新进展，然后做成PPT"
    "读一下这篇论文，然后生成一张它的架构图"
""")


def check_setup():
    """检查配置和依赖"""
    if not API_KEY:
        print("⚠️  警告: 未配置 API_KEY，请编辑 .env 文件")
        return False
    print(f"✅ API: {BASE_URL}")
    print(f"✅ 模型: {MODEL_NAME}")
    return True


def run_agent():
    """Agent 主循环"""
    print_banner()

    if not check_setup():
        return

    # 启动时尝试构建索引
    print("\n📚 检查论文知识库...")
    index_msg = build_index()
    print(f"  {index_msg}")

    print("\n" + "─" * 50)
    print("💬 开始对话（输入 /help 查看帮助）\n")

    # 对话历史
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    while True:
        try:
            user_input = input("👤 你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n👋 再见！")
            break

        if not user_input:
            continue

        # ── 处理特殊命令 ──
        if user_input.startswith("/"):
            cmd = user_input.lower()
            if cmd == "/exit":
                print("👋 再见！")
                break
            elif cmd == "/help":
                print_help()
                continue
            elif cmd == "/clear":
                messages = [{"role": "system", "content": SYSTEM_PROMPT}]
                print("✅ 对话历史已清空\n")
                continue
            elif cmd == "/reindex":
                print("🔄 正在重建索引...")
                print(build_index(force=True))
                print()
                continue
            elif cmd.startswith("/upload"):
                # /upload <文件路径>
                parts = user_input.split(maxsplit=1)
                if len(parts) < 2:
                    print("❌ 用法: /upload <文件路径>\n   例如: /upload C:\\论文\\attention.pdf\n")
                    continue
                filepath = parts[1].strip().strip('"').strip("'")
                print(f"📤 正在上传: {filepath}")
                print(upload_and_index(filepath))
                print()
                continue
            else:
                print(f"❌ 未知命令: {user_input}\n")
                continue

        # ── 添加用户消息 ──
        messages.append({"role": "user", "content": user_input})

        # ── Agent 循环（支持多轮工具调用） ──
        max_tool_rounds = 5  # 防止无限循环
        for _ in range(max_tool_rounds):
            try:
                response = client.chat.completions.create(
                    model=MODEL_NAME,
                    messages=messages,
                    tools=tool_definitions,
                    temperature=0.7,
                    max_tokens=4000,
                )
            except Exception as e:
                print(f"\n❌ API 调用失败: {e}")
                # 移除刚才添加的用户消息，避免历史污染
                messages.pop()
                break

            msg = response.choices[0].message

            # 如果没有 tool_calls，直接输出回复
            if not msg.tool_calls:
                print(f"\n🤖 科研小助手: {msg.content}\n")
                messages.append({"role": "assistant", "content": msg.content})
                break

            # ── 执行工具调用 ──
            # 将 assistant 消息（含 tool_calls）加入历史
            messages.append({
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            })

            for tc in msg.tool_calls:
                tool_name = tc.function.name
                tool_args = json.loads(tc.function.arguments)

                # 显示调用信息
                arg_preview = {k: (v[:60] + "..." if isinstance(v, str) and len(v) > 60 else v)
                               for k, v in tool_args.items()}
                print(f"\n🔧 调用工具: {tool_name}")
                print(f"   参数: {json.dumps(arg_preview, ensure_ascii=False)}")

                # 执行工具
                handler = tool_handlers.get(tool_name)
                if handler:
                    try:
                        result = handler(**tool_args)
                    except Exception as e:
                        result = f"❌ 工具执行失败: {str(e)}"
                else:
                    result = f"❌ 未知工具: {tool_name}"

                # 截断过长的结果
                if len(result) > 4000:
                    result = result[:4000] + "\n...(结果过长已截断)"

                print(f"   结果: {result[:200]}..." if len(result) > 200 else f"   结果: {result}")

                # 将工具结果加入历史
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

        else:
            # 达到最大轮数
            print("\n⚠️ 工具调用轮数已达上限，请简化问题后重试。\n")


if __name__ == "__main__":
    run_agent()
