# from typing import Tuple
# from openai import OpenAI
# import hashlib
# import os
# import json
# from typing import Dict, Any
# # 注意：如果没有logger模块，先注释掉，或替换成print
# # from logger import logger
# from modelscope import snapshot_download
# from langchain_openai import OpenAIEmbeddings
# from langchain_community.embeddings.sentence_transformer import SentenceTransformerEmbeddings
# from langchain_huggingface import HuggingFaceEmbeddings
# from langchain_community.embeddings.ollama import OllamaEmbeddings

# from langchain_neo4j import Neo4jGraph

# from dotenv import load_dotenv
# load_dotenv()

# # # 加载环境变量（修正拼写错误：EMBEDDINNG → EMBEDDING）
# # EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL_NAME', "all-MiniLM-L6-v2")
# # # 修正环境变量名拼写错误！
# # EMBEDDING_LOCAL_PATH = os.getenv("EMBEDDING_LOCAL_PATH", "/home/songbenxin/models")  

# # 使用本地 Ollama bge-m3:latest 作为嵌入模型
# EMBEDDING_MODEL = "ollama/bge-m3:latest"
# EMBEDDING_LOCAL_PATH = None  # 本地模型路径不用了

# # 缓存字典
# _embedding_model_cache = {}

# def clean_api_response(response: str, api_type: str) -> str:
#     """清理API响应"""
#     if api_type == "DeepSeek":
#         return response.replace("<｜end of sentence｜>", "").strip()
#     return response.strip()

# # 组合 URI 和文件名，生成哈希名
# def create_folder_name_hashed(file_name):
#     unique_string = f"{file_name}"
#     hashed_name = hashlib.sha256(unique_string.encode()).hexdigest()[:16]  # 取前 16 位，防止过长
#     return hashed_name

# # 格式化时间
# def formatted_time(current_time):
#     return current_time.strftime('%Y-%m-%d %H:%M:%S %Z')

# #设置本地缓存
# def get_cache_dir():
#     cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cache')
#     if not os.path.exists(cache_dir):
#         os.makedirs(cache_dir)
#     return cache_dir

# #保存数据
# def save_processed_data(data: Dict[str, Any], file_name: str):
#     cache_file = os.path.join(get_cache_dir(), file_name)
#     with open(cache_file, 'w', encoding='utf-8') as f:
#         json.dump(data, f, ensure_ascii=False, indent=2)

# #读取数据
# def load_processed_data(file_name: str):
#     cache_file = os.path.join(get_cache_dir(), file_name)
#     if os.path.exists(cache_file):
#         with open(cache_file, 'r', encoding='utf-8') as f:
#             return json.load(f)
#     return {}

# def get_neo4j_connection(url, username, password):
#     graph = Neo4jGraph(url=url, username=username, password=password, refresh_schema=False, sanitize=True)
#     return graph


# # def load_embedding_model(embedding_model_name=None):
# #     """
# #     加载本地Embedding模型，彻底禁用联网
# #     :param embedding_model_name: 模型名或本地路径，默认使用.env中的配置
# #     :return: (embeddings实例, 向量维度)
# #     """
# #     # 1. 优先使用传入的模型名，否则用环境变量
# #     if not embedding_model_name:
# #         embedding_model_name = EMBEDDING_MODEL
    
# #     # 2. 缓存命中，直接返回
# #     if embedding_model_name in _embedding_model_cache:
# #         # print(f"✅ 使用缓存的Embedding模型: {embedding_model_name}")
# #         return _embedding_model_cache[embedding_model_name]
    
# #     # 3. 处理OpenAI情况
# #     if embedding_model_name == "openai":
# #         embeddings = OpenAIEmbeddings()
# #         dimension = 1536
# #         # logger.info(f"Embedding: Using OpenAI Embeddings , Dimension:{dimension}")
# #         print(f"✅ Embedding: Using OpenAI Embeddings , Dimension:{dimension}")
    
# #     # 4. 处理本地模型（核心逻辑）
# #     else:
# #         # 拼接本地模型完整路径
# #         local_model_path = os.path.join(EMBEDDING_LOCAL_PATH, embedding_model_name)
        
# #         # 检查本地模型路径是否存在
# #         if not os.path.exists(local_model_path):
# #             raise FileNotFoundError(
# #                 f"❌ 本地模型路径不存在: {local_model_path}\n"
# #                 f"请确认模型已上传到: {EMBEDDING_LOCAL_PATH}/{embedding_model_name}"
# #             )
        
