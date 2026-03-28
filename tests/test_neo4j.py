from langchain_neo4j import Neo4jGraph
from dotenv import load_dotenv
import os

load_dotenv()

# 读取配置
neo4j_uri = os.getenv("NEO4J_URI")
neo4j_username = os.getenv("NEO4J_USERNAME")
neo4j_password = os.getenv("NEO4J_PASSWORD")

try:
    # 建立连接
    graph = Neo4jGraph(
        url=neo4j_uri,
        username=neo4j_username,
        password=neo4j_password,
        refresh_schema=False
    )
    # 执行测试查询
    result = graph.query("MATCH (n) RETURN count(n) as node_count LIMIT 1")
    print(f"✅ Neo4j 连接成功！当前节点数：{result[0]['node_count']}")
except Exception as e:
    print(f"❌ Neo4j 连接失败：{str(e)}")
    print(f"🔍 检查配置：URI={neo4j_uri}, 用户名={neo4j_username}")