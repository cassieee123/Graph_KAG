# from logger import *
# from langchain_experimental.graph_transformers import LLMGraphTransformer
# from langchain_core.documents import Document
# from langchain_core.language_models import BaseLanguageModel
# from langchain_neo4j import Neo4jGraph
# from typing import List, Dict, Any, Optional, Set, Tuple
# import asyncio
# import json
# import os
# import random
# from datetime import datetime
# from langchain_community.graphs.graph_document import Node, Relationship
# from document_loader import DocumentLoader
# from shared.prompts import GRAPH_PROMPT
# from shared.prompts import GRAPH_PROMPT_COMMON



# def ensure_vector_indexes(graph, dimension: int):
#     """
#     确保Neo4j数据库中创建了必要的向量索引
    
#     Args:
#         graph: Neo4j图数据库连接
#         dimension: 向量维度
#     """
#     try:
#         # 检查并创建Chunk节点的向量索引
#         create_chunk_index_query = """
#         CREATE VECTOR INDEX chunk_embedding_index IF NOT EXISTS
#         FOR (c:Chunk)
#         ON (c.embedding)
#         OPTIONS {
#             indexConfig: {
#                 `vector.dimensions`: $dimension,
#                 `vector.similarity_function`: 'cosine'
#             }
#         }
#         """
#         graph.query(create_chunk_index_query, {"dimension": dimension})
        
#         # 检查并创建Entity节点的向量索引
#         create_entity_index_query = """
#         CREATE VECTOR INDEX entity_embedding_index IF NOT EXISTS
#         FOR (e:__Entity__)
#         ON (e.embedding)
#         OPTIONS {
#             indexConfig: {
#                 `vector.dimensions`: $dimension,
#                 `vector.similarity_function`: 'cosine'
#             }
#         }
#         """
#         graph.query(create_entity_index_query, {"dimension": dimension})
        
#         logger.info("向量索引创建成功")
#     except Exception as e:
#         logger.error(f"创建向量索引失败: {e}")
#         raise

# def create_graph_transformer(
#     llm: BaseLanguageModel,
#     allowed_nodes: Optional[List[str]] = None,
#     allowed_relationships: Optional[List[str]] = None,
# ) -> LLMGraphTransformer:
#     """
#     创建知识图谱转换器
#     """
#     try:
#         # 创建转换器 - 移除allowed_nodes和allowed_relationships参数
#         transformer = LLMGraphTransformer(
#             llm=llm,
#             prompt=GRAPH_PROMPT,
#             allowed_nodes=allowed_nodes,
#             allowed_relationships=allowed_relationships,
#             # ignore_tool_usage=True,
#             strict_mode=True
#         )
        
#         return transformer
        
#     except Exception as e:
#         logger.error(f"创建图转换器失败: {e}")
#         raise

# async def generate_graph(
#     llm: BaseLanguageModel,
#     content: str,
#     graph: Neo4jGraph,
#     embedding_function: Any,
#     chunk_id: str
# ) -> Dict[str, Any]:
#     """
#     使用LLM从文本内容生成知识图谱
#     """
#     try:
#         logger.info(f"===== 开始处理Chunk: {chunk_id}，内容长度: {len(content)} =====")  # 新增
        
#         # 1. 创建图转换器
#         llm_transformer = create_graph_transformer(llm)
#         logger.info("图转换器创建成功")  # 新增
        
#         # 2. 将文本转换为Document对象
#         documents = [Document(page_content=content)]
#         logger.info(f"Document对象创建完成，内容: {content[:50]}...")  # 新增
        
#         # 3. 将文本转换为图文档（增加超时重试，缓解Request timed out）
#         graph_timeout_seconds = int(os.getenv("GRAPH_LLM_TIMEOUT", "900"))
#         max_retries = int(os.getenv("GRAPH_LLM_MAX_RETRIES", "3"))
#         retry_base_delay = float(os.getenv("GRAPH_LLM_RETRY_BASE_DELAY", "2"))

#         graph_documents = None
#         last_error = None
#         for attempt in range(1, max_retries + 1):
#             try:
#                 logger.info(
#                     "开始调用LLM转换为图文档..."
#                     f" chunk={chunk_id}, attempt={attempt}/{max_retries}, timeout={graph_timeout_seconds}s"
#                 )
#                 graph_documents = await asyncio.wait_for(
#                     asyncio.to_thread(llm_transformer.convert_to_graph_documents, documents),
#                     timeout=graph_timeout_seconds,
#                 )
#                 logger.info(f"图文档转换完成，数量: {len(graph_documents) if graph_documents else 0}")
#                 break
#             except asyncio.TimeoutError as e:
#                 last_error = e
#                 logger.warning(f"转换图文档超时: chunk={chunk_id}, attempt={attempt}/{max_retries}")
#             except Exception as e:
#                 last_error = e
#                 logger.warning(f"转换图文档失败: chunk={chunk_id}, attempt={attempt}/{max_retries}, err={e}")

