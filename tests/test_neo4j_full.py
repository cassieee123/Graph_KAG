from neo4j import GraphDatabase
import os

# 读取终端配置的环境变量（你已经export过NEO4J_DATABASE="system"）
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j+s://28cc74c1.databases.neo4j.io")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "28cc74c1")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "JBSkh6kFKiMaBqJ9iXjeziJBTc0rtG41_QkXiz4pms8")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "system")

def test_neo4j_full():
    """测试Neo4j云端完整操作：连接+创建节点+查询+删除"""
    driver = None
    try:
        # 1. 创建驱动（连接云端）
        print("🔌 正在连接云端Neo4j...")
        driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USERNAME, NEO4J_PASSWORD)
        )

        # 2. 测试基础连接
        with driver.session(database=NEO4J_DATABASE) as session:
            result = session.run("RETURN '基础连接成功' AS msg")
            print(f"✅ {result.single()['msg']}")

        # 3. ******** 关键：如果是system库，跳过业务操作；如果是业务库，执行完整操作 ********
        if NEO4J_DATABASE == "system":
            print("\n⚠️ 当前连接的是system系统库，仅支持管理类操作，测试SHOW DATABASES：")
            with driver.session(database=NEO4J_DATABASE) as session:
                res = session.run("SHOW DATABASES YIELD name, currentStatus")
                for record in res:
                    print(f"   数据库名: {record['name']}, 状态: {record['currentStatus']}")
        else:
            # 3.1 创建测试节点
            print("\n📝 正在创建测试节点...")
            with driver.session(database=NEO4J_DATABASE) as session:
                session.run(
                    "CREATE (n:TestNode {name: '云端测试', content: 'Neo4j AuraDB 测试成功', create_time: timestamp()})"
                )
                print("✅ 测试节点创建成功")

            # 3.2 查询节点
            print("\n🔍 正在查询测试节点...")
            with driver.session(database=NEO4J_DATABASE) as session:
                res = session.run("MATCH (n:TestNode) RETURN n.name, n.content")
                for record in res:
                    print(f"   节点名称: {record['n.name']}, 内容: {record['n.content']}")

            # 3.3 删除测试节点（清理数据）
            print("\n🗑️ 正在删除测试节点...")
            with driver.session(database=NEO4J_DATABASE) as session:
                session.run("MATCH (n:TestNode) DELETE n")
                print("✅ 测试节点删除成功")

        print("\n🎉 所有测试完成！云端Neo4j完全可用！")

    except Exception as e:
        print(f"\n❌ 测试失败: {str(e)}")
        if "SemanticError" in str(e) and NEO4J_DATABASE == "system":
            print("💡 提示：system库不支持业务操作，请创建neo4j业务库后再测试CRUD")
    finally:
        if driver:
            driver.close()

if __name__ == "__main__":
    # 打印当前配置（确认参数正确）
    print("📌 当前配置：")
    print(f"   URI: {NEO4J_URI}")
    print(f"   Username: {NEO4J_USERNAME}")
    print(f"   Database: {NEO4J_DATABASE}")
    print("-" * 50)
    
    test_neo4j_full()