from neo4j import GraphDatabase
import traceback

uri = "neo4j+s://28cc74c1.databases.neo4j.io"
user = "28cc74c1"
password = "JBSkh6kFKiMaBqJ9iXjeziJBTc0rtG41_QkXiz4pms8"

driver = GraphDatabase.driver(uri, auth=(user, password))

try:
    driver.verify_connectivity()
    print("连接成功")
except Exception as e:
    print("异常类型:", type(e).__name__)
    print("异常详情:", repr(e))
    traceback.print_exc()
finally:
    driver.close()