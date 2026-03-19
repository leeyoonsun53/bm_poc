import os
import json
import re
import urllib.request
import urllib.parse
import urllib.error
import config_loader  # noqa: F401
from openai import OpenAI


def generate_product_queries(client: OpenAI, usp: str, category: str, sub_category: str) -> list[str]:
    """USP를 기반으로 네이버 쇼핑 검색 쿼리를 생성합니다."""
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "user", "content": f"""다음 정보로 네이버 쇼핑에서 경쟁 제품을 찾기 위한 검색 쿼리를 3개 생성해주세요.

USP: {usp}
카테고리: {category}
세부 제형: {sub_category}

규칙:
- 반드시 세부 제형("{sub_category}")을 각 쿼리에 포함시키세요
- 네이버 쇼핑에서 실제 상품이 검색되도록 짧고 구체적인 쿼리로 만드세요
- 예: "PDRN 크림", "저자극 보습 크림", "민감성 수분크림"

JSON 형식으로만 응답하세요:
{{"queries": ["쿼리1", "쿼리2", "쿼리3"]}}
"""}
        ],
        temperature=0.3,
        response_format={"type": "json_object"},
    )
    result = json.loads(response.choices[0].message.content)
    return result.get("queries", [])


def _call_naver_shop_api(query: str, display: int = 20) -> list[dict]:
    """네이버 쇼핑 API를 호출하여 결과를 반환합니다."""
    client_id = os.getenv("NV_CLIENT_ID", "")
    client_secret = os.getenv("NV_CLIENT_SC", "")

    if not client_id or not client_secret:
        return []

    encoded_query = urllib.parse.quote(query)
    url = f"https://openapi.naver.com/v1/search/shop.json?query={encoded_query}&display={display}&sort=sim"

    req = urllib.request.Request(url)
    req.add_header("X-Naver-Client-Id", client_id)
    req.add_header("X-Naver-Client-Secret", client_secret)

    try:
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode("utf-8"))
            return data.get("items", [])
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        print(f"[네이버 API 오류] {e.code}: {error_body} (쿼리: {query})")
        return []
    except Exception as e:
        print(f"[네이버 API 오류] {e} (쿼리: {query})")
        return []


def _clean_html(text: str) -> str:
    """HTML 태그를 제거합니다."""
    return re.sub(r"<[^>]+>", "", text)


def _dedupe_and_sort(items: list[dict], max_items: int = 10) -> list[dict]:
    """제품 중복 제거 후 가격비교 상품 우선, 브랜드별 1개로 정렬."""
    # productId 기준 중복 제거
    seen_pids = set()
    seen_brands = set()
    unique = []
    for item in items:
        pid = item.get("productId", "")
        if pid in seen_pids:
            continue
        seen_pids.add(pid)

        # 브랜드별 최대 2개
        brand = (item.get("brand") or item.get("maker") or "").strip().lower()
        if brand and brand in seen_brands:
            continue
        if brand:
            seen_brands.add(brand)

        unique.append(item)

    # 가격비교 상품(productType=1)을 우선 정렬
    unique.sort(key=lambda x: (0 if x.get("productType") == "1" else 1))

    return unique[:max_items]


def search_competitors(usp: str, category: str, client: OpenAI, sub_category: str = "") -> str:
    """네이버 쇼핑 API로 경쟁 제품을 검색합니다."""
    client_id = os.getenv("NV_CLIENT_ID", "")
    if not client_id:
        return "(경쟁 제품 검색을 사용하려면 NV_CLIENT_ID, NV_CLIENT_SC를 설정하세요)"

    queries = generate_product_queries(client, usp, category, sub_category or category)

    # 모든 쿼리 결과 수집 (쿼리별 건수 기록)
    all_items = []
    query_stats = []
    for query in queries:
        items = _call_naver_shop_api(query, display=20)
        query_stats.append(f'"{query}" → {len(items)}건')
        all_items.extend(items)

    # 검색 쿼리 정보 (항상 표시)
    lines = [
        "## 경쟁 제품 (네이버 쇼핑 실제 데이터)",
        "",
        "**검색 쿼리:**",
    ]
    for qs in query_stats:
        lines.append(f"- {qs}")
    lines.append("")

    if not all_items:
        lines.append("(검색 결과 없음)")
        lines.append("")
        lines.append("*출처: 네이버 쇼핑 API*")
        return "\n".join(lines)

    # 중복 제거 + 리뷰 많은 순 정렬
    sorted_items = _dedupe_and_sort(all_items, max_items=10)

    # 테이블 형태로 포맷
    lines.append("| 브랜드 | 제품명 | 최저가 | 카테고리 | 판매처 | 링크 |")
    lines.append("|--------|--------|--------|----------|--------|------|")

    for item in sorted_items:
        brand = item.get("brand") or item.get("maker") or "-"
        title = _clean_html(item.get("title", ""))
        lprice = item.get("lprice", "-")
        cat3 = item.get("category3", "-")
        mall = item.get("mallName", "-")
        link = item.get("link", "")

        price_fmt = f"{int(lprice):,}원" if lprice and lprice.isdigit() else lprice
        lines.append(f"| {brand} | {title} | {price_fmt} | {cat3} | {mall} | [링크]({link}) |")

    lines.append("")
    lines.append(f"*총 {len(all_items)}개 중 상위 {len(sorted_items)}개 표시 (가격비교 상품 우선)*")
    lines.append("*출처: 네이버 쇼핑 API*")

    return "\n".join(lines)
