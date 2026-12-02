# 개발 명령

- 의존성 설치: `pip install fastapi uvicorn pytest`
- 로컬 서버: `uvicorn app.main:app --reload`
- 테스트: `pytest -q`
- 마이그레이션 적용: `python -m app.models migrate`
