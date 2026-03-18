import json
import os
from openai import OpenAI
from prompts import TREND_SEARCH_PROMPT

try:
    from tavily import TavilyClient
    TAVILY_AVAILABLE = True
except ImportError:
    TAVILY_AVAILABLE = False


def generate_search_queries(client: OpenAI, usp: str, category: str) -> list[str]:
    """USP를 기반으로 트렌드 검색 쿼리를 생성합니다."""
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "user", "content": TREND_SEARCH_PROMPT.format(usp=usp, category=category)}
        ],
        temperature=0.3,
        response_format={"type": "json_object"},
    )
    result = json.loads(response.choices[0].message.content)
    return result.get("queries", [])


def search_trends(usp: str, category: str, client: OpenAI) -> str:
    """Tavily API로 트렌드를 검색합니다. Tavily가 없으면 빈 문자열 반환."""
    tavily_key = os.getenv("TAVILY_API_KEY", "")
    if not TAVILY_AVAILABLE or not tavily_key:
        return "(트렌드 검색을 사용하려면 TAVILY_API_KEY를 설정하세요)"

    tavily = TavilyClient(api_key=tavily_key)
    queries = generate_search_queries(client, usp, category)

    all_results = []
    for query in queries:
        try:
            result = tavily.search(query=query, max_results=3, search_depth="basic")
            for item in result.get("results", []):
                all_results.append(f"- [{item['title']}] {item['content'][:300]}")
        except Exception as e:
            all_results.append(f"- (검색 오류: {e})")

    return "\n".join(all_results) if all_results else "(검색 결과 없음)"
