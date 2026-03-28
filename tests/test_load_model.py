# 第一步：全局禁用 SSL 校验（解决 TLS/SSL 关闭问题）
import ssl
ssl._create_default_https_context = ssl._create_unverified_context
import requests
requests.packages.urllib3.disable_warnings()  # 关闭 urllib3 警告

# 第二步：强制设置 Python 程序的代理（确保下载请求走代理）
import os
os.environ["HTTP_PROXY"] = "http://172.21.23.165:7897"
os.environ["HTTPS_PROXY"] = "http://172.21.23.165:7897"
os.environ["ALL_PROXY"] = "socks5://172.21.23.165:7897"

# 第三步：指定模型下载路径 + 下载模型
from sentence_transformers import SentenceTransformer

# 定义模型下载后保存的路径（建议和之前一致）
model_save_path = "/home/songbenxin/models/all-MiniLM-L6-v2"

try:
    # 下载模型并保存到本地
    model = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2",
        cache_folder="/home/songbenxin/models"  # 指定缓存目录，避免下载到默认路径
    )
    # 手动保存模型（确保文件完整）
    model.save(model_save_path)
    print(f"✅ 模型下载成功！保存路径：{model_save_path}")
    
    # 测试模型加载
    test_model = SentenceTransformer(model_save_path)
    embedding = test_model.encode("测试文本")
    print(f"✅ 模型加载测试成功，向量维度：{len(embedding)}")
except Exception as e:
    print(f"❌ 模型下载失败：{str(e)}")
    print("❌ 请检查：1. 代理节点是否能访问海外；2. 代理地址/端口是否正确")