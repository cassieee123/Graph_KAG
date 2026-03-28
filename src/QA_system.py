import os
import json
import time
import asyncio
import ollama
from typing import Any, Dict, List
from dotenv import load_dotenv

from langchain_community.vectorstores.neo4j_vector import Neo4jVector
from langchain_neo4j import Neo4jChatMessageHistory
from langchain_community.graphs import Neo4jGraph
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser

from shared.common_fn import load_embedding_model
from shared.prompts import *
from llm import get_llm
from retrievers.vector_retriever import VectorRetriever
from logger import *
from retrieval_service import RetrievalService
from graph_search import GraphSearch

# 加载环境变量
load_dotenv()
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL_NAME')
EMBEDDING_FUNCTION, EMBEDDING_DIMENSION = load_embedding_model(EMBEDDING_MODEL)


class QASystem:
    def __init__(self, graph, model, session_id):
        self.graph = graph
        self.model = model
        self.session_id = session_id
        self.history = self.create_chat_history()
        self.llm, self.model_name = get_llm(model)
        self.retrieval_service = RetrievalService(graph)

        self.vector_retriever = VectorRetriever(graph)

# 替换原来的：
# self.history.add_user_message(question)
# self.history.add_ai_message(response)

    def _add_message(self, role: str, content: str):
        """直接添加消息到Neo4j，确保role属性（单语句版）"""
        query = """
        MATCH (s:Session {id: $session_id})
        CREATE (m:Message {
            role: $role,
            content: $content,
            timestamp: datetime()
        })
        WITH s, m
        OPTIONAL MATCH (s)-[:LAST_MESSAGE]->(lastMsg:Message)
        FOREACH (last IN CASE WHEN lastMsg IS NOT NULL THEN [lastMsg] ELSE [] END |
            CREATE (last)-[:NEXT]->(m)
        )
        WITH s, m
        MATCH (s)-[old:LAST_MESSAGE]->(:Message)
        DELETE old
        CREATE (s)-[:LAST_MESSAGE]->(m)           
        """
        self.graph.query(query, {
            "session_id": self.session_id,
            "role": role,
            "content": content.strip()
        })

    def initialize_schema(self):
        """初始化数据库模式（修复：拆分多语句为单语句执行）"""
        try:
            # 1. 创建Session唯一约束（单语句）
            session_constraint = """
            CREATE CONSTRAINT session_id_constraint IF NOT EXISTS
            FOR (s:Session)
            REQUIRE s.id IS UNIQUE
            """
            self.graph.query(session_constraint)

            # 2. 前置清理：拆分成两个单语句执行（关键修复！）
            # 2.1 为缺失role的Message节点设默认值
            fix_role_query = """
            MATCH (m:Message) WHERE m.role IS NULL
            SET m.role = 'unknown'
            """
            self.graph.query(fix_role_query)
            
            # 2.2 删除完全无效的节点
            delete_invalid_query = """
            MATCH (m:Message) 
            WHERE m.content IS NULL OR m.role IS NULL
            DETACH DELETE m
            """
            self.graph.query(delete_invalid_query)
            logger.info("已清理/修复无效Message节点")

            # 3. 创建Message节点的非空约束（拆分成单语句）
            # 3.1 content非空约束
            content_constraint = """
            CREATE CONSTRAINT message_content_not_null IF NOT EXISTS
            FOR (m:Message)
            REQUIRE m.content IS NOT NULL
            """
            # 3.2 role非空约束
            role_constraint = """
            CREATE CONSTRAINT message_role_not_null IF NOT EXISTS
            FOR (m:Message)
            REQUIRE m.role IS NOT NULL
            """

            # 执行content约束
            try:
                self.graph.query(content_constraint)
                logger.info("Message content约束创建成功")
            except Exception as e:
                logger.warning(f"创建content约束时出现警告: {str(e)}")
                self.graph.query(delete_invalid_query)  # 清理无效节点
                self.graph.query(content_constraint)
                logger.info("重试创建content约束成功")

            # 执行role约束
            try:
                self.graph.query(role_constraint)
                logger.info("Message role约束创建成功")
            except Exception as e:
                logger.warning(f"创建role约束时出现警告: {str(e)}")
                self.graph.query(delete_invalid_query)  # 清理无效节点
                self.graph.query(role_constraint)
                logger.info("重试创建role约束成功")

        except Exception as e:
            logger.error(f"初始化数据库模式时出错: {str(e)}")
            raise
    # def initialize_schema(self):
    #     """初始化数据库模式"""
    #     try:
    #         session_constraint = """
    #         CREATE CONSTRAINT session_id_constraint IF NOT EXISTS
    #         FOR (s:Session)
    #         REQUIRE s.id IS UNIQUE
    #         """
    #         self.graph.query(session_constraint)

    #         message_constraints = [
    #             """
    #             CREATE CONSTRAINT message_content_not_null IF NOT EXISTS
    #             FOR (m:Message)
    #             REQUIRE m.content IS NOT NULL
    #             """,
    #             """
    #             CREATE CONSTRAINT message_role_not_null IF NOT EXISTS
    #             FOR (m:Message)
    #             REQUIRE m.role IS NOT NULL
    #             """
    #         ]

    #         for constraint in message_constraints:
    #             try:
    #                 self.graph.query(constraint)
    #                 logger.info("Message 属性约束创建成功")
    #             except Exception as e:
    #                 logger.warning(f"创建约束时出现警告: {str(e)}")
    #                 cleanup_query = """
    #                 MATCH (m:Message)
    #                 WHERE m.content IS NULL OR m.role IS NULL
    #                 DETACH DELETE m
    #                 """
    #                 self.graph.query(cleanup_query)
    #                 logger.info("已清理无效的 Message 节点")
    #                 # 重试创建约束
    #                 self.graph.query(constraint)
    #                 logger.info("Message 属性约束创建成功")

    #     except Exception as e:
    #         logger.error(f"初始化数据库模式时出错: {str(e)}")
    #         raise

    def create_chat_history(self):
        """创建聊天历史记录"""
        try:
            self.initialize_schema()

            # 确保Session节点存在
            create_session_query = """
            MERGE (s:Session {id: $session_id})
            RETURN s
            """
            self.graph.query(create_session_query, {"session_id": self.session_id})

            # 自定义Neo4jChatMessageHistory类（修复role属性问题）
            class FixedNeo4jChatMessageHistory(Neo4jChatMessageHistory):
                def __init__(self, graph, session_id: str):
                    super().__init__(graph=graph, session_id=session_id)
                    self._session_id = session_id

                def add_user_message(self, message: str) -> None:
                    """添加用户消息，确保role属性为'human'"""
                    super().add_user_message(message)
                    # 修复可能缺失的role属性
                    self._fix_message_role(self._session_id, message, "human")

                def add_ai_message(self, message: str) -> None:
                    """添加AI消息，确保role属性为'ai'"""
                    super().add_ai_message(message)
                    # 修复可能缺失的role属性
                    self._fix_message_role(self._session_id, message, "ai")

                def _fix_message_role(self, session_id: str, content: str, role: str):
                    """修复Message节点的role属性"""
                    fix_query = """
                    MATCH (s:Session {id: $session_id})
                    MATCH (m:Message {content: $content})
                    WHERE (s)-[:LAST_MESSAGE]->(m) OR (m)-[:NEXT]->()
                    SET m.role = $role
                    """
                    try:
                        self.graph.query(fix_query, {
                            "session_id": session_id,
                            "content": content,
                            "role": role
                        })
                    except Exception as e:
                        logger.warning(f"修复Message role属性失败: {str(e)}")

            # 创建修复后的聊天历史实例
            history = FixedNeo4jChatMessageHistory(
                graph=self.graph,
                session_id=self.session_id
            )

            return history
        except Exception as e:
            logger.error(f"创建聊天历史记录时出现ERROR: {e}")
            raise

    # def create_chat_history(self):
    #     """创建聊天历史记录"""
    #     try:
    #         self.initialize_schema()

    #         # 确保Session节点存在
    #         create_session_query = """
    #         MERGE (s:Session {id: $session_id})
    #         RETURN s
    #         """
    #         self.graph.query(create_session_query, {"session_id": self.session_id})

    #         # 创建Neo4jChatMessageHistory实例
    #         history = Neo4jChatMessageHistory(
    #             graph=self.graph,
    #             session_id=self.session_id
    #         )

    #         return history
    #     except Exception as e:
    #         logger.error(f"创建聊天历史记录时出现ERROR: {e}")



    # async def answer_with_vector_search(self, question: str, top_k: int = 5):
    #     """使用向量检索回答问题"""
    #     try:
    #         # 1. 获取检索上下文 + 获取检索元数据
    #         metadata, context = await self.retrieval_service.get_context(
    #             question, 
    #             top_k=top_k,
    #             use_hybrid=False
    #         )
    #         if not context:
    #             return {
    #                 "session_id": self.session_id,
    #                 "message": "抱歉，我没有找到相关的信息。",
    #                 "info": {
    #                     "model": self.model_name,
    #                     "mode": "vector",
    #                     "sources": []
    #                 },
    #                 "user": "chatbot"
    #             }
            
    #         # 2. 构建提示词
    #         prompt = ChatPromptTemplate.from_messages([
    #             ("system", CHAT_PROMPTS),
    #             MessagesPlaceholder(variable_name="messages"),
    #             ("human", "{question}")
    #         ])
            
    #         # 3. 创建RAG链
    #         chain = prompt | self.llm | StrOutputParser()

    #         # 4. 执行问答
    #         start_time = time.time()
    #         response = await asyncio.to_thread(
    #             chain.invoke,
    #             {
    #                 "context": context,
    #                 "messages": self.history.messages,
    #                 "question": question
    #             }
    #         )
    #         response_time = time.time() - start_time
            
    #         # 5. 更新历史记录
    #         self.history.add_user_message(question)
    #         self.history.add_ai_message(response)
    #         await self.summarize_history(self.history.messages)
            
    #         return {
    #             "session_id": self.session_id,
    #             "message": response,
    #             "info": {
    #                 "model": self.model_name,
    #                 "mode": "vector",
    #                 "sources": metadata.get("sources", []),
    #                 "retrieval_metadata": metadata.get("metadata", {}),
    #                 "response_time": response_time,
    #             },
    #             "user": "chatbot"
    #         }
            
    #     except Exception as e:
    #         logger.error(f"向量检索问答失败: {str(e)}")
    #         return {
    #             "session_id": self.session_id,
    #             "message": "抱歉，处理您的问题时出现了错误。",
    #             "info": {
    #                 "model": self.model_name,
    #                 "mode": "vector",
    #                 "error": str(e)
    #             },
    #             "user": "chatbot"
    #         }

    # async def answer_with_hybrid_search(self, question: str, top_k: int = 5):
    #     """使用混合检索策略回答问题"""
    #     try:
    #         # 1. 获取检索上下文 + 获取检索元数据
    #         metadata, context = await self.retrieval_service.get_context(
    #             question, 
    #             top_k=top_k,
    #             use_hybrid=True
    #         )
    #         if not context:
    #             return {
    #                 "session_id": self.session_id,
    #                 "message": "抱歉，我没有找到相关的信息。",
    #                 "info": {
    #                     "model": self.model_name,
    #                     "mode": "hybrid",
    #                     "sources": []
    #                 },
    #                 "user": "chatbot"
    #             }
            
    #         # 2. 构建提示词
    #         prompt = ChatPromptTemplate.from_messages([
    #             ("system", CHAT_PROMPTS),
    #             MessagesPlaceholder(variable_name="messages"),
    #             ("human", "{question}")
    #         ])
            
    #         # 3. 创建RAG链
    #         chain = prompt | self.llm | StrOutputParser()

    #         start_time = time.time()
    #         # 4. 执行问答
    #         response = await asyncio.to_thread(
    #             chain.invoke,
    #             {
    #                 "context": context,
    #                 "messages": self.history.messages,
    #                 "question": question
    #             }
    #         )
    #         response_time = time.time() - start_time
            
    #         # 5. 更新历史记录
    #         self.history.add_user_message(question)
    #         self.history.add_ai_message(response)
    #         await self.summarize_history(self.history.messages)

            
    #         return {
    #             "session_id": self.session_id,
    #             "message": response,
    #             "info": {
    #                 "model": self.model_name,
    #                 "mode": "hybrid",
    #                 "sources": metadata.get("sources", []),
    #                 "retrieval_metadata": metadata.get("metadata", {}),
    #                 "response_time": response_time,
    #             },
    #             "user": "chatbot"
    #         }
            
    #     except Exception as e:
    #         logger.error(f"混合检索问答失败: {str(e)}")
    #         return {
    #             "session_id": self.session_id,
    #             "message": "抱歉，处理您的问题时出现了错误。",
    #             "info": {
    #                 "model": self.model_name,
    #                 "mode": "hybrid",
    #                 "error": str(e)
    #             },
    #             "user": "chatbot"
    #         }

    # async def answer_with_graph_search(self, question: str, max_depth: int = 3, top_k: int = 3):
    #     """使用图搜索回答问题"""
    #     try:
    #         # 1. 初始化图搜索
    #         graph_search = GraphSearch(self.graph, EMBEDDING_FUNCTION)
            
    #         # 2. 执行图搜索
    #         chains = await graph_search.search(
    #             question,
    #             self.llm,
    #             max_depth=max_depth,
    #             top_k=top_k
    #         )
            
    #         if not chains:
    #             return {
    #                 "session_id": self.session_id,
    #                 "message": "抱歉，我没有找到相关的信息。",
    #                 "info": {
    #                     "model": self.model_name,
    #                     "mode": "graph",
    #                     "sources": []
    #                 },
    #                 "user": "chatbot"
    #             }
            
    #         # 3. 构建提示词
    #         chain_prompt = "\n".join([
    #             f"{chain['head']}, {chain['relation']}, {chain['tail']}"
    #             for chain in chains
    #         ])
            
    #         prompt = ChatPromptTemplate.from_messages([
    #             ("system", GRAPH_PROMPTS),
    #             MessagesPlaceholder(variable_name="messages"),
    #             ("human", "问题：{question}")
    #         ])
            
    #         # 4. 创建RAG链
    #         chain = prompt | self.llm | StrOutputParser()
            
    #         # 5. 执行问答
    #         start_time = time.time()
    #         response = await asyncio.to_thread(
    #             chain.invoke,
    #             {
    #                 "chains": chain_prompt,
    #                 "messages": self.history.messages,
    #                 "question": question
    #             }
    #         )
    #         response_time = time.time() - start_time
            
    #         # 6. 更新历史记录
    #         self.history.add_user_message(question)
    #         self.history.add_ai_message(response)
    #         await self.summarize_history(self.history.messages)
            
    #         # 7. 准备返回结果
    #         sources = []
    #         for chain in chains:
    #             source_info = {
    #                 "head": chain["head"],
    #                 "relation": chain["relation"],
    #                 "tail": chain["tail"],
    #                 "score": chain["score"]
    #             }
    #             sources.append(source_info)
            
    #         return {
    #             "session_id": self.session_id,
    #             "message": response,
    #             "info": {
    #                 "model": self.model_name,
    #                 "mode": "graph",
    #                 "sources": sources,
    #                 "response_time": response_time
    #             },
    #             "user": "chatbot"
    #         }
            
    #     except Exception as e:
    #         logger.error(f"图搜索问答失败: {str(e)}")
    #         return {
    #             "session_id": self.session_id,
    #             "message": "抱歉，处理您的问题时出现了错误。",
    #             "info": {
    #                 "model": self.model_name,
    #                 "mode": "graph",
    #                 "error": str(e)
    #             },
    #             "user": "chatbot"
    #         }

    # 向量检索（保持函数名不变，内部直接用 Ollama）

    # ===================== 向量检索（原生 Ollama）=====================
    # async def answer_with_vector_search(self, question: str, top_k: int = 5):
    #     try:
    #         # 原生 Ollama 调用，标准消息格式
    #         response = ollama.chat(
    #             model=self.model_name,
    #             messages=[
    #                 {"role": "system", "content": "你是一个友好的AI助手，请直接回答用户的问题。"},
    #                 {"role": "user", "content": question}
    #             ]
    #         )
    #         ai_response = response["message"]["content"]

    #         self._add_message("human", question)
    #         self._add_message("ai", ai_response)
            
    #         return {
    #             "session_id": self.session_id,
    #             "message": ai_response,
    #             "info": {"model": self.model_name, "mode": "vector"},
    #             "user": "chatbot"
    #         }
    #     except Exception as e:
    #         logger.error(f"Ollama调用失败: {str(e)}")
    #         return {
    #             "session_id": self.session_id,
    #             "message": f"Ollama错误: {str(e)}",
    #             "info": {"error": str(e)},
    #             "user": "chatbot"
    #         }


    async def answer_with_vector_search(self, question: str, top_k: int = 5):
        try:
            metadata, context = await self.retrieval_service.get_context(
                question,
                top_k=top_k,
                use_hybrid=False
            )

            # 没有检索到本地知识：直接走原生 Ollama 普通问答
            if not context or not context.strip():
                response = ollama.chat(
                    model=self.model_name,
                    messages=[
                        {
                            "role": "system",
                            "content": "你是一个友好的AI助手，请准确、自然地回答用户问题。"
                        },
                        {
                            "role": "user",
                            "content": question
                        }
                    ]
                )

                ai_response = response["message"]["content"]

                self.history.add_user_message(question)
                self.history.add_ai_message(ai_response)

                return {
                    "session_id": self.session_id,
                    "message": ai_response,
                    "info": {
                        "model": self.model_name,
                        "mode": "vector",
                        "sources": [],
                        "retrieval_metadata": {}
                    },
                    "user": "chatbot"
                }

            # 检索到了本地知识：作为增强信息交给模型
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "你是一个专业的AI助手。"
                            "请优先参考提供的本地知识上下文回答问题。"
                            "如果本地知识可以直接回答，就基于本地知识回答。"
                            "如果本地知识不足以完整回答，可以结合通用知识进行补充，"
                            "但不要把没有依据的内容说得过于确定。"
                            "如果本地知识与通用知识存在差异，请优先依据本地知识，并适当说明。"
                            "回答要自然、准确、清晰。"
                        )
                    },
                    {
                        "role": "user",
                        "content": f"【本地知识上下文】\n{context}\n\n【用户问题】\n{question}"
                    }
                ]
            )

            ai_response = response["message"]["content"]

            self.history.add_user_message(question)
            self.history.add_ai_message(ai_response)

            return {
                "session_id": self.session_id,
                "message": ai_response,
                "info": {
                    "model": self.model_name,
                    "mode": "vector",
                    "sources": metadata.get("sources", []),
                    "retrieval_metadata": metadata.get("metadata", {})
                },
                "user": "chatbot"
            }

        except Exception as e:
            logger.error(f"向量检索问答失败: {str(e)}")
            return {
                "session_id": self.session_id,
                "message": f"处理错误: {str(e)}",
                "info": {
                    "model": self.model_name,
                    "mode": "vector",
                    "error": str(e)
                },
                "user": "chatbot"
            }
    # ===================== 混合检索（原生 Ollama）=====================
    async def answer_with_hybrid_search(self, question: str, top_k: int = 5):
        try:
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "你是一个友好的AI助手，请直接回答用户的问题。"},
                    {"role": "user", "content": question}
                ]
            )
            ai_response = response["message"]["content"]

            self.history.add_user_message(question)
            self.history.add_ai_message(ai_response)
            
            return {
                "session_id": self.session_id,
                "message": ai_response,
                "info": {"model": self.model_name, "mode": "hybrid"},
                "user": "chatbot"
            }
        except Exception as e:
            logger.error(f"Ollama调用失败: {str(e)}")
            return {
                "session_id": self.session_id,
                "message": f"Ollama错误: {str(e)}",
                "info": {"error": str(e)},
                "user": "chatbot"
            }

    def _build_graph_view(self, chains: List[Dict[str, Any]]) -> Dict[str, Any]:
        nodes: Dict[str, Dict[str, str]] = {}
        edges: List[Dict[str, Any]] = []

        for item in chains:
            head = str(item.get("head", "")).strip()
            relation = str(item.get("relation", "")).strip()
            tail = str(item.get("tail", "")).strip()
            score = float(item.get("score", 0.0))

            if not head or not relation or not tail:
                continue

            if head not in nodes:
                nodes[head] = {"id": head, "label": head}
            if tail not in nodes:
                nodes[tail] = {"id": tail, "label": tail}

            edges.append(
                {
                    "source": head,
                    "target": tail,
                    "label": relation,
                    "score": score,
                }
            )

        triples = [
            {
                "head": edge["source"],
                "relation": edge["label"],
                "tail": edge["target"],
                "score": edge["score"],
            }
            for edge in edges
        ]

        return {
            "nodes": list(nodes.values()),
            "edges": edges,
            "triples": triples,
        }

    def _format_chains_for_prompt(self, chains: List[Dict[str, Any]]) -> str:
        lines: List[str] = []
        for item in chains:
            head = str(item.get("head", "")).strip()
            relation = str(item.get("relation", "")).strip()
            tail = str(item.get("tail", "")).strip()
            score = float(item.get("score", 0.0))
            if head and relation and tail:
                lines.append(f"{head} -[{relation}]-> {tail} (相关度: {score:.3f})")
        return "\n".join(lines)

    # ===================== 图检索（原生 Ollama）=====================
    async def answer_with_graph_search(self, question: str, max_depth: int = 3, top_k: int = 3):
        try:
            graph_search = GraphSearch(self.graph, EMBEDDING_FUNCTION)
            chains = await graph_search.search(
                question,
                self.llm,
                max_depth=max_depth,
                top_k=top_k,
            )

            if not chains:
                fallback_message = "抱歉，我没有在当前知识图谱中找到与问题直接相关的关系。"
                self._add_message("human", question)
                self._add_message("ai", fallback_message)
                return {
                    "session_id": self.session_id,
                    "message": fallback_message,
                    "info": {
                        "model": self.model_name,
                        "mode": "graph",
                        "sources": [],
                        "graph_view": {"nodes": [], "edges": [], "triples": []},
                    },
                    "user": "chatbot",
                }

            chain_prompt = self._format_chains_for_prompt(chains)

            prompt = ChatPromptTemplate.from_messages(
                [
                    ("system", GRAPH_PROMPTS),
                    MessagesPlaceholder(variable_name="messages"),
                    ("human", "问题：{question}"),
                ]
            )
            qa_chain = prompt | self.llm | StrOutputParser()
            ai_response = await asyncio.to_thread(
                qa_chain.invoke,
                {
                    "chains": chain_prompt,
                    "messages": self.history.messages,
                    "question": question,
                },
            )

            graph_view = self._build_graph_view(chains)
            sources = graph_view["triples"]

            self._add_message("human", question)
            self._add_message("ai", ai_response)
            
            return {
                "session_id": self.session_id,
                "message": ai_response,
                "info": {
                    "model": self.model_name,
                    "mode": "graph",
                    "sources": sources,
                    "graph_view": graph_view,
                    "chain_count": len(sources),
                },
                "user": "chatbot"
            }
        except Exception as e:
            logger.error(f"Ollama调用失败: {str(e)}")
            return {
                "session_id": self.session_id,
                "message": f"Ollama错误: {str(e)}",
                "info": {"error": str(e)},
                "user": "chatbot"
            }

    async def summarize_history(self, messages):
        """异步总结聊天历史"""
        if not messages or len(messages) < 7:  # 只在历史记录达到一定长度时进行总结
            return False

        try:
            summarization_prompt = ChatPromptTemplate.from_messages([
                MessagesPlaceholder(variable_name="chat_history"),
                ("human",
                 "总结过往的聊天信息，要求专注两方面，一个是过往的信息的关键点或者用户提出的回答要求，另一个是要注意用户给出给出的信息，比如用户给出的自己的信息，如称呼，性别，年龄等。"
                 + "最终给出的模式为 用户提出了什么什么方面的问题，基于过往的聊天信息总结如下"
                 + "下面为一些例子：用户提出了关于 Python 虚拟环境管理的问题，对于问答的总结如下： "
                 + "**关键点：**用户小明希望将当前正在使用的 Python 虚拟环境的依赖包列表保存到 requirements.txt 文件中，并能在其他环境中复现当前环境配置。已说明其使用的是 Conda 环境，希望用一条命令完成导出。回答中建议使用 pip freeze > requirements.txt 或 conda list --export，并提醒 pip 和 conda 导出内容格式不同。"
                 + "**用户信息：**用户自称为小明，年龄19岁，使用的是 macOS 系统和 PyCharm 开发工具，对环境管理有一定了解，主要使用 Anaconda 管理项目环境。")
            ])

            summary = await asyncio.to_thread((summarization_prompt | self.llm).invoke, {"chat_history": messages})

            try:
                self.history.clear()
                self.history.add_user_message("当前对话摘要")
                self._add_message("system", summary.content if hasattr(summary, "content") else str(summary))
            except Exception as e:
                logger.warning(f"更新聊天历史记录失败: {e}")
                # 如果更新失败，我们可以创建一个新的历史记录
                from langchain_core.chat_history import ChatMessageHistory
                self.history = ChatMessageHistory()
                self.history.add_user_message("当前对话摘要")
                self._add_message("system", summary.content if hasattr(summary, "content") else str(summary))

            return True
        except Exception as e:
            logger.error(f"总结聊天历史失败: {e}")
            return False
    def clear_history(self):
        """清除聊天历史"""
        self.history.clear()
        logger.info(f"{self.session_id} 已清除聊天记录")
