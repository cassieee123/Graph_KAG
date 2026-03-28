import os
import zipfile
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from langchain.docstore.document import Document as LangchainDocument
from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
    UnstructuredMarkdownLoader,
)
from langchain_community.vectorstores.neo4j_vector import Neo4jVector
# 注意：如果 ChunksCreator 不存在，先注释掉，替换为 langchain 内置的分块器
# from shared.create_chunks import ChunksCreator
from langchain.text_splitter import RecursiveCharacterTextSplitter  # 替代 ChunksCreator
from shared.common_fn import (
    load_embedding_model,
    create_folder_name_hashed,
    get_neo4j_connection,
    save_processed_data
)
from logger import logger
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()
# EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL_NAME', 'all-MiniLM-L6-v2')  # 加默认值兜底
# EMBEDDING_FUNCTION, DIMENSION = load_embedding_model(EMBEDDING_MODEL)

# ===================== 核心修改 =====================
# 直接使用 Ollama bge-m3:latest
EMBEDDING_MODEL = "bge-m3:latest"
# =====================================================

EMBEDDING_FUNCTION, DIMENSION = load_embedding_model(EMBEDDING_MODEL)
print(f"✅ 最终加载模型: {EMBEDDING_MODEL}, 向量维度: {DIMENSION}")

