import streamlit as st
import os
import config_loader  # noqa: F401 - 환경변수 로딩
from openai import OpenAI
from prompts import (
    SYSTEM_PROMPT,
    STEP1_USP_ANALYSIS,
    STEP2_TREND_ANALYSIS,
    STEP3_FINAL_PLAN,
    CHAT_MODIFY_PROMPT,
)
from trend_search import search_trends
from naver_search import search_competitors
from export import markdown_to_docx

# ── 페이지 설정 ──
st.set_page_config(
    page_title="TONYMOLY 신상품 기획 AI",
    page_icon="🧴",
    layout="wide",
)

st.markdown("""
<style>
    .main-header { font-size: 2rem; font-weight: bold; color: #2E86AB; margin-bottom: 0.5rem; }
    .sub-header { font-size: 1rem; color: #666; margin-bottom: 2rem; }
    .step-badge {
        display: inline-block; padding: 4px 12px; border-radius: 12px;
        font-size: 0.85rem; font-weight: bold; margin-bottom: 8px;
    }
    .step-active { background: #2E86AB; color: white; }
    .step-done { background: #28a745; color: white; }
    .step-pending { background: #e0e0e0; color: #999; }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="main-header">TONYMOLY 신상품 기획 AI</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">USP를 입력하면 AI가 단계별로 신상품 기획서를 생성합니다</div>', unsafe_allow_html=True)


# ── 세션 초기화 ──
def init_session():
    defaults = {
        "current_step": 0,
        "step1_result": None,
        "step2_result": None,
        "step3_result": None,
        "trend_data": None,
        "competitor_data": None,
        "chat_messages": [],
        "input_data": {},
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

init_session()


def get_client():
    return OpenAI(api_key=api_key)


def call_llm(messages: list, temperature=0.7) -> str:
    client = get_client()
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=4000,
    )
    return response.choices[0].message.content


# ── 사이드바 ──
api_key = os.getenv("OPENAI_API_KEY", "")
with st.sidebar:
    st.header("설정")

    # API 키가 환경변수에 없을 때만 입력란 표시
    if not api_key:
        api_key_input = st.text_input("OpenAI API Key", type="password")
        if api_key_input:
            api_key = api_key_input
    else:
        st.success("API 키 설정 완료")

    st.divider()
    model = st.selectbox("모델 선택", ["gpt-4o", "gpt-4o-mini"], index=0)
    use_trend = st.checkbox("트렌드 검색 사용 (Tavily)", value=True)

    tavily_key = os.getenv("TAVILY_API_KEY", "")
    if use_trend and not tavily_key:
        tavily_input = st.text_input("Tavily API Key", type="password")
        if tavily_input:
            os.environ["TAVILY_API_KEY"] = tavily_input

    st.divider()

    if st.button("처음부터 다시 시작", use_container_width=True):
        for key in ["current_step", "step1_result", "step2_result", "step3_result",
                     "trend_data", "competitor_data", "chat_messages", "input_data"]:
            del st.session_state[key]
        st.rerun()

    st.caption("v0.2 POC | Multi-step + Chat")


# ── 진행 상태 표시 ──
def render_step_indicator():
    step = st.session_state["current_step"]
    labels = ["1. USP 분석", "2. 성분 & 경쟁 분석", "3. 기획서 생성", "4. 수정 & 완성"]
    cols = st.columns(4)
    for i, (col, label) in enumerate(zip(cols, labels)):
        if i < step:
            col.markdown(f'<span class="step-badge step-done">✓ {label}</span>', unsafe_allow_html=True)
        elif i == step:
            col.markdown(f'<span class="step-badge step-active">► {label}</span>', unsafe_allow_html=True)
        else:
            col.markdown(f'<span class="step-badge step-pending">{label}</span>', unsafe_allow_html=True)

render_step_indicator()
st.divider()


# ── Step 0: 입력 ──
if st.session_state["current_step"] == 0:
    col1, col2 = st.columns([2, 1])

    with col1:
        usp = st.text_area(
            "USP (Unique Selling Proposition)",
            placeholder="예: 민감한 피부를 위한 진정 효과가 뛰어난 저자극 수분크림",
            height=100,
        )

    with col2:
        SUBCATEGORY_MAP = {
            "스킨케어": ["토너/스킨", "로션/에멀전", "에센스/세럼", "크림", "아이크림", "앰플", "미스트", "오일", "기타"],
            "메이크업": ["베이스/프라이머", "파운데이션/쿠션", "컨실러", "파우더", "블러셔", "립스틱/립틴트", "아이섀도", "마스카라", "기타"],
            "바디케어": ["바디로션", "바디워시", "바디스크럽", "핸드크림", "풋크림", "기타"],
            "헤어케어": ["샴푸", "컨디셔너/트리트먼트", "헤어에센스/오일", "헤어팩", "두피케어", "기타"],
            "선케어": ["선크림", "선스틱", "선스프레이", "선쿠션", "기타"],
            "클렌징": ["클렌징폼", "클렌징오일", "클렌징워터", "클렌징밤", "필링/스크럽", "기타"],
            "마스크팩": ["시트마스크", "워시오프팩", "슬리핑팩", "필오프팩", "기타"],
        }

        category = st.selectbox(
            "카테고리",
            list(SUBCATEGORY_MAP.keys()),
        )
        sub_category = st.selectbox(
            "세부 제형",
            SUBCATEGORY_MAP[category],
        )
        target_age = st.selectbox(
            "타겟 연령대",
            ["10대", "20대 초반", "20대 후반", "30대", "40대 이상", "전 연령"],
        )
        price_range = st.selectbox(
            "희망 가격대",
            ["10,000원 이하", "10,000~15,000원", "15,000~20,000원", "20,000~25,000원", "25,000원 이상"],
        )

    additional_notes = st.text_input(
        "추가 요청사항 (선택)",
        placeholder="예: 비건 인증 가능한 성분으로, 여름 시즌 론칭 예정",
    )

    if st.button("Step 1: USP 분석 시작", type="primary", use_container_width=True):
        if not api_key:
            st.error("OpenAI API Key를 입력해주세요.")
            st.stop()
        if not usp.strip():
            st.warning("USP를 입력해주세요.")
            st.stop()

        st.session_state["input_data"] = {
            "usp": usp,
            "category": category,
            "sub_category": sub_category,
            "target_age": target_age,
            "price_range": price_range,
            "additional_notes": additional_notes or "없음",
        }

        with st.status("Step 1: USP 분석 중..."):
            prompt = STEP1_USP_ANALYSIS.format(**st.session_state["input_data"])
            result = call_llm([
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ])
            st.session_state["step1_result"] = result
            st.session_state["current_step"] = 1
        st.rerun()


# ── Step 1: USP 분석 결과 확인 ──
elif st.session_state["current_step"] == 1:
    st.subheader("Step 1: USP 분석 결과")
    st.markdown(st.session_state["step1_result"])

    st.divider()
    st.info("위 분석 결과를 확인하세요. 수정이 필요하면 아래에 입력해주세요.")

    modification = st.text_area("수정 요청 (선택)", placeholder="예: 메인 성분에 세라마이드를 꼭 포함해줘")

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("수정 반영", use_container_width=True):
            if modification.strip():
                with st.status("수정 반영 중..."):
                    modify_instruction = f"""다음 수정사항을 반영하여 분석 결과를 **처음부터 전체를 다시 작성**해주세요.

## 수정 요청
{modification}

## 중요 규칙
- 수정 요청에서 특정 성분을 추가/변경 요청한 경우, 반드시 해당 성분을 메인 성분 또는 서포트 성분 목록에 포함시키세요.
- 성분명(INCI명), 효능, 추천 이유를 모두 작성해주세요.
- 기존 내용에서 수정 요청과 무관한 부분은 그대로 유지하되, 전체 출력 형식을 동일하게 맞춰주세요.
"""
                    result = call_llm([
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": STEP1_USP_ANALYSIS.format(**st.session_state["input_data"])},
                        {"role": "assistant", "content": st.session_state["step1_result"]},
                        {"role": "user", "content": modify_instruction},
                    ])
                    st.session_state["step1_result"] = result
                st.rerun()

    with col_b:
        if st.button("Step 2: 성분 & 경쟁 분석으로 진행 →", type="primary", use_container_width=True):
            data = st.session_state["input_data"]
            client = get_client()

            # 트렌드 검색
            trend_data = ""
            if use_trend:
                with st.status("최신 트렌드 검색 중..."):
                    trend_data = search_trends(data["usp"], data["category"], client)
            st.session_state["trend_data"] = trend_data

            # 네이버 쇼핑 경쟁 제품 검색
            competitor_data = ""
            with st.status("경쟁 제품 검색 중 (네이버 쇼핑)..."):
                competitor_data = search_competitors(data["usp"], data["category"], client, data.get("sub_category", ""))
            st.session_state["competitor_data"] = competitor_data

            with st.status("Step 2: 성분 & 경쟁 분석 중..."):
                prompt = STEP2_TREND_ANALYSIS.format(
                    step1_result=st.session_state["step1_result"],
                    trend_data=trend_data or "(트렌드 검색 미사용)",
                    competitor_data=competitor_data or "(경쟁 제품 검색 미사용)",
                )
                result = call_llm([
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ])
                st.session_state["step2_result"] = result
                st.session_state["current_step"] = 2
            st.rerun()


# ── Step 2: 성분 & 경쟁 분석 결과 확인 ──
elif st.session_state["current_step"] == 2:
    st.subheader("Step 2: 성분 & 경쟁 분석 결과")

    if st.session_state["trend_data"]:
        with st.expander("검색된 트렌드 원본 데이터"):
            st.text(st.session_state["trend_data"])

    if st.session_state.get("competitor_data"):
        with st.expander("경쟁 제품 원본 데이터 (네이버 쇼핑)"):
            st.markdown(st.session_state["competitor_data"])

    st.markdown(st.session_state["step2_result"])

    st.divider()
    st.info("성분 조합과 경쟁 분석을 확인하세요. 수정이 필요하면 아래에 입력해주세요.")

    modification = st.text_area("수정 요청 (선택)", placeholder="예: 경쟁 제품에 이니스프리 그린티 라인도 추가해줘")

    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("수정 반영", use_container_width=True):
            if modification.strip():
                with st.status("수정 반영 중..."):
                    modify_instruction = f"""다음 수정사항을 반영하여 분석 결과를 **처음부터 전체를 다시 작성**해주세요.

## 수정 요청
{modification}

## 중요 규칙
- 수정 요청에서 특정 성분을 추가/변경 요청한 경우, 반드시 '확정 성분 조합' 섹션의 메인 성분 또는 서포트 성분 목록에 해당 성분을 포함시키세요.
- 확정 성분 조합에 포함된 성분만 조합 안전성/주의사항에서 다루세요.
- 경쟁 제품은 네이버 쇼핑 데이터에 있는 제품만 사용하세요. 없는 제품을 만들어내지 마세요.
- 기존 내용에서 수정 요청과 무관한 부분은 그대로 유지하되, 전체 출력 형식을 동일하게 맞춰주세요.
"""
                    result = call_llm([
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": STEP2_TREND_ANALYSIS.format(
                            step1_result=st.session_state["step1_result"],
                            trend_data=st.session_state["trend_data"] or "(트렌드 검색 미사용)",
                            competitor_data=st.session_state.get("competitor_data") or "(경쟁 제품 검색 미사용)",
                        )},
                        {"role": "assistant", "content": st.session_state["step2_result"]},
                        {"role": "user", "content": modify_instruction},
                    ])
                    st.session_state["step2_result"] = result
                st.rerun()

    with col_b:
        if st.button("Step 3: 최종 기획서 생성 →", type="primary", use_container_width=True):
            data = st.session_state["input_data"]
            with st.status("Step 3: 최종 기획서 생성 중... (약 1분 소요)"):
                prompt = STEP3_FINAL_PLAN.format(
                    step1_result=st.session_state["step1_result"],
                    step2_result=st.session_state["step2_result"],
                    category=data["category"],
                    target_age=data["target_age"],
                    price_range=data["price_range"],
                )
                result = call_llm([
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ])
                st.session_state["step3_result"] = result
                st.session_state["chat_messages"] = []
                st.session_state["current_step"] = 3
            st.rerun()


# ── Step 3: 최종 기획서 + 채팅 수정 ──
elif st.session_state["current_step"] == 3:
    st.subheader("최종 기획서")
    st.markdown(st.session_state["step3_result"])

    # 다운로드 버튼
    st.divider()
    col_dl1, col_dl2 = st.columns(2)
    current_result = st.session_state["step3_result"]

    with col_dl1:
        st.download_button(
            label="마크다운(.md) 다운로드",
            data=current_result,
            file_name="tonymoly_기획서.md",
            mime="text/markdown",
        )
    with col_dl2:
        docx_buffer = markdown_to_docx(current_result)
        st.download_button(
            label="Word(.docx) 다운로드",
            data=docx_buffer,
            file_name="tonymoly_기획서.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    # 채팅 수정 영역
    st.divider()
    st.subheader("기획서 수정 (채팅)")
    st.caption("수정하고 싶은 부분을 자유롭게 입력하세요.")

    # 채팅 히스토리 표시
    for msg in st.session_state["chat_messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 채팅 입력
    user_input = st.chat_input("예: 성분을 레티놀 대신 바쿠치올로 바꿔줘")
    if user_input:
        st.session_state["chat_messages"].append({"role": "user", "content": user_input})

        # LLM 호출
        messages = [
            {"role": "system", "content": CHAT_MODIFY_PROMPT.format(
                current_plan=st.session_state["step3_result"]
            )},
        ]
        # 이전 채팅 히스토리 포함
        for msg in st.session_state["chat_messages"]:
            messages.append({"role": msg["role"], "content": msg["content"]})

        with st.spinner("기획서 수정 중..."):
            result = call_llm(messages)

        st.session_state["step3_result"] = result
        st.session_state["chat_messages"].append({"role": "assistant", "content": "기획서가 수정되었습니다. 위에서 확인해주세요."})
        st.rerun()
