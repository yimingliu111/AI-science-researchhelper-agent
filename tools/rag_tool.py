"""论文 RAG 工具 — 文档检索增强生成
支持格式: PDF, TXT, MD, DOCX
使用千问 Embedding API 做向量化，千问 Chat 做问答生成。
"""

import os
import re
import shutil
import hashlib
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DOCS_DIR = Path(__file__).parent.parent / "docs"
CHROMA_DIR = Path(__file__).parent.parent / "chroma_db"

# 支持的文件格式
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".docx"}

# 懒加载
_chroma_client = None
_collection = None
_embedding_client = None
_embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-v2")


def _get_embedding_client():
    """获取 Embedding API 客户端"""
    global _embedding_client
    if _embedding_client is None:
        from openai import OpenAI

        api_key = os.getenv("API_KEY", "")
        base_url = os.getenv("BASE_URL", "")
        _embedding_client = OpenAI(api_key=api_key, base_url=base_url)
    return _embedding_client


def _get_embedding(text: str) -> list[float]:
    """使用千问 Embedding API 获取文本向量"""
    client = _get_embedding_client()
    response = client.embeddings.create(
        model=_embedding_model,
        input=text,
    )
    return response.data[0].embedding


def _get_collection():
    """获取或创建 ChromaDB collection"""
    global _chroma_client, _collection
    if _collection is None:
        import chromadb

        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _collection = _chroma_client.get_or_create_collection(
            name="research_papers",
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


def _get_file_hash(filepath: Path) -> str:
    """计算文件 MD5，用于判断是否已索引"""
    hasher = hashlib.md5()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> list[dict]:
    """将文本切分为重叠的 chunk，优先按段落切分"""
    paragraphs = text.split("\n\n")
    chunks = []
    current_chunk = ""
    current_start = 0
    position = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            position += 2
            continue

        if len(current_chunk) + len(para) <= chunk_size:
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para
                current_start = position
        else:
            if current_chunk.strip():
                chunks.append({"text": current_chunk.strip(), "start": current_start})

            if len(para) > chunk_size:
                sub_chunks = _chunk_long_paragraph(para, chunk_size, overlap)
                for sc in sub_chunks:
                    chunks.append({"text": sc["text"], "start": position + sc["start"]})
                current_chunk = ""
                current_start = 0
            else:
                current_chunk = para
                current_start = position

        position += len(para) + 2

    if current_chunk.strip():
        chunks.append({"text": current_chunk.strip(), "start": current_start})

    # 添加 overlap
    if overlap > 0 and len(chunks) > 1:
        overlapped = []
        for i, chunk in enumerate(chunks):
            text = chunk["text"]
            if i > 0:
                prev_tail = chunks[i - 1]["text"][-overlap:]
                text = prev_tail + "\n...\n" + text
            overlapped.append({"text": text, "start": chunk["start"]})
        return overlapped

    return chunks


def _chunk_long_paragraph(text: str, chunk_size: int, overlap: int) -> list[dict]:
    """将超长段落按句子切分"""
    sentences = text.replace("。", "。\n").replace("！", "！\n").replace("？", "？\n").split("\n")
    chunks = []
    current = ""
    current_start = 0
    position = 0

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            position += 1
            continue

        if len(current) + len(sent) <= chunk_size:
            if not current:
                current_start = position
            current += sent
        else:
            if current.strip():
                chunks.append({"text": current.strip(), "start": current_start})
            current = sent
            current_start = position

        position += len(sent) + 1

    if current.strip():
        chunks.append({"text": current.strip(), "start": current_start})

    return chunks


def _extract_text_from_pdf(filepath: Path) -> str:
    """从 PDF 中提取文本"""
    import fitz

    doc = fitz.open(str(filepath))
    full_text = []
    for page_num, page in enumerate(doc):
        text = page.get_text()
        if text.strip():
            full_text.append(f"[第{page_num + 1}页]\n{text}")
    doc.close()
    return "\n\n".join(full_text)


def _extract_text_from_txt(filepath: Path) -> str:
    """从 TXT 文件中读取文本"""
    for encoding in ["utf-8", "gbk", "gb2312", "latin-1"]:
        try:
            return filepath.read_text(encoding=encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return filepath.read_text(encoding="utf-8", errors="replace")


def _extract_text_from_md(filepath: Path) -> str:
    """从 Markdown 文件中读取文本（去除部分格式标记）"""
    text = _extract_text_from_txt(filepath)
    # 去掉图片链接 ![...](...)，保留文字
    text = re.sub(r"!\[.*?\]\(.*?\)", "[图片]", text)
    # 去掉链接格式 [...](...)，保留文字
    text = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", text)
    # 去掉代码块标记
    text = re.sub(r"```.*?\n", "", text)
    text = text.replace("```", "")
    # 去掉过多 # 标记
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    # 去掉水平线
    text = re.sub(r"^-{3,}$", "", text, flags=re.MULTILINE)
    return text


def _extract_text_from_docx(filepath: Path) -> str:
    """从 DOCX 文件中提取文本"""
    from docx import Document

    doc = Document(str(filepath))
    full_text = []
    for para in doc.paragraphs:
        if para.text.strip():
            full_text.append(para.text)
    # 也提取表格中的内容
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text for cell in row.cells if cell.text.strip())
            if row_text.strip():
                full_text.append(row_text)
    return "\n\n".join(full_text)


def _extract_text(filepath: Path) -> str:
    """根据文件后缀选择对应的文本提取器"""
    suffix = filepath.suffix.lower()
    extractors = {
        ".pdf": _extract_text_from_pdf,
        ".txt": _extract_text_from_txt,
        ".md": _extract_text_from_md,
        ".docx": _extract_text_from_docx,
    }
    extractor = extractors.get(suffix)
    if extractor is None:
        raise ValueError(f"不支持的文件格式: {suffix}，支持: {SUPPORTED_SUFFIXES}")
    return extractor(filepath)


def upload_and_index(filepath: str) -> str:
    """
    上传文档到 docs/ 目录并建立索引。
    - 如果文件已在 docs/ 下，直接索引
    - 否则复制到 docs/ 后再索引
    """
    src_path = Path(filepath).resolve()

    if not src_path.exists():
        return f"❌ 文件不存在: {filepath}"

    suffix = src_path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        return f"❌ 不支持的文件格式: {suffix}\n   支持的格式: {', '.join(sorted(SUPPORTED_SUFFIXES))}"

    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # 如果文件不在 docs/ 下，复制过去
    dest_path = DOCS_DIR / src_path.name
    try:
        if src_path.parent != DOCS_DIR.resolve():
            shutil.copy2(str(src_path), str(dest_path))
            print(f"  [COPY] 已复制到: docs/{src_path.name}")
        else:
            dest_path = src_path
    except shutil.SameFileError:
        dest_path = src_path

    # 对该文件建立索引
    collection = _get_collection()
    file_hash = _get_file_hash(dest_path)

    # 删除该文件的旧索引
    try:
        existing = collection.get()
        if existing and existing.get("metadatas"):
            ids_to_delete = [
                existing["ids"][i]
                for i, meta in enumerate(existing["metadatas"])
                if meta and meta.get("file_hash") == file_hash
            ]
            if ids_to_delete:
                collection.delete(ids=ids_to_delete)
    except Exception:
        pass

    print(f"  [INDEX] 索引中: {dest_path.name}")

    text = _extract_text(dest_path)
    chunks = _chunk_text(text, chunk_size=500, overlap=100)

    indexed = 0
    for i, chunk in enumerate(chunks):
        try:
            embedding = _get_embedding(chunk["text"])
            chunk_id = f"{file_hash}_{i}"
            collection.upsert(
                ids=[chunk_id],
                embeddings=[embedding],
                documents=[chunk["text"]],
                metadatas=[{
                    "file_name": dest_path.name,
                    "file_hash": file_hash,
                    "chunk_index": i,
                    "char_start": chunk["start"],
                    "source": f"{dest_path.name} (chunk {i})",
                }],
            )
            indexed += 1
        except Exception as e:
            print(f"    [WARN] chunk {i} 索引失败: {e}")

    file_size_kb = dest_path.stat().st_size / 1024
    return (
        f"✅ 文档上传并索引成功！\n"
        f"📁 文件: docs/{dest_path.name}\n"
        f"📦 大小: {file_size_kb:.1f} KB\n"
        f"🧩 切分为 {indexed} 个片段\n"
        f"💡 现在可以向我提问关于该文档的问题了"
    )


def build_index(force: bool = False) -> str:
    """扫描 docs/ 目录，对 PDF 建立向量索引"""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # 扫描所有支持的文件格式
    all_files = []
    for suffix in SUPPORTED_SUFFIXES:
        all_files.extend(DOCS_DIR.glob(f"*{suffix}"))

    if not all_files:
        return f"📭 docs/ 目录中没有文档，请先放入文件。\n   支持格式: {', '.join(sorted(SUPPORTED_SUFFIXES))}"

    collection = _get_collection()

    # 获取已索引的文件 hash
    indexed_hashes = set()
    if not force:
        try:
            existing = collection.get()
            if existing and existing.get("metadatas"):
                for meta in existing["metadatas"]:
                    if meta and "file_hash" in meta:
                        indexed_hashes.add(meta["file_hash"])
        except Exception:
            pass

    new_count = 0
    skip_count = 0

    for file_path in all_files:
        file_hash = _get_file_hash(file_path)

        if file_hash in indexed_hashes and not force:
            skip_count += 1
            continue

        print(f"  [INDEX] 索引中: {file_path.name}")

        text = _extract_text(file_path)
        chunks = _chunk_text(text, chunk_size=500, overlap=100)

        for i, chunk in enumerate(chunks):
            try:
                embedding = _get_embedding(chunk["text"])
                chunk_id = f"{file_hash}_{i}"
                collection.upsert(
                    ids=[chunk_id],
                    embeddings=[embedding],
                    documents=[chunk["text"]],
                    metadatas=[{
                        "file_name": file_path.name,
                        "file_hash": file_hash,
                        "chunk_index": i,
                        "char_start": chunk["start"],
                        "source": f"{file_path.name} (chunk {i})",
                    }],
                )
            except Exception as e:
                print(f"    [WARN] chunk {i} 索引失败: {e}")

        new_count += 1

    if new_count == 0 and skip_count == 0:
        return f"📭 docs/ 目录中没有新的文档需要索引。\n   支持格式: {', '.join(sorted(SUPPORTED_SUFFIXES))}"
    elif new_count == 0:
        return f"✅ 所有 {skip_count} 个文档已是最新索引。"

    return f"✅ 索引完成: {new_count} 个新文件已索引，{skip_count} 个已跳过。"


def rag_search(query: str, top_k: int = 5) -> str:
    """在已索引的论文中搜索相关内容并生成回答"""
    api_key = os.getenv("API_KEY", "")
    base_url = os.getenv("BASE_URL", "")
    model = os.getenv("MODEL_NAME", "qwen-plus")

    if not api_key:
        return "❌ 请先在 .env 文件中配置 API_KEY"

    # 确保有索引
    collection = _get_collection()
    try:
        count = collection.count()
    except Exception:
        count = 0

    if count == 0:
        index_msg = build_index()
        if "没有文档" in index_msg:
            return f"📭 知识库为空。请先使用 /upload 上传文档，或将文件放入 docs/ 文件夹。"

    # 检索
    try:
        query_embedding = _get_embedding(query)
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
        )
    except Exception as e:
        return f"❌ 检索失败: {str(e)}"

    if not results or not results.get("documents") or not results["documents"][0]:
        return "📭 未在论文中找到与问题相关的内容。"

    contexts = []
    sources = set()
    for i, (doc, meta) in enumerate(zip(results["documents"][0], results["metadatas"][0]), 1):
        contexts.append(f"[片段{i} 来源:{meta.get('file_name', '?')}]\n{doc}")
        sources.add(meta.get("file_name", "?"))

    context_text = "\n\n---\n\n".join(contexts)

    # 调用 DeepSeek 生成回答
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key, base_url=base_url)

        messages = [
            {
                "role": "system",
                "content": "你是一个专业的科研助手。请根据提供的论文片段回答用户问题。回答要准确、专业、有条理。如果论文片段不足以回答，请诚实说明。在回答末尾注明引用的来源文件。",
            },
            {
                "role": "user",
                "content": f"论文片段：\n\n{context_text}\n\n问题：{query}\n\n请根据上述论文片段回答问题。",
            },
        ]

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.3,
            max_tokens=2000,
        )

        answer = response.choices[0].message.content
        answer += f"\n\n📚 参考来源: {', '.join(sorted(sources))}"
        return answer

    except Exception as e:
        return f"❌ 生成回答失败: {str(e)}"


def get_rag_function_def():
    return {
        "type": "function",
        "function": {
            "name": "rag_search",
            "description": "在本地论文知识库中搜索并回答学术问题。当用户询问论文内容、研究方法、创新点等需要查阅本地论文的问题时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "要查询的问题，例如 '这篇论文的创新点是什么' 或 '论文中用的什么数据集'",
                    },
                },
                "required": ["query"],
            },
        },
    }
