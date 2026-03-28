# 导入你的函数
from shared.common_fn import load_embedding_model


# 加载本地模型
embeddings, dimension = load_embedding_model()

# 测试向量化    
text = "长征五号火箭推力达1078吨"
vector = embeddings.embed_query(text)

print(f"✅ 测试成功！向量维度: {len(vector)} (预期384)")
print(f"✅ 向量前5位: {vector[:5]}")