# #         # 加载本地模型（禁用联网 + 指定GPU/CPU）
# #         try:
# #             embeddings = HuggingFaceEmbeddings(
# #                 model_name=local_model_path,  # 本地模型完整路径
# #                 model_kwargs={
# #                     "device": "cuda" if os.environ.get("CUDA_VISIBLE_DEVICES") else "cpu",  # 自动识别GPU/CPU
# #                     "local_files_only": True,  # 🔥 核心：禁止任何联网请求
# #                     "trust_remote_code": True  # 兼容部分模型
# #                 },
# #                 encode_kwargs={
# #                     "normalize_embeddings": True  # 归一化向量，提升检索效果
# #                 }
# #             )
            
# #             # 验证模型并获取维度
# #             test_text = "测试文本"
# #             embedding_vector = embeddings.embed_query(test_text)
# #             dimension = len(embedding_vector)
            
# #             # logger.info(f"✅ Embedding: {embedding_model_name} 加载成功, 路径: {local_model_path}, 维度:{dimension}")
# #             print(f"✅ Embedding: {embedding_model_name} 加载成功, 路径: {local_model_path}, 维度:{dimension}")
        
# #         except Exception as e:
# #             # 兜底方案：使用SentenceTransformer加载（兼容旧版）
# #             # logger.warning(f"❌ HuggingFaceEmbeddings加载失败: {str(e)}, 尝试使用SentenceTransformer加载")
# #             print(f"❌ HuggingFaceEmbeddings加载失败: {str(e)}, 尝试使用SentenceTransformer加载")
# #             embeddings = SentenceTransformerEmbeddings(
# #                 model_name=local_model_path,
# #                 model_kwargs={
# #                     "device": "cuda" if os.environ.get("CUDA_VISIBLE_DEVICES") else "cpu",
# #                     "local_files_only": True
# #                 }
# #             )
# #             dimension = 384
# #             # logger.info(f"✅ Embedding: 使用SentenceTransformer加载成功, 维度:{dimension}")
# #             print(f"✅ Embedding: 使用SentenceTransformer加载成功, 维度:{dimension}")
    
# #     # 5. 存入缓存
# #     _embedding_model_cache[embedding_model_name] = (embeddings, dimension)
# #     return embeddings, dimension



# # ======================= 核心函数我帮你改好了 =======================
# def load_embedding_model(embedding_model_name=None):
#     if not embedding_model_name:
#         embedding_model_name = EMBEDDING_MODEL

#     if embedding_model_name in _embedding_model_cache:
#         return _embedding_model_cache[embedding_model_name]

#     # 1. OpenAI
#     if embedding_model_name == "openai":
#         embeddings = OpenAIEmbeddings()
#         dimension = 1536
#         print(f"✅ OpenAI Embedding 加载成功，维度：{dimension}")

#     # 2. 支持 Ollama bge-m3:latest
#     elif embedding_model_name.startswith("bge-m3"):
#         embeddings = OllamaEmbeddings(
#             model=embedding_model_name,
#             base_url="http://localhost:11434"
#         )
#         dimension = 1024  # bge-m3 固定维度
#         print(f"✅ Ollama {embedding_model_name} 加载成功，维度：{dimension}")

#     # 3. 原来的本地模型逻辑（保留兼容）
#     else:
#         local_model_path = os.path.join(EMBEDDING_LOCAL_PATH, embedding_model_name)
#         if not os.path.exists(local_model_path):
#             raise FileNotFoundError(f"模型不存在：{local_model_path}")

#         try:
#             embeddings = HuggingFaceEmbeddings(
#                 model_name=local_model_path,
#                 model_kwargs={
#                     "device": "cuda" if os.environ.get("CUDA_VISIBLE_DEVICES") else "cpu",
#                     "local_files_only": True,
#                 },
#                 encode_kwargs={"normalize_embeddings": True}
#             )
#             dimension = len(embeddings.embed_query("test"))
#         except:
#             embeddings = SentenceTransformerEmbeddings(model_name=local_model_path)
#             dimension = 384

#     _embedding_model_cache[embedding_model_name] = (embeddings, dimension)
#     return embeddings, dimension


from typing import Tuple, Dict, Any
from openai import OpenAI
import hashlib
import os
import json

from langchain_ollama import OllamaEmbeddings
from langchain_openai import OpenAIEmbeddings
from langchain_community.embeddings.sentence_transformer import SentenceTransformerEmbeddings
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.embeddings.ollama import OllamaEmbeddings
from langchain_neo4j import Neo4jGraph
from dotenv import load_dotenv

load_dotenv()

# =========================
# 环境变量读取
# =========================
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL_NAME", "bge-m3:latest").strip().strip('"')
EMBEDDING_TYPE = os.getenv("EMBEDDING_TYPE", "ollama").strip().lower()
EMBEDDING_LOCAL_PATH = os.getenv("EMBEDDING_LOCAL_PATH", "/home/songbenxin/models")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