#             if attempt < max_retries:
#                 # 指数退避 + 轻微随机抖动，减少并发请求打爆LLM服务
#                 sleep_seconds = (retry_base_delay * (2 ** (attempt - 1))) + random.uniform(0, 0.5)
#                 await asyncio.sleep(sleep_seconds)

#         if graph_documents is None:
#             # 兜底：把内容再切小后串行转换，降低单次请求复杂度
#             segment_chars = int(os.getenv("GRAPH_LLM_SEGMENT_CHARS", "300"))
#             content_segments = [
#                 content[i : i + segment_chars]
#                 for i in range(0, len(content), segment_chars)
#                 if content[i : i + segment_chars].strip()
#             ]

#             if len(content_segments) > 1:
#                 logger.warning(
#                     f"进入分段兜底转换: chunk={chunk_id}, segments={len(content_segments)}, segment_chars={segment_chars}"
#                 )
#                 graph_documents = []
#                 for idx, segment in enumerate(content_segments, start=1):
#                     try:
#                         seg_docs = [Document(page_content=segment)]
#                         seg_graph_docs = await asyncio.wait_for(
#                             asyncio.to_thread(llm_transformer.convert_to_graph_documents, seg_docs),
#                             timeout=graph_timeout_seconds,
#                         )
#                         if seg_graph_docs:
#                             graph_documents.extend(seg_graph_docs)
#                         logger.info(
#                             f"分段转换成功: chunk={chunk_id}, segment={idx}/{len(content_segments)}"
#                         )
#                     except Exception as seg_err:
#                         logger.warning(
#                             f"分段转换失败: chunk={chunk_id}, segment={idx}/{len(content_segments)}, err={seg_err}"
#                         )

#             if not graph_documents:
#                 logger.error(f"转换图文档失败: {last_error}")
#                 return {"error": f"转换图文档失败: {str(last_error)}"}
        
#         if not graph_documents:
#             logger.warning(f"Chunk {chunk_id} 未生成任何图文档")  # 新增
#             return {"error": "未能生成图数据"}
        
#         total_nodes = sum(len(doc.nodes) for doc in graph_documents)
#         total_rels = sum(len(doc.relationships) for doc in graph_documents)

#         # 处理节点
#         logger.info(f"开始处理节点，节点总数: {total_nodes}")
#         for graph_doc in graph_documents:
#             for node in graph_doc.nodes:

#                 # ====================== 核心过滤：纯数字ID直接跳过 ======================
#                 node_id_str = str(node.id).strip()
#                 if node_id_str.isdigit():
#                     logger.warning(f"跳过纯数字ID节点: {node.id} (type: {node.type})")
#                     continue  # 不创建、直接跳过
#                 # =====================================================================


#                 logger.info(f"处理节点: {node.id} ({node.type})")
#                 # 计算节点嵌入
#                 try:
#                     node_embedding = embedding_function.embed_query(node.id)
#                     logger.info(f"节点 {node.id} 嵌入计算完成，维度: {len(node_embedding)}")
#                 except AttributeError:
#                     try:
#                         node_embedding = embedding_function.encode(node.id)
#                         logger.info(f"节点 {node.id} 嵌入计算完成（encode方式），维度: {len(node_embedding)}")
#                     except AttributeError:
#                         node_embedding = embedding_function(node.id)
#                         logger.info(f"节点 {node.id} 嵌入计算完成（直接调用），维度: {len(node_embedding)}")

#                 # 创建或更新节点
#                 create_node_query = """
#                 MERGE (e:__Entity__ {id: $id})
#                 SET e.name = $id,
#                     e.type = $type,
#                     e.embedding = $embedding,
#                     e.description = $description
#                 WITH e
#                 CALL apoc.create.addLabels(e, [$type]) YIELD node
#                 RETURN node
#                 """

#                 # create_node_query = """
#                 #     MERGE (e:__Entity__ {id: $id})
#                 #     SET e.type = $type,
#                 #         e.embedding = $embedding,
#                 #         e.description = $description,
#                 #         // 核心：自动判断 有汉字用type，无汉字用id
#                 #         e.name = CASE 
#                 #             WHEN $type =~ '.*[\\u4e00-\\u9fa5]+.*' THEN $type 
#                 #             ELSE $id 
#                 #         END
#                 #     WITH e
#                 #     CALL apoc.create.addLabels(e, [$type]) YIELD node
#                 #     RETURN node
#                 # """

#                 try:
#                     node_type = str(node.type) if node.type else "Unknown"
#                     graph.query(create_node_query, {
#                         "id": node.id,
#                         "type": node_type,
#                         "embedding": node_embedding,
#                         "description": node.properties.get("description", "")
#                     })
#                     logger.info(f"成功创建节点: {node.id} (标签: __Entity__, {node_type})")
#                 except Exception as e:
#                     logger.error(f"创建节点失败: {node.id}, 错误: {e}")
#                     continue

