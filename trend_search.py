import json
import os
import config_loader  # noqa: F401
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


def _do_search(tavily: "TavilyClient", queries: list[str]) -> list[str]:
    """쿼리 리스트로 Tavily 검색을 수행하고 결과를 반환합니다."""
    all_results = []
    for query in queries:
        try:
            result = tavily.search(query=query, max_results=3, search_depth="basic")
            for item in result.get("results", []):
                url = item.get("url", "")
                all_results.append(
                    f"- [{item['title']}]({url})\n  {item['content'][:300]}"
                )
        except Exception as e:
            all_results.append(f"- (검색 오류: {e})")
    return all_results


def search_trends(usp: str, category: str, client: OpenAI) -> str:
    """Tavily API로 트렌드 + 경쟁 제품을 검색합니다."""
    tavily_key = os.getenv("TAVILY_API_KEY", "")
    if not TAVILY_AVAILABLE or not tavily_key:
        return "(트렌드 검색을 사용하려면 TAVILY_API_KEY를 설정하세요)"

    tavily = TavilyClient(api_key=tavily_key)

    # 1) 트렌드 검색
    trend_queries = generate_search_queries(client, usp, category)
    trend_results = _do_search(tavily, trend_queries)

    # 2) 경쟁 제품 검색 (USP 기반)
    competitor_queries = [
        f"올리브영 {usp} 추천 제품 가격",
        f"{category} {usp} 경쟁 제품 비교 순위",
    ]
    competitor_results = _do_search(tavily, competitor_queries)

    output_parts = []
    if trend_results:
        output_parts.append("## 트렌드 검색 결과\n" + "\n".join(trend_results))
    if competitor_results:
        output_parts.append("## 경쟁 제품 검색 결과\n" + "\n".join(competitor_results))

    return "\n\n".join(output_parts) if output_parts else "(검색 결과 없음)"
