"""
独立的 MCP 搜索 Agent
功能：联网搜索用户输入，LLM 总结结果
结构：MCP 客户端 + MCP 搜索服务器
"""
import asyncio
import json
import os
from typing import Dict, Any, List
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from loguru import logger
import httpx
from dotenv import load_dotenv

load_dotenv()


class SearchMCPClient:
    """MCP 客户端 - 调用搜索服务器"""
    
    def __init__(self):
        # 当前目录下的 MCP 服务器
        self.server_path = os.path.join(os.path.dirname(__file__), "mcp_search_server.py")
        logger.info(f"🔌 MCP 客户端初始化")
        logger.info(f"📁 服务器: {self.server_path}")
    
    async def search(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """调用 MCP 搜索工具"""
        logger.info(f"\n🔍 搜索: '{query}'")
        
        server_params = StdioServerParameters(
            command="python",
            args=[self.server_path],
            env=os.environ.copy()
        )
        
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                # 调用搜索工具
                result = await session.call_tool(
                    "web_search",
                    arguments={"query": query, "max_results": max_results}
                )
                
                content = json.loads(result.content[0].text)
                
                if content.get("success"):
                    results = content.get("results", [])
                    logger.info(f"✓ 找到 {len(results)} 条结果")
                    return results
                else:
                    logger.error(f"✗ 搜索失败: {content.get('error')}")
                    return []


class LLMSummarizer:
    """LLM 总结器"""
    
    def __init__(self):
        self.api_key = os.getenv("LLM_API_KEY")
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.siliconflow.cn/v1")
        self.model = os.getenv("LLM_MODEL", "Qwen/Qwen2.5-7B-Instruct")
        
        if not self.api_key:
            raise ValueError("请设置 LLM_API_KEY 环境变量")
    
    async def summarize(self, query: str, search_results: List[Dict[str, Any]]) -> str:
        """用 LLM 总结搜索结果"""
        logger.info(f"\n🤖 调用 LLM 生成总结...")
        
        # 构造搜索结果文本
        results_text = "\n\n".join([
            f"[{i+1}] {r.get('title', 'N/A')}\n{r.get('snippet', 'N/A')}\n来源: {r.get('url', 'N/A')}"
            for i, r in enumerate(search_results[:5])
        ])
        
        prompt = f"""用户查询: {query}

搜索结果:
{results_text}

请根据以上搜索结果，为用户提供一个简洁、准确的总结。要求:
1. 直接回答用户的问题
2. 列出关键信息点
3. 如有不同观点，简要说明
4. 控制在 300 字以内"""

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "你是一个专业的信息检索助手，擅长从搜索结果中提取关键信息并给出简洁准确的总结。"},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.5,
                    "max_tokens": 800
                },
                timeout=60.0
            )
            
            if response.status_code == 200:
                data = response.json()
                return data["choices"][0]["message"]["content"]
            else:
                return f"LLM 调用失败: {response.status_code}"


async def main():
    """主流程：搜索 + 总结"""
    import sys
    
    # 配置日志
    logger.remove()
    logger.add(sys.stdout, format="<green>{time:HH:mm:ss}</green> | {message}")
    
    print("="*60)
    print("🔍 MCP 联网搜索 Agent")
    print("="*60)
    
    # 获取用户输入
    query = input("\n请输入搜索内容: ").strip()
    if not query:
        print("❌ 搜索内容不能为空")
        return
    
    print(f"\n开始搜索: '{query}'\n")
    
    # 步骤 1: 搜索
    mcp_client = SearchMCPClient()
    search_results = await mcp_client.search(query)
    
    if not search_results:
        print("\n⚠️ 未找到相关结果")
        return
    
    # 显示搜索结果摘要
    print("\n📋 搜索结果摘要:")
    for i, r in enumerate(search_results[:3], 1):
        print(f"\n  {i}. {r.get('title')}")
        print(f"     {r.get('snippet', 'N/A')[:80]}...")
    
    # 步骤 2: 总结
    llm = LLMSummarizer()
    summary = await llm.summarize(query, search_results)
    
    # 输出最终总结
    print("\n" + "="*60)
    print("� 总结")
    print("="*60)
    print(summary)
    print("="*60)


if __name__ == "__main__":
    asyncio.run(main())