#                 # 创建Chunk与Entity的关系
#                 create_chunk_entity_relation_query = """
#                 MATCH (c:Chunk {id: $chunk_id})
#                 MATCH (e:__Entity__ {id: $entity_id})
#                 MERGE (c)-[:HAS_ENTITY]->(e)
#                 """
#                 try:
#                     graph.query(create_chunk_entity_relation_query, {
#                         "chunk_id": chunk_id,
#                         "entity_id": node.id
#                     })
#                     logger.info(f"成功创建Chunk-Entity关系: {chunk_id} -[:HAS_ENTITY]-> {node.id}")
#                 except Exception as e:
#                     logger.error(f"创建Chunk-Entity关系失败: {chunk_id} -[:HAS_ENTITY]-> {node.id}, 错误: {e}")
#                     continue

#         # 处理关系
#         logger.info(f"开始处理关系，关系总数: {total_rels}")
#         for graph_doc in graph_documents:
#             for rel in graph_doc.relationships:
#                 source_id = rel.source.id
#                 target_id = rel.target.id
#                 rel_type = rel.type
#                 rel_properties = rel.properties or {}

#                 logger.info(f"处理关系: {source_id} -[{rel_type}]-> {target_id}")
#                 # 创建关系
#                 create_relation_query = """
#                 MATCH (source:__Entity__ {id: $source_id})
#                 MATCH (target:__Entity__ {id: $target_id})
#                 CALL apoc.create.relationship(source, $rel_type, $properties, target) YIELD rel
#                 RETURN rel
#                 """
#                 try:
#                     graph.query(create_relation_query, {
#                         "source_id": source_id,
#                         "target_id": target_id,
#                         "rel_type": rel_type,
#                         "properties": rel_properties
#                     })
#                     logger.info(f"成功创建关系: {source_id} -[{rel_type}]-> {target_id}")
#                 except Exception as e:
#                     logger.error(f"创建关系失败: {source_id} -[{rel_type}]-> {target_id}, 错误: {e}")
#                     continue
        
#         logger.info(f"===== Chunk {chunk_id} 图生成完成 =====")  # 新增
#         return {"status": "success", "message": "知识图谱生成完成"}
        
#     except Exception as e:
#         logger.error(f"生成知识图谱时发生错误: {e}", exc_info=True)  # 新增exc_info=True，打印完整堆栈
#         return {"error": str(e)}


# async def generate_graph_data_from_llm(
#     llm: BaseLanguageModel,
#     fileName: str,
#     graph,
#     embedding_function,
#     dimension
# ) -> Dict[str, Any]:
#     """
#     从LLM生成知识图谱数据

#     generate_graph_data_from_llm
#     ├── 从Neo4j获取文档的Chunk
#     ├── 对每个Chunk异步调用generate_graph
#     └── 合并所有图数据并返回
#     """
#     try:
#         # 1. 从Neo4j获取文档的所有Chunk
#         get_chunks_query = """
#         MATCH (d:Document {fileName: $fileName})<-[:PART_OF]-(c:Chunk)
#         RETURN c.id AS chunk_id, c.text AS text
#         """
#         chunks = graph.query(get_chunks_query, {"fileName": fileName})
#         if not chunks:
#             return {"error": f"未找到文件 '{fileName}' 的任何Chunk"}

#         # 2. 对每个Chunk异步生成知识图谱（限制并发，避免LLM请求超时）
#         max_concurrency = int(os.getenv("GRAPH_LLM_MAX_CONCURRENCY", "2"))
#         semaphore = asyncio.Semaphore(max_concurrency)

#         async def _run_with_limit(chunk: Dict[str, Any]) -> Dict[str, Any]:
#             async with semaphore:
#                 return await generate_graph(
#                     llm=llm,
#                     content=chunk["text"],
#                     graph=graph,
#                     embedding_function=embedding_function,
#                     chunk_id=chunk["chunk_id"],
#                 )

#         tasks = [_run_with_limit(chunk) for chunk in chunks]
#         results = await asyncio.gather(*tasks, return_exceptions=True)

#         # 3. 检查是否有任务失败
#         errors = [res for res in results if isinstance(res, Exception) or (isinstance(res, dict) and res.get('error'))]
#         if errors:
#             error_messages = []
#             for error in errors:
#                 if isinstance(error, Exception):
#                     error_messages.append(str(error))
#                 else:
#                     error_messages.append(error.get('error'))
#             logger.error(f"生成知识图谱时发生错误: {'; '.join(error_messages)}")
#             return {"error": f"生成部分图谱时出错: {'; '.join(error_messages)}"}

#         # 4. 合并所有图数据（如果需要返回聚合结果）
#         # 在当前实现中，每个generate_graph调用都直接修改数据库，
#         # 因此我们只需要确认所有任务都成功完成。

#         ensure_vector_indexes(graph, dimension)

