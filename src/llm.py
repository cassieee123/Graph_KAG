import os
from typing import Tuple
from langchain_ollama import OllamaLLM
from langchain_openai import ChatOpenAI
from langchain_deepseek import ChatDeepSeek
from langchain_community.llms import Ollama  # 新增：导入Ollama
from dotenv import load_dotenv
from logger import *

load_dotenv()

def get_llm(model_version: str) -> Tuple[object, str]:
    """
    适配Ollama模型：如果是Ollama模型名，使用本地Ollama服务
    """
    # 判断是否为Ollama模型（通过模型名格式/前缀）
    if any(char in model_version for char in [":", "/"]) or model_version in ["qwen2:7b", "qwen2.5:32b", "deepseek-r1"]:
        # Ollama配置
        ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
        llm = ChatOpenAI(
            api_key="ollama",  # 占位符，Ollama不需要真实API Key
            base_url=ollama_base_url,
            model=model_version,  # 直接传递Ollama模型名
            temperature=0.7,
            max_tokens=4096,
            timeout=300  # 延长超时
        )
        return llm, model_version

    # 兼容传入 model=ollama 的场景，避免要求 OLLAMA_API_URL/OLLAMA_MODEL_NAME
    if model_version.lower() == "ollama":
        ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
        ollama_model_name = os.getenv("OLLAMA_MODEL_NAME", "qwen2.5:3b")  # 默认模型
        llm = ChatOpenAI(
            api_key="ollama",
            base_url=ollama_base_url,
            model=ollama_model_name,
            temperature=0.7,
            max_tokens=4096,
            timeout=300,
        )
        return llm, ollama_model_name

   # ========== 核心修复：正确定义prefix变量 ==========
    prefix = model_version.upper().replace('-', '_').replace('.', '_')
    logger.info(f"加载LLM模型，prefix: {prefix}")

    
    # 原有云端模型逻辑（保留，可选）
    model_name = os.getenv(f"{prefix}_MODEL_NAME")
    api_key = os.getenv(f"{prefix}_API_KEY")
    api_url = os.getenv(f"{prefix}_API_URL") or os.getenv(f"{prefix}_BASE_URL")

 

    if not model_name:
        raise ValueError(f"Missing environment variable: {prefix}_MODEL_NAME")
    if not api_key:
        raise ValueError(f"缺少环境变量：{prefix}_API_KEY")
    if not api_url:
        raise ValueError(f"缺少环境变量：{prefix}_API_URL（或 {prefix}_BASE_URL）")


    if "QWEN" in prefix:
        llm = ChatOpenAI(
            api_key=api_key,
            base_url=api_url,
            model=model_name,
            temperature=0.8
        )
    elif "DEEPSEEK" in prefix:
        llm = ChatDeepSeek(
            api_key=api_key,
            base_url=api_url,
            model=model_name,
            temperature=0.8
        )
    elif "DOUBAO" in prefix:
        llm = ChatOpenAI(
            api_key=api_key,
            base_url=api_url,
            model=model_name,
            temperature=0.8
        )
    else:
        llm = ChatOpenAI(
            api_key=api_key,
            base_url=api_url,
            model=model_name,
            temperature=0.8
        )

    logger.info(f"云端模型初始化: {model_version} -> {model_name}")
    return llm, model_name

# def get_llm(model_version: str):
#     llm = OllamaLLM(
#         model="qwen2:7b",
#         base_url="http://localhost:11434"
#     )
#     return llm, "qwen2:7b"

# def get_llm(model_version: str) -> Tuple[object, str]:
#     """
#     通用 LLM 加载器：支持本地Ollama + 远程API（Deepseek/Qwen/Doubao等）
#     - 本地模型：传入ollama模型名（如qwen2:7b、deepseek-r1）
#     - 远程模型：传入原版本名（如deepseek、qwen_plus、doubao）
#     """
#     if not model_version:
#         raise ValueError("模型版本不能为空，请检查环境变量设置")

        
    
#     # ===================== 新增：处理Ollama本地模型 =====================
#     # 判断是否是Ollama模型（简单规则：包含: 或 ollama前缀）
#     if ":" in model_version or model_version.lower().startswith("ollama_"):
#         # 清理模型名（如果有ollama_前缀则去掉）
#         ollama_model_name = model_version.replace("ollama_", "") if model_version.startswith("ollama_") else model_version
#         # 从环境变量读取Ollama地址（默认localhost:11434）
#         ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        
#         llm = Ollama(
#             model=ollama_model_name,
#             base_url=ollama_base_url,
#             temperature=0.1,  # 问答场景建议低温度，生成场景可调高
#             num_ctx=8192,     # 上下文窗口大小（根据模型支持调整）
#         )
#         logger.info(f"Ollama本地模型初始化成功: {ollama_model_name}")
#         return llm, ollama_model_name
    
#     # ===================== 原有远程模型逻辑（保留不变） =====================
#     prefix = model_version.upper().replace('-', '_').replace('.', '_')

#     model_name = os.getenv(f"{prefix}_MODEL_NAME")
#     api_key = os.getenv(f"{prefix}_API_KEY")
#     api_url = os.getenv(f"{prefix}_API_URL")

#     if not model_name:
#         raise ValueError(f"Missing environment variable: {prefix}_MODEL_NAME")

#     if "QWEN" in prefix:
#         llm = ChatOpenAI(
#             api_key=api_key,
#             base_url=api_url,
#             model=model_name,
#             temperature=0.8
#         )
#     elif "DEEPSEEK" in prefix:
#         llm = ChatDeepSeek(
#             api_key=api_key,
#             base_url=api_url,
#             model=model_name,
#             temperature=0.8
#         )
#     elif "DOUBAO" in prefix:
#         llm = ChatOpenAI(
#             api_key=api_key,
#             base_url=api_url,
#             model=model_name,
#             temperature=0.8
#         )
#     else:
#         llm = ChatOpenAI(
#             api_key=api_key,
#             base_url=api_url,
#             model=model_name,
#             temperature=0.8
#         )

#     logger.info(f"远程模型初始化成功: {model_version} -> {model_name}")
#     return llm, model_name

# # 测试代码（可选）
# # if __name__ == '__main__':
# #     # 测试本地Ollama模型
# #     llm, name = get_llm("qwen2:7b")
# #     print(f"本地模型: {name}")
# #     print(llm.invoke("你好，测试一下"))
    
# #     # 测试原有远程模型（保留）
# #     # llm, name = get_llm("qwen_plus")
# #     # print(f"远程模型: {name}")
# #     # print(llm.invoke("你好，测试一下"))