# 缓存字典
_embedding_model_cache = {}


def clean_api_response(response: str, api_type: str) -> str:
    """清理API响应"""
    if api_type == "DeepSeek":
        return response.replace("<｜end of sentence｜>", "").strip()
    return response.strip()


def create_folder_name_hashed(file_name):
    """组合文件名生成哈希名"""
    unique_string = f"{file_name}"
    hashed_name = hashlib.sha256(unique_string.encode()).hexdigest()[:16]
    return hashed_name


def formatted_time(current_time):
    """格式化时间"""
    return current_time.strftime('%Y-%m-%d %H:%M:%S %Z')


def get_cache_dir():
    """设置本地缓存目录"""
    cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cache')
    if not os.path.exists(cache_dir):
        os.makedirs(cache_dir)
    return cache_dir


def save_processed_data(data: Dict[str, Any], file_name: str):
    """保存数据"""
    cache_file = os.path.join(get_cache_dir(), file_name)
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_processed_data(file_name: str):
    """读取缓存数据"""
    cache_file = os.path.join(get_cache_dir(), file_name)
    if os.path.exists(cache_file):
        with open(cache_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def get_neo4j_connection(url, username, password):
    """获取 Neo4j 连接"""
    graph = Neo4jGraph(
        url=url,
        username=username,
        password=password,
        refresh_schema=False,
        sanitize=True
    )
    return graph


# =========================
# 核心：统一 Embedding 加载函数
# =========================
def load_embedding_model(embedding_model_name=None):
    """
    加载 Embedding 模型
    支持：
    1. OpenAI
    2. Ollama
    3. 本地 HuggingFace / SentenceTransformer
    返回：
        (embeddings实例, 向量维度)
    """
    if not embedding_model_name:
        embedding_model_name = EMBEDDING_MODEL

    cache_key = f"{EMBEDDING_TYPE}:{embedding_model_name}"

    if cache_key in _embedding_model_cache:
        return _embedding_model_cache[cache_key]

    print(f"🔍 当前 Embedding 配置 -> TYPE: {EMBEDDING_TYPE}, MODEL: {embedding_model_name}")

    # =========================
    # 1. OpenAI Embedding
    # =========================
    if EMBEDDING_TYPE == "openai" or embedding_model_name == "openai":
        embeddings = OpenAIEmbeddings()
        dimension = 1536
        print(f"✅ OpenAI Embedding 加载成功，维度：{dimension}")

    # =========================
    # 2. Ollama Embedding
    # =========================
    elif EMBEDDING_TYPE == "ollama":
        if embedding_model_name.startswith("ollama/"):
            embedding_model_name = embedding_model_name.replace("ollama/", "", 1)

        embeddings = OllamaEmbeddings(
            model=embedding_model_name,
            base_url=OLLAMA_BASE_URL,
        )

        test_vec = embeddings.embed_query("测试")
        dimension = len(test_vec)

        print(f"✅ Ollama Embedding 加载成功")
        print(f"   模型: {embedding_model_name}")
        print(f"   地址: {OLLAMA_BASE_URL}")
        print(f"   维度: {dimension}")  

    # =========================
    # 3. 本地 HuggingFace Embedding
    # =========================
    else:
        if not EMBEDDING_LOCAL_PATH:
            raise ValueError("❌ EMBEDDING_LOCAL_PATH 未配置，请检查 .env")

        local_model_path = os.path.join(EMBEDDING_LOCAL_PATH, embedding_model_name)

        if not os.path.exists(local_model_path):
            raise FileNotFoundError(f"❌ 本地模型不存在：{local_model_path}")

        try:
            embeddings = HuggingFaceEmbeddings(
                model_name=local_model_path,
                model_kwargs={
                    "device": "cuda" if os.environ.get("CUDA_VISIBLE_DEVICES") else "cpu",
                    "local_files_only": True,
                },
                encode_kwargs={"normalize_embeddings": True}
            )
            test_vec = embeddings.embed_query("test")
            dimension = len(test_vec)
            print(f"✅ 本地 HuggingFace Embedding 加载成功")
            print(f"   路径: {local_model_path}")
            print(f"   维度: {dimension}")

        except Exception as e:
            print(f"⚠️ HuggingFaceEmbeddings 加载失败，尝试 SentenceTransformer：{e}")
            embeddings = SentenceTransformerEmbeddings(model_name=local_model_path)
            test_vec = embeddings.embed_query("test")
            dimension = len(test_vec)
            print(f"✅ SentenceTransformer Embedding 加载成功")
            print(f"   路径: {local_model_path}")
            print(f"   维度: {dimension}")

    _embedding_model_cache[cache_key] = (embeddings, dimension)
    return embeddings, dimension