#         return {"status": "success", "message": f"文件'{fileName}'的知识图谱生成完成"}
        
#     except Exception as e:
#         logger.error(f"生成知识图谱数据时发生严重错误: {e}")
#         return {"error": str(e)}

# def generate_graph_statistics(graph_data: Dict[str, Any]) -> Dict[str, Any]:
#     """
#     生成图数据统计信息
    
#     Args:
#         graph_data: 图数据字典
    
#     Returns:
#         统计信息字典
#     """
#     try:
#         node_types = {}
#         relationship_types = {}

#         # 统计节点类型
#         for node in graph_data["nodes"]:
#             node_type = node["type"]
#             node_types[node_type] = node_types.get(node_type, 0) + 1

#         # 统计关系类型
#         for rel in graph_data["relationships"]:
#             rel_type = rel["type"]
#             relationship_types[rel_type] = relationship_types.get(rel_type, 0) + 1

#         return {
#             "total_nodes": len(graph_data["nodes"]),
#             "total_relationships": len(graph_data["relationships"]),
#             "node_types": node_types,
#             "relationship_types": relationship_types,
#             "timestamp": datetime.now().isoformat()
#         }
#     except Exception as e:
#         logger.error(f"生成图统计信息失败: {e}")
#         return {}
from logger import *
from langchain_experimental.graph_transformers import LLMGraphTransformer
from langchain_core.documents import Document
from langchain_core.language_models import BaseLanguageModel
from langchain_neo4j import Neo4jGraph
from typing import List, Dict, Any, Optional
import asyncio
import os
import random
import re
from datetime import datetime

from document_loader import DocumentLoader
from shared.prompts import GRAPH_PROMPT
from shared.prompts import GRAPH_PROMPT_COMMON


# =========================
# 基础清洗 / 规范化工具
# =========================

def normalize_entity_name(name: str) -> str:
    """
    规范化实体名称
    """
    if not name:
        return ""
    name = str(name).strip()
    name = re.sub(r"\s+", " ", name)
    name = name.replace("\n", " ").replace("\t", " ")
    return name


def normalize_entity_type(entity_type: str) -> str:
    """
    规范化实体类型
    """
    if not entity_type:
        return "Unknown"

    entity_type = str(entity_type).strip()
    entity_type = re.sub(r"\s+", "_", entity_type)
    entity_type = entity_type.replace("/", "_").replace("-", "_")
    entity_type = re.sub(r"[^a-zA-Z0-9_\u4e00-\u9fa5]", "", entity_type)

    if not entity_type:
        return "Unknown"

    return entity_type


def normalize_relation_type(rel_type: str) -> str:
    """
    规范化关系类型
    """
    if not rel_type:
        return "RELATED_TO"

    rel_type = str(rel_type).strip()
    rel_type = rel_type.replace(" ", "_").replace("-", "_")
    rel_type = rel_type.upper()
    rel_type = re.sub(r"[^A-Z0-9_\u4e00-\u9fa5]", "", rel_type)

    mapping = {
        "属于": "BELONGS_TO",
        "隶属于": "BELONGS_TO",
        "包括": "INCLUDES",
        "包含": "INCLUDES",
        "位于": "LOCATED_IN",
        "在": "LOCATED_IN",
        "发射": "LAUNCHES",
        "用于发射": "LAUNCHES",
        "使用": "USES",
        "组成": "COMPOSED_OF",
        "是": "IS_A",
        "相关": "RELATED_TO",
        "关联": "RELATED_TO",
    }

    return mapping.get(rel_type, rel_type if rel_type else "RELATED_TO")


def is_valid_entity(entity_id: str) -> bool:
    """
    判断是否为有效实体
    """
    if not entity_id:
        return False

    entity_id = str(entity_id).strip()

    # 1. 纯数字
    if entity_id.isdigit():
        return False

    # 2. 长度过短
    if len(entity_id) < 2:
        return False

    # 3. 常见无意义词 / 代词 / 抽象词
    invalid_words = {
        "它", "其", "这些", "那些", "该", "本", "此", "这", "那",
        "内容", "部分", "章节", "图", "表", "项目", "系统",
        "文档", "数据", "信息", "问题", "方法", "结果",
        "研究", "分析", "情况", "方面", "部分内容",
        "chapter", "section", "figure", "table", "content", "system"
    }
    if entity_id.lower() in invalid_words or entity_id in invalid_words:
        return False

    # 4. 编号类 / 章节类
    if re.match(r"^[（(]?[一二三四五六七八九十\d]+[）)]?$", entity_id):
        return False

    if re.match(r"^(图|表|第.+章|第.+节|附录)\d*", entity_id):
        return False

    # 5. 太多符号
    if re.match(r"^[^\u4e00-\u9fa5a-zA-Z0-9]+$", entity_id):
        return False

    return True


def build_entity_id(entity_name: str, entity_type: str) -> str:
    """
    构造稳定实体ID
    格式: 类型:名称
    """
    entity_name = normalize_entity_name(entity_name)
    entity_type = normalize_entity_type(entity_type)
    return f"{entity_type}:{entity_name}"


