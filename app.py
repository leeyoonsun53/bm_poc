import streamlit as st
import os
from dotenv import load_dotenv
from openai import OpenAI
from prompts import SYSTEM_PROMPT, PLANNING_PROMPT
from trend_search import search_trends
from export import markdown_to_docx

load_dotenv(os.path.join(os.path.dirname(__file__), "config", ".env"))

# 페이지 설정
st.set_page_config(
    page_title="TONYMOLY 신상품 기획 AI",
    page_icon="🧴",
    layout="wide",
)

# 커스텀 스타일
st.markdown("""
<style>
    .main-header {
        font-size: 2rem;
        font-weight: bold;
        color: #2E86AB;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #666;
        margin-bottom: 2rem;
    }
    .stButton > button {
        background-color: #2E86AB;
        color: white;
        border-radius: 8px;
        padding: 0.5rem 2rem;
        font-size: 1.1rem;
    }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="main-header">TONYMOLY 신상품 기획 AI</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">USP를 입력하면 AI가 신상품 기획서 초안을 생성합니다</div>', unsafe_allow_html=True)

# API 키 설정
api_key = os.getenv("OPENAI_API_KEY", "")
with st.sidebar:
    st.header("설정")
    api_key_input = st.text_input("OpenAI API Key", value=api_key, type="password")
    if api_key_input:
        api_key = api_key_input

    st.divider()
    model = st.selectbox("모델 선택", ["gpt-4o", "gpt-4o-mini"], index=0)
    use_trend = st.checkbox("트렌드 검색 사용 (Tavily)", value=True)

    tavily_key = os.getenv("TAVILY_API_KEY", "")
    if use_trend:
        tavily_input = st.text_input("Tavily API Key", value=tavily_key, type="password")
        if tavily_input:
            os.environ["TAVILY_API_KEY"] = tavily_input

    st.divider()
    st.caption("v0.1 POC | Powered by OpenAI")

# 입력 폼
col1, col2 = st.columns([2, 1])

with col1:
    usp = st.text_area(
        "USP (Unique Selling Proposition)",
        placeholder="예: 민감한 피부를 위한 진정 효과가 뛰어난 저자극 수분크림",
        height=100,
    )

with col2:
    category = st.selectbox(
        "카테고리",
        ["스킨케어", "메이크업", "바디케어", "헤어케어", "선케어", "클렌징", "마스크팩"],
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

# 생성 버튼
if st.button("기획서 생성", type="primary", use_container_width=True):
    if not api_key:
        st.error("OpenAI API Key를 입력해주세요.")
        st.stop()

    if not usp.strip():
        st.warning("USP를 입력해주세요.")
        st.stop()

    client = OpenAI(api_key=api_key)

    # 트렌드 검색
    trend_data = ""
    if use_trend:
        with st.status("최신 트렌드 검색 중...") as status:
            trend_data = search_trends(usp, category, client)
            status.update(label="트렌드 검색 완료", state="complete")

        with st.expander("검색된 트렌드 정보 보기"):
            st.text(trend_data)

    # 기획서 생성
    user_message = PLANNING_PROMPT.format(
        usp=usp,
        category=category,
        target_age=target_age,
        price_range=price_range,
        additional_notes=additional_notes or "없음",
        trend_data=trend_data or "(트렌드 검색 미사용)",
    )

    with st.status("기획서 생성 중... (약 30초~1분 소요)") as status:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.7,
            max_tokens=4000,
        )
        result = response.choices[0].message.content
        status.update(label="기획서 생성 완료!", state="complete")

    # 결과 표시
    st.divider()
    st.subheader("생성된 기획서")
    st.markdown(result)

    # 세션에 저장
    st.session_state["last_result"] = result

    # 다운로드 버튼
    st.divider()
    col_dl1, col_dl2 = st.columns(2)

    with col_dl1:
        st.download_button(
            label="마크다운(.md) 다운로드",
            data=result,
            file_name="tonymoly_기획서.md",
            mime="text/markdown",
        )

    with col_dl2:
        docx_buffer = markdown_to_docx(result)
        st.download_button(
            label="Word(.docx) 다운로드",
            data=docx_buffer,
            file_name="tonymoly_기획서.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

# 이전 결과가 있으면 표시
elif "last_result" in st.session_state:
    st.divider()
    st.subheader("이전 생성 기획서")
    st.markdown(st.session_state["last_result"])
