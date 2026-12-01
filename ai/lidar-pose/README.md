# 아이폰 LiDAR 몸통 회전 측정

아이폰 15 Pro의 **리허설 LiDAR** 앱이 후면 컬러 영상과 LiDAR 깊이를 한 프레임으로 보냅니다. 맥북은 어깨·골반을 찾아 각도를 계산하고 [로컬 측정 화면](http://127.0.0.1:8734/)에 표시합니다. USB가 기본입니다. 이 모드의 영상은 맥북 메모리에서만 처리합니다.

## 받는 사람의 맥에서 준비하기

1. 이 브랜치를 체크아웃하고 저장소의 `ai/lidar-pose` 폴더를 여세요.
2. 맥에 Python 3.12를 준비하세요. Homebrew를 사용 중이면 터미널에서 `brew install python@3.12`를 실행하세요. 터미널에서 `python3.12 --version`으로 확인할 수 있습니다.
3. 아래 순서로 아이폰 앱을 설치한 뒤 맥에서 `측정 시작.command`를 더블클릭하세요. 처음 실행하면 Python 패키지와 자세 모델을 받습니다. 실행기는 모델의 SHA-256을 확인하고, 다음 실행부터 같은 모델을 재사용합니다.

## 처음 한 번, 아이폰에 앱 설치

1. 검증한 조합은 Apple Silicon 맥의 macOS 26.5.2, Xcode 26.6, iPhone 15 Pro입니다. Apple 개발자 다운로드에서 본인 맥과 호환되는 Xcode를 설치해 실행하세요. 요청이 뜨면 iOS 플랫폼 구성요소를 설치하세요. [Xcode 다운로드](https://developer.apple.com/download/all/?q=Xcode%2026.6) · [호환 버전](https://developer.apple.com/kr/xcode/system-requirements/)
2. Xcode의 **Settings → Accounts**(버전에 따라 **Apple Accounts**)에 본인의 Apple 계정을 추가하고 [RehearsalLidar.xcodeproj](ios/RehearsalLidar.xcodeproj)를 여세요. 왼쪽 프로젝트에서 **TARGETS → RehearsalLidar → Signing & Capabilities → Team**에 본인의 **Personal Team**을 선택하세요. 자동 서명은 켜져 있습니다. 다른 팀에서 설치할 때는 같은 화면에서 **Bundle Identifier**를 본인 팀의 고유한 값으로 바꾸세요.
3. 아이폰을 USB로 연결하고 잠금을 풀어 **이 컴퓨터를 신뢰**를 누르세요. Xcode의 상단 실행 대상으로 **실제 아이폰**을 선택하고 **▶︎ Run**을 누르세요. 개발자 모드 안내가 뜨면 아이폰 **설정 → 개인정보 보호 및 보안 → 개발자 모드**를 켜고 재시동 후 확인하세요. Xcode에서 다시 Run을 누르면 아이폰에서 앱이 열립니다. 아이폰에서 신뢰 안내가 뜨면 **설정 → 일반 → VPN 및 기기 관리 → 개발자 앱**에서 본인의 서명 계정을 신뢰한 뒤 앱을 여세요. 무료 Personal Team으로 설치한 앱은 7일 후 Xcode에서 다시 실행해 서명을 갱신합니다. [Apple 개인 기기 설치 안내](https://developer.apple.com/help/account/basics/about-your-developer-account/) · [개발자 모드 안내](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device)

## USB로 측정

1. 맥북에서 `측정 시작.command`를 더블클릭하거나, 이미 실행 중이면 [측정 화면](http://127.0.0.1:8734/)을 새로고침하세요.
2. 아이폰을 데이터 전송용 케이블로 연결하고 **리허설 LiDAR → USB → 전송 시작**을 누르세요. 카메라 권한을 허용한 뒤 앱을 열린 채로 두세요. 연결이 끊어졌다가 복구되면 맥이 자동으로 다시 수신합니다.
3. **아이폰 화면을 바라볼 때 충전 단자가 오른쪽**에 오도록 가로로 고정하세요. 후면 카메라가 발표자를 향하고 맥북 미리보기에 양쪽 어깨와 골반이 보이면, 정면을 향해 **정면 기준 잡기**를 누르고 잠시 멈추세요. 안정적인 12프레임을 모으면 각도가 표시됩니다.
4. **어깨 회전**과 **골반 회전**은 각각 처음 정면 대비 좌우 회전입니다. **상체 비틀림**은 두 회전의 차이입니다. **깊이 영상**에서 가까운 표면은 따뜻한 색, 먼 표면은 차가운 색으로 표시됩니다. 녹색 선은 어깨, 노란색 선은 골반입니다.

깊이가 누락되거나 관절이 가려지면 각도는 비워집니다. 아이폰을 옮겼거나 발표자가 바뀌면 정면 기준을 다시 잡으세요. 각도는 옷과 신체 표면의 깊이에서 추정합니다. 입력 대기가 계속되면 Finder에 아이폰이 보이는지, 아이폰의 USB 전송이 시작됐는지 확인하세요.

로컬 화면은 `GET /api/status`를 읽습니다. USB 측정에서 `source=cable`, `tracking=true`, `calibration=ready`가 되면 `angles.shoulder`, `angles.hip`, `angles.twist`가 도 단위로 갱신됩니다. 발표자 기준 왼쪽은 음수, 오른쪽은 양수입니다. `angles=null`은 측정 대기로 표시합니다.

## 엔진 리허설 데모에서 각도 보기

1. 발표를 녹화할 맥에서 이 버전의 수신기를 8734 포트로 실행하고, 맥 측정 화면에서 정면 기준을 잡으세요. 예전 버전이 켜져 있다면 그 수신기 터미널에서 Ctrl+C를 누르고 다시 실행하세요.
2. 같은 맥의 [엔진 리허설 데모](https://g3-1.skala-gj.com/web/rehearse.html)에서 **카메라로 연습 → LiDAR 자세 보기**를 선택하세요. 브라우저에 로컬 네트워크 접근 요청이 뜨면 허용하세요. 아이폰 없이 살펴보려면 USB 수신기 대신 `.venv/bin/python viewer.py --demo --port 8734 --open`을 실행하세요. 합성 입력은 화면에 별도로 표시됩니다.
3. 세 각도는 녹화를 시작하기 전에도 오른쪽 지표에 표시됩니다. 데모 페이지는 같은 맥의 `GET /api/rehearsal/angles`에서 상태와 각도만 읽습니다. 이 값은 녹화 파일이나 분석 리포트에 저장하지 않습니다. 로컬 엔진 개발 화면은 8000·8017 포트를 지원합니다.

## 같은 Wi-Fi로 측정

맥북과 아이폰을 같은 신뢰할 수 있는 네트워크에 연결하고, 이 폴더에서 `.venv/bin/python viewer.py --wifi --port 8735 --open`을 실행하세요. 아이폰 앱에서 **Wi-Fi → QR로 연결**로 맥북 화면의 코드를 스캔하고 **전송 시작**을 누르세요. 처음에는 로컬 네트워크 권한도 허용하세요. Wi-Fi 전송은 토큰이 있는 로컬 HTTP를 사용합니다. 맥북 화면은 루프백에만 열리고 영상 수신기는 선택한 로컬 IPv4 주소의 8736 포트에 열립니다. 여러 네트워크가 연결된 맥에서는 `--listen`으로 아이폰과 통신할 수 있는 맥북 IP를 지정할 수 있습니다.

## 실행 환경과 검증

맥 수신기는 이 폴더의 `models/pose_landmarker.task`를 기본으로 엽니다. 다른 모델을 사용하려면 `--model`로 경로를 지정하세요. [모델 출처](models/NOTICE.md)

기존 Record3D 수신기는 해당 바인딩이 설치된 환경에서 `--record3d`로 선택할 수 있습니다.

```sh
# 처음 준비할 때, ai/lidar-pose 폴더에서
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python viewer.py --demo --port 8735 --open
```

모의 입력은 알려진 각도로 회전한 합성 3D 좌표를 깊이 영상에 투영합니다. 아이폰 없이 확인하려면 화면에서 **정면 기준 잡기**를 누르세요. 로컬 서버는 터미널에서 Ctrl+C로 종료할 수 있습니다.