# =========================
# Neo4j 初始化
# =========================

def ensure_constraints(graph):
    """
    确保Neo4j数据库中创建了必要的唯一约束
    """
    try:
        queries = [
            """
            CREATE CONSTRAINT entity_id_unique IF NOT EXISTS
            FOR (e:__Entity__)
            REQUIRE e.id IS UNIQUE
            """,
            """
            CREATE CONSTRAINT chunk_id_unique IF NOT EXISTS
            FOR (c:Chunk)
            REQUIRE c.id IS UNIQUE
            """,
            """
            CREATE CONSTRAINT document_filename_unique IF NOT EXISTS
            FOR (d:Document)
            REQUIRE d.fileName IS UNIQUE
            """
        ]

        for q in queries:
            graph.query(q)

        logger.info("Neo4j唯一约束检查/创建完成")
    except Exception as e:
        logger.error(f"创建Neo4j约束失败: {e}")
        raise


def ensure_vector_indexes(graph, dimension: int):
    """
    确保Neo4j数据库中创建了必要的向量索引
    """
    try:
        # 先确保约束
        ensure_constraints(graph)

        # Chunk 节点向量索引
        create_chunk_index_query = """
        CREATE VECTOR INDEX chunk_embedding_index IF NOT EXISTS
        FOR (c:Chunk)
        ON (c.embedding)
        OPTIONS {
            indexConfig: {
                `vector.dimensions`: $dimension,
                `vector.similarity_function`: 'cosine'
            }
        }
        """
        graph.query(create_chunk_index_query, {"dimension": dimension})

        # Entity 节点向量索引
        create_entity_index_query = """
        CREATE VECTOR INDEX entity_embedding_index IF NOT EXISTS
        FOR (e:__Entity__)
        ON (e.embedding)
        OPTIONS {
            indexConfig: {
                `vector.dimensions`: $dimension,
                `vector.similarity_function`: 'cosine'
            }
        }
        """
        graph.query(create_entity_index_query, {"dimension": dimension})

        logger.info("向量索引创建成功")
    except Exception as e:
        logger.error(f"创建向量索引失败: {e}")
        raise


# =========================
# 图转换器
# =========================

def create_graph_transformer(
    llm: BaseLanguageModel,
    allowed_nodes: Optional[List[str]] = None,
    allowed_relationships: Optional[List[str]] = None,
) -> LLMGraphTransformer:
    """
    创建知识图谱转换器
    """
    try:
        transformer = LLMGraphTransformer(
            llm=llm,
            prompt=GRAPH_PROMPT,
            allowed_nodes=allowed_nodes,
            allowed_relationships=allowed_relationships,
            strict_mode=True
        )
        return transformer

    except Exception as e:
        logger.error(f"创建图转换器失败: {e}")
        raise


# =========================
# 嵌入统一调用
# =========================

def get_embedding(embedding_function: Any, text: str):
    """
    统一兼容不同embedding接口
    """
    try:
        return embedding_function.embed_query(text)
    except AttributeError:
        try:
            return embedding_function.encode(text)
        except AttributeError:
            return embedding_function(text)


# =========================
# 核心：单Chunk生成图谱
# =========================

