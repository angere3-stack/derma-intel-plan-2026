# derma-intel-plan-2026

멜로우피부과의원 천호점 주변의 상권과 병원을 조사해, 아이폰에서 차이를 바로 볼 수 있게 하는 프로그램입니다.
맥미니가 서버가 되고, 테일스케일로 허용한 사람만 접속합니다. 사용법은 [설명서.md](설명서.md)에 있습니다.

## 이 저장소에 없는 것

공개 저장소라서 아래 자료는 일부러 뺐습니다. (`.gitignore`)

| 빠진 것 | 대신 하는 일 |
| --- | --- |
| 병원 수가표 (PDF, `app/수가표.txt`, `내부자료/`) | 설치한 뒤 앱의 `가격 → 우리 수가표`에서 PDF를 올립니다 |
| 조사 기록과 사용자 목록 (`data/`) | 처음 켤 때 새로 만들어집니다 |
| 인증키 | 앱의 `설정 → 무료 자료 연결`에 넣습니다 |

`tests/수가표_예시.txt`의 가격은 시험용으로 지어낸 값입니다.

## 새 맥에 설치하기

Tailscale 앱이 설치된 맥에서 터미널에 한 줄씩 붙여 넣습니다.

    git clone https://github.com/angere3-stack/derma-intel-plan-2026.git
    cd derma-intel-plan-2026
    zsh 설치.command

이미 쓰고 있는 맥미니에서는 하지 마세요. 폴더가 달라져 그동안의 조사 기록이 이어지지 않습니다.

## 고친 뒤 시험하기

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt pytest
    .venv/bin/python -m pytest tests
