"""网页搜索工具 — 使用 Tavily Search API（专为 AI Agent 优化）"""

import os
from dotenv import load_dotenv

load_dotenv()


def get_search_function_def():
    return {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "搜索互联网获取最新信息、学术资料、技术文档。当需要查找最新研究进展、论文、实时信息或任何本地知识库没有的内容时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词。用中文或英文均可，学术内容建议中英文各搜一次",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "返回结果数量，默认8条",
                        "default": 8,
                    },
                },
                "required": ["query"],
            },
        },
    }


def web_search(query: str, max_results: int = 8) -> str:
    """使用 Tavily API 执行网页搜索"""
    api_key = os.getenv("TAVILY_API_KEY", "")

    if not api_key:
        return "❌ 请先在 .env 文件中配置 TAVILY_API_KEY"

    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=query,
            max_results=max_results,
            search_depth="advanced",
        )

        results = response.get("results", [])
        if not results:
            return f"🔍 搜索 '{query}' 未找到相关结果。"

        lines = [f"🔍 搜索 '{query}' 的结果 ({len(results)}条)：\n"]
        for i, r in enumerate(results, 1):
            title = r.get("title", "无标题")
            url = r.get("url", "")
            content = r.get("content", "")
            # 截断过长内容
            content = content[:250] + "..." if len(content) > 250 else content
            lines.append(f"{i}. **{title}**\n   {content}\n   🔗 {url}\n")

        return "\n".join(lines)

    except ImportError:
        return "❌ 请先安装 tavily-python: pip install tavily-python"
    except Exception as e:
        return f"❌ 搜索出错: {str(e)}"