async def generate_graph(
    llm: BaseLanguageModel,
    content: str,
    graph: Neo4jGraph,
    embedding_function: Any,
    chunk_id: str
) -> Dict[str, Any]:
    """
    使用LLM从文本内容生成知识图谱
    """
    try:
        logger.info(f"===== 开始处理Chunk: {chunk_id}，内容长度: {len(content)} =====")

        # 1. 创建图转换器
        llm_transformer = create_graph_transformer(llm)
        logger.info("图转换器创建成功")

        # 2. 文本转Document
        documents = [Document(page_content=content)]
        logger.info(f"Document对象创建完成，内容预览: {content[:80]}...")

        # 3. LLM 转图文档（超时重试）
        graph_timeout_seconds = int(os.getenv("GRAPH_LLM_TIMEOUT", "900"))
        max_retries = int(os.getenv("GRAPH_LLM_MAX_RETRIES", "3"))
        retry_base_delay = float(os.getenv("GRAPH_LLM_RETRY_BASE_DELAY", "2"))

        graph_documents = None
        last_error = None

        for attempt in range(1, max_retries + 1):
            try:
                logger.info(
                    f"开始调用LLM转换为图文档... chunk={chunk_id}, "
                    f"attempt={attempt}/{max_retries}, timeout={graph_timeout_seconds}s"
                )

                graph_documents = await asyncio.wait_for(
                    asyncio.to_thread(llm_transformer.convert_to_graph_documents, documents),
                    timeout=graph_timeout_seconds,
                )

                logger.info(f"图文档转换完成，数量: {len(graph_documents) if graph_documents else 0}")
                break

            except asyncio.TimeoutError as e:
                last_error = e
                logger.warning(f"转换图文档超时: chunk={chunk_id}, attempt={attempt}/{max_retries}")

            except Exception as e:
                last_error = e
                logger.warning(f"转换图文档失败: chunk={chunk_id}, attempt={attempt}/{max_retries}, err={e}")

            if attempt < max_retries:
                sleep_seconds = (retry_base_delay * (2 ** (attempt - 1))) + random.uniform(0, 0.5)
                await asyncio.sleep(sleep_seconds)

        # 4. 分段兜底
        if graph_documents is None:
            segment_chars = int(os.getenv("GRAPH_LLM_SEGMENT_CHARS", "300"))
            content_segments = [
                content[i:i + segment_chars]
                for i in range(0, len(content), segment_chars)
                if content[i:i + segment_chars].strip()
            ]

            if len(content_segments) > 1:
                logger.warning(
                    f"进入分段兜底转换: chunk={chunk_id}, "
                    f"segments={len(content_segments)}, segment_chars={segment_chars}"
                )

                graph_documents = []
                for idx, segment in enumerate(content_segments, start=1):
                    try:
                        seg_docs = [Document(page_content=segment)]
                        seg_graph_docs = await asyncio.wait_for(
                            asyncio.to_thread(llm_transformer.convert_to_graph_documents, seg_docs),
                            timeout=graph_timeout_seconds,
                        )
                        if seg_graph_docs:
                            graph_documents.extend(seg_graph_docs)

                        logger.info(f"分段转换成功: chunk={chunk_id}, segment={idx}/{len(content_segments)}")

                    except Exception as seg_err:
                        logger.warning(
                            f"分段转换失败: chunk={chunk_id}, "
                            f"segment={idx}/{len(content_segments)}, err={seg_err}"
                        )

            if not graph_documents:
                logger.error(f"转换图文档失败: {last_error}")
                return {"error": f"转换图文档失败: {str(last_error)}"}

        if not graph_documents:
            logger.warning(f"Chunk {chunk_id} 未生成任何图文档")
            return {"error": "未能生成图数据"}

        total_nodes = sum(len(doc.nodes) for doc in graph_documents)
        total_rels = sum(len(doc.relationships) for doc in graph_documents)
        logger.info(f"图抽取结果: nodes={total_nodes}, relationships={total_rels}")

        # =========================
        # 节点处理
        # =========================
        logger.info(f"开始处理节点，节点总数: {total_nodes}")

        valid_entity_ids = set()

        create_node_query = """
        MERGE (e:__Entity__ {id: $entity_id})
        ON CREATE SET
            e.name = $name,
            e.type = $type,
            e.embedding = $embedding,
            e.description = $description,
            e.created_at = datetime()
        ON MATCH SET
            e.updated_at = datetime(),
            e.description = CASE
                WHEN e.description IS NULL OR e.description = '' THEN $description
                ELSE e.description
            END
        RETURN e
        """

        create_chunk_entity_relation_query = """
        MATCH (c:Chunk {id: $chunk_id})
        MATCH (e:__Entity__ {id: $entity_id})
        MERGE (c)-[:HAS_ENTITY]->(e)
        """

        for graph_doc in graph_documents:
            for node in graph_doc.nodes:
                try:
                    raw_name = str(node.id).strip() if node.id else ""
                    raw_type = str(node.type).strip() if node.type else "Unknown"

                    node_name = normalize_entity_name(raw_name)
                    node_type = normalize_entity_type(raw_type)

                    if not is_valid_entity(node_name):
                        logger.warning(f"跳过无效节点: {raw_name} (type: {raw_type})")
                        continue

                    entity_id = build_entity_id(node_name, node_type)

                    logger.info(f"处理节点: {entity_id}")

                    # 计算节点嵌入（只按 name 算，不按 type:name 算）
                    node_embedding = get_embedding(embedding_function, node_name)

                    graph.query(create_node_query, {
                        "entity_id": entity_id,
                        "name": node_name,
                        "type": node_type,
                        "embedding": node_embedding,
                        "description": node.properties.get("description", "") if node.properties else ""
                    })

                    logger.info(f"成功创建/更新节点: {entity_id}")
                    valid_entity_ids.add(entity_id)

                    # 建立 Chunk -> Entity 关系
                    graph.query(create_chunk_entity_relation_query, {
                        "chunk_id": chunk_id,
                        "entity_id": entity_id
                    })
                    logger.info(f"成功创建Chunk-Entity关系: {chunk_id} -[:HAS_ENTITY]-> {entity_id}")

                except Exception as e:
                    logger.error(f"创建节点失败: {node.id if node else 'unknown'}, 错误: {e}")
                    continue

        # =========================
        # 关系处理
        # =========================
        logger.info(f"开始处理关系，关系总数: {total_rels}")

        create_relation_query = """
        MATCH (source:__Entity__ {id: $source_id})
        MATCH (target:__Entity__ {id: $target_id})
        CALL apoc.merge.relationship(
            source,
            $rel_type,
            {},
            $properties,
            target,
            $properties
        ) YIELD rel
        RETURN rel
        """

        rel_success_count = 0
        rel_skip_count = 0

        for graph_doc in graph_documents:
            for rel in graph_doc.relationships:
                try:
                    source_raw_name = str(rel.source.id).strip() if rel.source and rel.source.id else ""
                    target_raw_name = str(rel.target.id).strip() if rel.target and rel.target.id else ""
                    source_raw_type = str(rel.source.type).strip() if rel.source and rel.source.type else "Unknown"
                    target_raw_type = str(rel.target.type).strip() if rel.target and rel.target.type else "Unknown"

                    source_name = normalize_entity_name(source_raw_name)
                    target_name = normalize_entity_name(target_raw_name)

                    if not is_valid_entity(source_name) or not is_valid_entity(target_name):
                        logger.warning(f"跳过无效关系: {source_name} -[{rel.type}]-> {target_name}")
                        rel_skip_count += 1
                        continue

                    if source_name == target_name:
                        logger.warning(f"跳过自环关系: {source_name} -[{rel.type}]-> {target_name}")
                        rel_skip_count += 1
                        continue

                    source_type = normalize_entity_type(source_raw_type)
                    target_type = normalize_entity_type(target_raw_type)

                    source_id = build_entity_id(source_name, source_type)
                    target_id = build_entity_id(target_name, target_type)

                    # 如果对应节点根本没入库，跳过
                    if source_id not in valid_entity_ids or target_id not in valid_entity_ids:
                        logger.warning(f"跳过关系（节点未入库）: {source_id} -[{rel.type}]-> {target_id}")
                        rel_skip_count += 1
                        continue

                    rel_type = normalize_relation_type(rel.type)
                    rel_properties = rel.properties or {}

                    logger.info(f"处理关系: {source_id} -[{rel_type}]-> {target_id}")

                    graph.query(create_relation_query, {
                        "source_id": source_id,
                        "target_id": target_id,
                        "rel_type": rel_type,
                        "properties": rel_properties
                    })

                    logger.info(f"成功创建关系: {source_id} -[{rel_type}]-> {target_id}")
                    rel_success_count += 1

                except Exception as e:
                    logger.error(
                        f"创建关系失败: "
                        f"{getattr(rel.source, 'id', 'unknown')} -[{getattr(rel, 'type', 'unknown')}]-> "
                        f"{getattr(rel.target, 'id', 'unknown')}，错误: {e}"
                    )
                    rel_skip_count += 1
                    continue

        logger.info(
            f"===== Chunk {chunk_id} 图生成完成 ===== "
            f"(有效节点数: {len(valid_entity_ids)}, 成功关系数: {rel_success_count}, 跳过关系数: {rel_skip_count})"
        )

        return {
            "status": "success",
            "message": "知识图谱生成完成",
            "chunk_id": chunk_id,
            "valid_nodes": len(valid_entity_ids),
            "valid_relationships": rel_success_count,
            "skipped_relationships": rel_skip_count
        }

    except Exception as e:
        logger.error(f"生成知识图谱时发生错误: {e}", exc_info=True)
        return {"error": str(e)}


