"""
科研学习 Agent 系统 — Streamlit Web 界面（带对话记忆）
"""
import os
import json
import time
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

import streamlit as st
from openai import OpenAI
from tools import get_all_tool_definitions, get_all_tool_handlers
from tools.rag_tool import build_index, upload_and_index, DOCS_DIR, CHROMA_DIR

# ── 路径 ──────────────────────────────────────────────
CONV_DIR = Path(__file__).parent / "conversations"
CONV_DIR.mkdir(parents=True, exist_ok=True)

# ── 页面配置 ──────────────────────────────────────────
st.set_page_config(
    page_title="科研学习 Agent",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── 配置 ──────────────────────────────────────────────
API_KEY = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://ws-h8rlcyejwh5llhgj.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "qwen-plus")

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
- 回答要结构化，条理清晰"""

# ── 初始化 ─────────────────────────────────────────────
client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
tool_definitions = get_all_tool_definitions()
tool_handlers = get_all_tool_handlers()


# ═══════════════════════════════════════════════════════
# 对话持久化
# ═══════════════════════════════════════════════════════

def _conv_path(conv_id: str) -> Path:
    return CONV_DIR / f"{conv_id}.json"


def list_conversations() -> list[dict]:
    """列出所有已保存的对话"""
    convs = []
    for f in sorted(CONV_DIR.glob("*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            convs.append({
                "id": f.stem,
                "title": data.get("title", "未命名对话"),
                "updated_at": data.get("updated_at", ""),
                "message_count": len(data.get("chat_history", [])),
            })
        except Exception:
            pass
    return convs


def save_conversation():
    """保存当前对话到文件"""
    if "conv_id" not in st.session_state or not st.session_state.chat_history:
        return

    # 自动取标题（取第一条用户消息前 30 字）
    title = "新建对话"
    for msg in st.session_state.chat_history:
        if msg["role"] == "user":
            title = msg["content"][:30]
            break

    data = {
        "title": title,
        "created_at": st.session_state.get("conv_created_at", ""),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "chat_history": st.session_state.chat_history,
        "messages": st.session_state.messages,
    }
    _conv_path(st.session_state.conv_id).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_conversation(conv_id: str):
    """从文件加载对话"""
    path = _conv_path(conv_id)
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    st.session_state.conv_id = conv_id
    st.session_state.conv_created_at = data.get("created_at", "")
    st.session_state.chat_history = data.get("chat_history", [])
    st.session_state.messages = data.get("messages", [
        {"role": "system", "content": SYSTEM_PROMPT}
    ])
    return True


def new_conversation():
    """创建新对话"""
    conv_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    st.session_state.conv_id = conv_id
    st.session_state.conv_created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    st.session_state.chat_history = []


def delete_conversation(conv_id: str):
    """删除对话"""
    path = _conv_path(conv_id)
    if path.exists():
        path.unlink()
    # 如果删除的是当前对话，创建新的
    if st.session_state.get("conv_id") == conv_id:
        new_conversation()


def init_session():
    """初始化 session state"""
    if "conv_id" not in st.session_state:
        # 尝试加载最近的对话
        convs = list_conversations()
        if convs:
            load_conversation(convs[0]["id"])
        else:
            new_conversation()

    # 确保关键字段存在
    if "messages" not in st.session_state:
        st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "index_checked" not in st.session_state:
        st.session_state.index_checked = False


# ═══════════════════════════════════════════════════════
# UI
# ═══════════════════════════════════════════════════════

def render_sidebar():
    """侧边栏"""
    with st.sidebar:
        st.title("🎓 科研学习 Agent")

        # ── 对话管理 ──
        st.subheader("💬 对话记录")

        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("➕ 新对话", use_container_width=True):
                new_conversation()
                st.rerun()
        with col_b:
            if st.button("🗑️ 清空当前", use_container_width=True):
                st.session_state.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
                st.session_state.chat_history = []
                save_conversation()
                st.rerun()

        # 对话列表
        convs = list_conversations()
        current_id = st.session_state.get("conv_id", "")
        for conv in convs:
            is_active = (conv["id"] == current_id)
            prefix = "🔹" if is_active else "  "
            col1, col2 = st.columns([5, 1])
            with col1:
                label = f"{prefix} {conv['title']}"
                if st.button(label, key=f"conv_{conv['id']}", use_container_width=True,
                             help=f"{conv['message_count']} 条消息 · {conv['updated_at']}"):
                    save_conversation()  # 保存当前对话
                    load_conversation(conv["id"])
                    st.rerun()
            with col2:
                if st.button("❌", key=f"del_{conv['id']}", help="删除此对话"):
                    delete_conversation(conv["id"])
                    st.rerun()

        st.divider()

        # ── 文档上传 ──
        st.subheader("📤 上传文档")
        uploaded_files = st.file_uploader(
            "支持 PDF / TXT / MD / DOCX",
            type=["pdf", "txt", "md", "docx"],
            accept_multiple_files=True,
            key="file_uploader",
        )

        if uploaded_files:
            for uf in uploaded_files:
                DOCS_DIR.mkdir(parents=True, exist_ok=True)
                save_path = DOCS_DIR / uf.name
                if save_path.exists():
                    st.info(f"⏭️ {uf.name} 已存在，跳过")
                    continue
                save_path.write_bytes(uf.getvalue())
                with st.spinner(f"🔍 正在索引 {uf.name}..."):
                    result = upload_and_index(str(save_path))
                st.success(f"✅ {uf.name} 上传并索引完成")
                st.caption(f"路径: docs/{uf.name}")

        st.divider()

        # ── 已索引文档列表 ──
        st.subheader("📚 知识库文档")
        DOCS_DIR.mkdir(parents=True, exist_ok=True)
        docs_list = list(DOCS_DIR.iterdir())
        if docs_list:
            for doc in docs_list:
                if doc.is_file():
                    size_kb = doc.stat().st_size / 1024
                    st.caption(f"📄 {doc.name} ({size_kb:.1f} KB)")
        else:
            st.caption("暂无文档，请上传")

        st.divider()

        # ── 操作 ──
        if st.button("🔄 重建索引", use_container_width=True):
            with st.spinner("重建索引中..."):
                result = build_index(force=True)
            st.success(result)

        st.divider()

        # ── 系统信息 ──
        st.subheader("⚙️ 系统配置")
        st.caption(f"模型: {MODEL_NAME}")
        st.caption(f"Embedding: {os.getenv('EMBEDDING_MODEL', 'text-embedding-v2')}")
        if not API_KEY:
            st.error("⚠️ 未配置 API_KEY")


# ═══════════════════════════════════════════════════════
# LLM 调用
# ═══════════════════════════════════════════════════════

def call_llm_with_tools(messages, status_placeholder):
    """调用 LLM，自动处理多轮工具调用"""
    max_rounds = 5
    local_messages = list(messages)

    for round_num in range(max_rounds):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=local_messages,
                tools=tool_definitions,
                temperature=0.7,
                max_tokens=4000,
            )
        except Exception as e:
            return f"❌ API 调用失败: {str(e)}"

        msg = response.choices[0].message

        if not msg.tool_calls:
            return msg.content

        tool_results = []
        for tc in msg.tool_calls:
            tool_name = tc.function.name
            tool_args = json.loads(tc.function.arguments)

            with status_placeholder:
                arg_str = json.dumps(tool_args, ensure_ascii=False)
                if len(arg_str) > 80:
                    arg_str = arg_str[:80] + "..."
                st.info(f"🔧 调用工具: **{tool_name}**\n\n参数: {arg_str}")

            handler = tool_handlers.get(tool_name)
            if handler:
                try:
                    result = handler(**tool_args)
                except Exception as e:
                    result = f"❌ 工具执行失败: {str(e)}"
            else:
                result = f"❌ 未知工具: {tool_name}"

            if len(result) > 4000:
                result = result[:4000] + "\n...(结果过长已截断)"

            tool_results.append((tc.id, tool_name, result))

        local_messages.append({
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

        for tc_id, tool_name, result in tool_results:
            local_messages.append({
                "role": "tool",
                "tool_call_id": tc_id,
                "content": result,
            })

        with status_placeholder:
            st.success(f"✅ 工具执行完成 ({len(tool_results)}个)")

    return "⚠️ 工具调用轮数已达上限，请简化问题后重试。"


# ═══════════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════════

def main():
    init_session()

    # ── 1. 侧边栏 ──
    render_sidebar()

    # ── 2. 主区域 ──
    st.title("🎓 科研学习助手")
    st.caption("上传论文 → 提问 → 生成配图 → 制作PPT → 搜索资料，一站式科研辅助")

    # ── 3. 索引检查 ──
    if not st.session_state.index_checked:
        DOCS_DIR.mkdir(parents=True, exist_ok=True)
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        st.session_state.index_checked = True
        docs_exist = any(DOCS_DIR.iterdir())
        if docs_exist:
            try:
                build_index()
            except Exception as e:
                st.sidebar.warning(f"索引构建失败: {e}")

    # ── 4. 聊天历史 ──
    for chat_msg in st.session_state.chat_history:
        with st.chat_message(chat_msg["role"]):
            st.markdown(chat_msg["content"])

    # ── 5. 输入框 ──
    if prompt := st.chat_input("输入你的问题，或拖拽文档到左侧上传..."):
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        st.session_state.messages.append({"role": "user", "content": prompt})

        with st.chat_message("assistant"):
            status_placeholder = st.empty()
            with st.spinner("思考中..."):
                response = call_llm_with_tools(
                    st.session_state.messages, status_placeholder
                )
            status_placeholder.empty()
            st.markdown(response)

        st.session_state.chat_history.append({"role": "assistant", "content": response})
        st.session_state.messages.append({"role": "assistant", "content": response})

        # 自动保存到文件
        save_conversation()


if __name__ == "__main__":
    main()
