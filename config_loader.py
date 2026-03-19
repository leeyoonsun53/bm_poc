"""
환경변수 로딩 모듈.
- 로컬: config/.env 파일에서 로드
- Streamlit Cloud: st.secrets에서 로드
"""
import os
from dotenv import load_dotenv

# 1) 로컬 .env 파일 로드 시도
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", ".env")
if os.path.exists(_env_path):
    load_dotenv(_env_path)

# 2) Streamlit Cloud secrets → 환경변수로 주입
try:
    import streamlit as st
    for key in ["OPENAI_API_KEY", "TAVILY_API_KEY", "NV_CLIENT_ID", "NV_CLIENT_SC"]:
        if key not in os.environ and key in st.secrets:
            os.environ[key] = st.secrets[key]
except Exception:
    pass


def get_env(key: str, default: str = "") -> str:
    """환경변수를 가져옵니다."""
    return os.getenv(key, default)