# =========================
# 核心：整篇文档生成图谱
# =========================

async def generate_graph_data_from_llm(
    llm: BaseLanguageModel,
    fileName: str,
    graph,
    embedding_function,
    dimension
) -> Dict[str, Any]:
    """
    从LLM生成知识图谱数据

    generate_graph_data_from_llm
    ├── 从Neo4j获取文档的Chunk
    ├── 对每个Chunk异步调用generate_graph
    └── 合并所有结果并返回
    """
    try:
        logger.info(f"===== 开始为文件生成知识图谱: {fileName} =====")

        # 1. 获取所有Chunk
        get_chunks_query = """
        MATCH (d:Document {fileName: $fileName})<-[:PART_OF]-(c:Chunk)
        RETURN c.id AS chunk_id, c.text AS text
        ORDER BY c.id
        """
        chunks = graph.query(get_chunks_query, {"fileName": fileName})

        if not chunks:
            return {"error": f"未找到文件 '{fileName}' 的任何Chunk"}

        logger.info(f"找到Chunk数量: {len(chunks)}")

        # 2. 限制并发，避免LLM服务超时
        max_concurrency = int(os.getenv("GRAPH_LLM_MAX_CONCURRENCY", "2"))
        semaphore = asyncio.Semaphore(max_concurrency)

        async def _run_with_limit(chunk: Dict[str, Any]) -> Dict[str, Any]:
            async with semaphore:
                return await generate_graph(
                    llm=llm,
                    content=chunk["text"],
                    graph=graph,
                    embedding_function=embedding_function,
                    chunk_id=chunk["chunk_id"],
                )

        tasks = [_run_with_limit(chunk) for chunk in chunks]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 3. 汇总结果
        errors = []
        success_count = 0
        total_valid_nodes = 0
        total_valid_relationships = 0
        total_skipped_relationships = 0

        for res in results:
            if isinstance(res, Exception):
                errors.append(str(res))
            elif isinstance(res, dict) and res.get("error"):
                errors.append(res.get("error"))
            elif isinstance(res, dict) and res.get("status") == "success":
                success_count += 1
                total_valid_nodes += res.get("valid_nodes", 0)
                total_valid_relationships += res.get("valid_relationships", 0)
                total_skipped_relationships += res.get("skipped_relationships", 0)

        # 4. 创建索引 / 约束
        ensure_vector_indexes(graph, dimension)

        if errors:
            logger.error(f"生成知识图谱时部分Chunk失败: {'; '.join(errors)}")

            return {
                "status": "partial_success",
                "message": f"文件 '{fileName}' 的知识图谱部分生成完成",
                "total_chunks": len(chunks),
                "success_chunks": success_count,
                "failed_chunks": len(errors),
                "errors": errors,
                "valid_nodes": total_valid_nodes,
                "valid_relationships": total_valid_relationships,
                "skipped_relationships": total_skipped_relationships
            }

        logger.info(f"===== 文件 {fileName} 知识图谱生成完成 =====")

        return {
            "status": "success",
            "message": f"文件 '{fileName}' 的知识图谱生成完成",
            "total_chunks": len(chunks),
            "success_chunks": success_count,
            "valid_nodes": total_valid_nodes,
            "valid_relationships": total_valid_relationships,
            "skipped_relationships": total_skipped_relationships
        }

    except Exception as e:
        logger.error(f"生成知识图谱数据时发生严重错误: {e}", exc_info=True)
        return {"error": str(e)}


