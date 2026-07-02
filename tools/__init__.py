"""工具注册模块 — 统一管理和注册所有工具"""

from .rag_tool import rag_search, build_index, get_rag_function_def
from .image_tool import generate_image, get_image_function_def
from .ppt_tool import generate_ppt, get_ppt_function_def
from .search_tool import web_search, get_search_function_def


def get_all_tool_definitions():
    """返回所有工具的 function calling 定义"""
    return [
        get_rag_function_def(),
        get_image_function_def(),
        get_ppt_function_def(),
        get_search_function_def(),
    ]


def get_all_tool_handlers():
    """返回工具名 → 处理函数的映射"""
    return {
        "rag_search": rag_search,
        "generate_image": generate_image,
        "generate_ppt": generate_ppt,
        "web_search": web_search,
    }
