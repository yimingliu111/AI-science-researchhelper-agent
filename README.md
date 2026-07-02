# 🎓 科研学习 Agent 系统

基于大模型 Function Calling 的多工具科研辅助 Agent，集成 **论文 RAG 问答** · **科研配图生成** · **学术 PPT 制作** · **联网搜索** 四大能力。

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的 API Key

# 3. 启动
streamlit run web_app.py        # Web 界面（推荐）
# 或
python app.py                    # CLI 终端
```

## 功能

| 工具 | 能力 | 说明 |
|------|------|------|
| 📄 RAG 问答 | 论文检索增强生成 | PDF/DOCX/TXT/MD 上传 → 向量索引 → 自然语言问答 |
| 🖼️ 科研配图 | 示意图/流程图生成 | 输入描述 → AI 生成科研配图 |
| 📊 学术 PPT | 自动生成汇报 PPT | 输入主题 → LLM 构思内容 → 渲染 .pptx |
| 🌐 网页搜索 | 学术资料检索 | 搜索最新研究进展、论文、技术文档 |

## 项目结构

```
├── app.py              # CLI 入口
├── web_app.py          # Streamlit Web 界面
├── .env.example        # 环境变量模板
├── requirements.txt    # 依赖
├── tools/
│   ├── __init__.py     # 工具注册中心
│   ├── rag_tool.py     # 论文 RAG 工具
│   ├── image_tool.py   # 配图生成工具
│   ├── ppt_tool.py     # PPT 生成工具
│   └── search_tool.py  # 网页搜索工具
├── docs/               # 上传的文档（gitignore）
├── chroma_db/          # 向量数据库（gitignore）
└── output/             # 生成文件（gitignore）
```

## 技术栈

- **LLM**: 阿里百炼千问 API（OpenAI 兼容）
- **Embedding**: 千问 text-embedding-v2
- **向量库**: ChromaDB
- **文档解析**: PyMuPDF / python-docx
- **PPT 生成**: python-pptx
- **搜索**: Tavily Search API
- **前端**: Streamlit

## 配置说明

| 环境变量 | 说明 | 示例 |
|----------|------|------|
| `API_KEY` | LLM API Key | `sk-xxx` |
| `BASE_URL` | API 地址 | 百炼 MaaS 地址 |
| `MODEL_NAME` | 对话模型 | `qwen-plus` |
| `EMBEDDING_MODEL` | 向量模型 | `text-embedding-v2` |
| `TAVILY_API_KEY` | 搜索 API Key | `tvly-xxx` |

支持任何 OpenAI 兼容 API，换成 DeepSeek / 通义千问 / GPT 均可。