# =========================
# 图谱统计（推荐用这个）
# =========================

def get_graph_statistics(graph, fileName: str) -> Dict[str, Any]:
    """
    从Neo4j直接获取某文档图谱统计信息
    """
    try:
        query = """
        MATCH (d:Document {fileName: $fileName})<-[:PART_OF]-(c:Chunk)
        OPTIONAL MATCH (c)-[:HAS_ENTITY]->(e:__Entity__)
        OPTIONAL MATCH (e)-[r]-()
        RETURN
            count(DISTINCT c) AS total_chunks,
            count(DISTINCT e) AS total_entities,
            count(DISTINCT r) AS total_relationships
        """
        result = graph.query(query, {"fileName": fileName})

        if not result:
            return {}

        stats = result[0]

        # 节点类型统计
        node_type_query = """
        MATCH (d:Document {fileName: $fileName})<-[:PART_OF]-(c:Chunk)-[:HAS_ENTITY]->(e:__Entity__)
        RETURN e.type AS type, count(DISTINCT e) AS count
        ORDER BY count DESC
        """
        node_types_result = graph.query(node_type_query, {"fileName": fileName})
        node_types = {item["type"]: item["count"] for item in node_types_result}

        # 关系类型统计
        rel_type_query = """
        MATCH (d:Document {fileName: $fileName})<-[:PART_OF]-(c:Chunk)-[:HAS_ENTITY]->(e1:__Entity__)
        MATCH (e1)-[r]->(e2:__Entity__)
        RETURN type(r) AS type, count(DISTINCT r) AS count
        ORDER BY count DESC
        """
        rel_types_result = graph.query(rel_type_query, {"fileName": fileName})
        relationship_types = {item["type"]: item["count"] for item in rel_types_result}

        return {
            "fileName": fileName,
            "total_chunks": stats.get("total_chunks", 0),
            "total_nodes": stats.get("total_entities", 0),
            "total_relationships": stats.get("total_relationships", 0),
            "node_types": node_types,
            "relationship_types": relationship_types,
            "timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"获取图谱统计信息失败: {e}", exc_info=True)
        return {}


# =========================
# 兼容旧接口（如果你其他地方还在调用）
# =========================

def generate_graph_statistics(graph_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    兼容旧接口（如果你之前有地方调用这个）
    现在主要建议使用 get_graph_statistics(graph, fileName)
    """
    try:
        node_types = {}
        relationship_types = {}

        for node in graph_data.get("nodes", []):
            node_type = node.get("type", "Unknown")
            node_types[node_type] = node_types.get(node_type, 0) + 1

        for rel in graph_data.get("relationships", []):
            rel_type = rel.get("type", "RELATED_TO")
            relationship_types[rel_type] = relationship_types.get(rel_type, 0) + 1

        return {
            "total_nodes": len(graph_data.get("nodes", [])),
            "total_relationships": len(graph_data.get("relationships", [])),
            "node_types": node_types,
            "relationship_types": relationship_types,
            "timestamp": datetime.now().isoformat()
        }

    except Exception as e:
        logger.error(f"生成图统计信息失败: {e}", exc_info=True)
        return {}