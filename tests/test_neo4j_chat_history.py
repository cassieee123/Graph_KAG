def test_neo4j_chat_history(graph: Neo4jGraph):
    """测试 Neo4j 聊天历史记录功能"""
    logger.info("开始测试 Neo4j 聊天历史记录功能")
    try:
        qa_system = QASystem(
            graph=graph,
            model="ollama",  # 使用ollama模型
            session_id="test_session_ollama"
        )
        
        # 测试添加消息
        qa_system._add_message("human", "你好，这是Ollama测试消息")
        qa_system._add_message("ai", "你好，我是Ollama AI助手")
        
        # 验证节点是否存在且有role属性
        result = graph.query("""
        MATCH (m:Message)
        WHERE m.session_id = 'test_session_ollama'
        RETURN m.role, m.content
        """)
        print("Message节点属性：", result)
        
    except Exception as e:
        logger.error(f"测试失败: {str(e)}")