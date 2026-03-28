from neo4j import GraphDatabase, basic_auth
from dotenv import load_dotenv
import os

load_dotenv()

uri = os.getenv("NEO4J_URI")
user = os.getenv("NEO4J_USERNAME")
password = os.getenv("NEO4J_PASSWORD")

try:
    # 建立原始连接（官方驱动）
    driver = GraphDatabase.driver(
        uri,
        auth=basic_auth(user, password) if os.getenv("NEO4J_PASSWORD") else None
    )
    # 测试连接
    with driver.session() as session:
        result = session.run("RETURN 'Neo4j 连接成功' as message")
        print(f"✅ {result.single()['message']}")
    driver.close()
except Exception as e:
    print(f"❌ 原始连接失败：{str(e)}")
    print(f"🔍 检查：URI={uri}, 用户名={user}, 密码是否为空={password is None}")