class DocumentLoader:
    """文档加载和向量化存储类"""

    def __init__(self, graph=None, url=None, username=None, password=None):
        """
        初始化文档加载器
        """
        if graph is None and (url is None or username is None or password is None):
            raise ValueError("必须提供graph对象或Neo4j连接信息(uri, username, password)")

        self.graph = graph if graph else get_neo4j_connection(url, username, password)
        self.supported_extensions = {
            '.pdf': PyPDFLoader,
            '.txt': TextLoader,
            '.md': UnstructuredMarkdownLoader,
        }
        # 初始化内置分块器（替代 ChunksCreator，保证能跑）
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,  # 每块500字符
            chunk_overlap=50,  # 重叠50字符
            separators=["\n\n", "\n", "。", "！", "？", "，", "、", " ", ""]
        )                                                                                                                                 

    def load_document(self, file_path: str) -> List[LangchainDocument]:
        """
        加载文档并返回文档对象列表
        """
        _, ext = os.path.splitext(file_path)
        allowed_extensions = ['.pdf', '.txt', '.md']
        if ext.lower() not in allowed_extensions:
            raise ValueError(f"Unsupported file format: {ext}. Only PDF, TXT, and MD are allowed.")

        if not os.path.exists(file_path):
            raise ValueError(f"文件不存在: {file_path}")

        loader_class = self.supported_extensions.get(ext.lower())
        if not loader_class:
            raise ValueError(f"No loader found for file type: {ext}")
        
        # 修复1：拼写错误 encdoing → encoding
        if loader_class == TextLoader:
            loader = loader_class(file_path=file_path, encoding='utf-8')  # 修正参数顺序+拼写
        else:
            loader = loader_class(file_path)

        try:
            documents = loader.load()
            logger.info(f"成功加载文档: {file_path}, 共{len(documents)}页")
            return documents
        except Exception as e:
            logger.error(f"加载文档失败: {file_path}, 错误: {str(e)}")
            raise ValueError(f"加载文档失败: {str(e)}")

    def split_documents(self, documents: List[LangchainDocument]) -> List[LangchainDocument]:
        """
        分割文档成更小的片段（用内置分块器，保证能跑）
        Args:
            documents: 文档列表
        Returns:
            分割后的文档片段列表
        """
        try:
            # 修复2：替换 ChunksCreator 为内置分块器（如果你的 ChunksCreator 能跑，改回即可）
            # chunks_creator = ChunksCreator(documents)
            # chunks = chunks_creator.split_file_into_chunks()
            chunks = self.text_splitter.split_documents(documents)

            # 确保保留原始文档的元数据
            for chunk in chunks:
                if not hasattr(chunk, 'metadata'):
                    chunk.metadata = {}
                # 保留原始文档的元数据
                if documents and documents[0].metadata:
                    chunk.metadata.update(documents[0].metadata)

            logger.info(f"文档分割完成，共{len(chunks)}个片段")
            return chunks
        except Exception as e:
            logger.error(f"文档分割失败: {str(e)}")
            raise

    def store_documents(self, documents: List[LangchainDocument],
                        index_name: str = "vector",
                        metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        将文档存储到Neo4j向量数据库，并建立Document和Chunk节点及其关系
        """
        try:
            # 为每个文档添加元数据
            if metadata:
                for doc in documents:
                    doc.metadata.update(metadata)

            # 如果没有文档，直接返回成功
            if not documents:
                logger.warning("没有文档需要存储")
                return True

            # 修复3：元数据兜底，避免KeyError
            file_hash = documents[0].metadata.get("fileHash", f"hash_{datetime.now().timestamp()}")
            file_name = documents[0].metadata.get("fileName", os.path.basename(documents[0].metadata.get("source", "unknown")))
            source = documents[0].metadata.get("source", "unknown")

            # 0. 清理同一 file_hash 的历史数据，避免 Chunk.id 唯一约束冲突
            # 说明：当前 chunk_id 规则是 {file_hash}_{chunk_index}，重复上传同名文件会产生相同ID。
            # 这里先删除旧文档及其Chunk，再写入新版本，等价于“覆盖上传”。
            cleanup_query = """
            MATCH (d:Document {id: $file_hash})
            OPTIONAL MATCH (c:Chunk)-[:PART_OF]->(d)
            DETACH DELETE c, d
            """
            self.graph.query(cleanup_query, {"file_hash": file_hash})

            # 1. 创建Document节点
            create_document_query = """
            MERGE (d:Document {id: $file_hash})
            SET d.fileName = $file_name,
                d.fileHash = $file_hash,
                d.source = $source,
                d.createdAt = $created_at
            RETURN d
            """
            self.graph.query(create_document_query, {
                "file_hash": file_hash,
                "file_name": file_name,
                "source": source,
                "created_at": str(datetime.now())   
            })

            # 2. 使用Neo4jVector存储文档块（自动生成Chunk节点+嵌入，无需手动算）
            # 修复4：关闭自动创建索引（避免冲突），指定节点属性
            vector_store = Neo4jVector.from_documents(
                documents=documents,
                embedding=EMBEDDING_FUNCTION,
                index_name=index_name,
                node_label="Chunk",
                text_node_property="text",
                embedding_node_property="embedding",
                graph=self.graph,
                create_id_index=False  # 避免重复创建索引
            )

            # 3. 为每个Chunk节点关联Document（用Neo4jVector返回的ID匹配）
            for i, doc in enumerate(documents):
                # 修复5：用Neo4jVector自动生成的id，或自定义id
                chunk_id = doc.metadata.get("id", f"{file_hash}_{i}")
                
                # 更新Chunk节点属性
                update_chunk_query = """
                MATCH (c:Chunk {id: $chunk_id})
                SET c.fileName = $file_name,
                    c.fileHash = $file_hash,
                    c.source = $source,
                    c.chunkIndex = $chunk_index
                RETURN c
                """
                self.graph.query(update_chunk_query, {
                    "chunk_id": chunk_id,
                    "file_name": file_name,
                    "file_hash": file_hash,
                    "source": source,
                    "chunk_index": i
                })

                # 创建Chunk -> Document的PART_OF关系
                create_relation_query = """
                MATCH (c:Chunk {id: $chunk_id})
                MATCH (d:Document {id: $file_hash})
                MERGE (c)-[:PART_OF]->(d)
                """
                self.graph.query(create_relation_query, {
                    "chunk_id": chunk_id,
                    "file_hash": file_hash
                })

            # 保存处理记录到缓存
            cache_data = {
                "source": source,
                "chunks_count": len(documents),
                "index_name": index_name,
                "timestamp": str(datetime.now())
            }
            save_processed_data(cache_data, f"doc_process_{file_hash}.json")

            logger.info(f"成功将{len(documents)}个文档片段存储到Neo4j向量数据库")
            return True
        except Exception as e:
            logger.error(f"存储文档到Neo4j失败: {str(e)}", exc_info=True)
            return False

    # 修复6：删除重复的process_document定义，只保留一个完整版本
    def process_document(self, file_path: str, index_name: str = "vector",
                         custom_metadata: Optional[Dict[str, Any]] = None) -> Tuple[bool, Dict[str, Any]]:
        """
        处理文档的完整流程：加载、分割、添加元数据、存储
        """
        try:
            logger.info(f"开始处理文档: {file_path}")
            # 提取文件名作为元数据，优先使用原始文件名
            original_filename = custom_metadata.get("original_filename") if custom_metadata else None
            file_name = original_filename if original_filename else os.path.basename(file_path)
            file_hash = create_folder_name_hashed(file_name)

            # 加载文档
            documents = self.load_document(file_path)
            if not documents:
                logger.error(f"文档加载失败: {file_path}")
                return False, {"file_path": file_path, "error": "文档加载失败", "success": False}

            # 为原始文档添加基本元数据
            for doc in documents:
                if not hasattr(doc, 'metadata') or doc.metadata is None:
                    doc.metadata = {}

                # 添加基本元数据
                doc.metadata.update({
                    "source": file_path,
                    "fileName": file_name,
                    "fileHash": file_hash,
                    "documentType": os.path.splitext(file_name)[1][1:].lower()
                })

                # 添加自定义元数据
                if custom_metadata:
                    doc.metadata.update(custom_metadata)

            # 分割文档
            split_docs = self.split_documents(documents)
            if not split_docs:
                logger.warning(f"文档分割后没有内容: {file_path}")
                return False, {
                    "file_path": file_path,
                    "file_name": file_name,
                    "chunks_count": 0,
                    "error": "文档分割后没有内容",
                    "success": False
                }

            # 为每个chunk添加唯一ID（嵌入由Neo4jVector自动计算，无需手动算）
            # 修复7：删除手动计算嵌入的代码，避免重复
            for i, doc in enumerate(split_docs):
                doc.metadata["chunk_index"] = i
                doc.metadata["id"] = f"{file_hash}_{i}"  # 自定义chunk ID

            # 存储文档到Neo4j
            storage_success = self.store_documents(split_docs, index_name=index_name)
            if not storage_success:
                logger.error(f"文档存储失败: {file_path}")
                return False, {
                    "file_path": file_path,
                    "file_name": file_name,
                    "chunks_count": len(split_docs),
                    "error": "文档存储失败",
                    "success": False
                }

            result = {
                "file_path": file_path,
                "file_name": file_name,
                "chunks_count": len(split_docs),
                "success": True
            }

            logger.info(f"文档处理成功: {file_path}")
            return True, result

        except Exception as e:
            logger.error(f"处理文档失败: {file_path}, 错误: {str(e)}", exc_info=True)
            return False, {"file_path": file_path, "error": str(e), "success": False}

    def process_directory(self, directory_path: str,
                          index_name: str = "vector") -> Dict[str, Any]:
        """
        处理目录中的所有支持的文档
        """
        results = {
            "total": 0,
            "success": 0,
            "failed": 0,
            "failed_files": [],
            "processed_files": []
        }

        if not os.path.exists(directory_path):
            logger.error(f"目录不存在: {directory_path}")
            return results

        for root, _, files in os.walk(directory_path):
            for file in files:
                file_path = os.path.join(root, file)
                _, ext = os.path.splitext(file_path)

                if ext.lower() in self.supported_extensions:
                    results["total"] += 1
                    success, result = self.process_document(
                        file_path,
                        index_name=index_name
                    )

                    if success:
                        results["success"] += 1
                        results["processed_files"].append(result)
                    else:
                        results["failed"] += 1
                        results["failed_files"].append(file_path)

        return results

    def clean_graph(self):
        """清空Neo4j中的所有节点和关系（测试用）"""
        cleanup_query = """
        MATCH (n)
        DETACH DELETE n
        """
        self.graph.query(cleanup_query)
        logger.info("Neo4j中所有数据已清理")


# 测试代码（可选，跑通后可删除）
if __name__ == "__main__":
    # 配置Neo4j连接（替换为你的实际信息）
    NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PWD = os.getenv("NEO4J_PASSWORD", "your_password")

    # 初始化加载器
    loader = DocumentLoader(url=NEO4J_URI, username=NEO4J_USER, password=NEO4J_PWD)
    
    # 测试处理单个文档（替换为你的测试文件路径）
    test_file = "test.pdf"  # 确保文件存在
    if os.path.exists(test_file):
        success, res = loader.process_document(test_file)
        print(f"处理结果: {success}, {res}")
    else:
        print(f"测试文件不存在: {test_file}")
