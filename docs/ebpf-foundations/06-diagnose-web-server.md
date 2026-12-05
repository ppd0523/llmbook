# 웹서버의 느린 요청 진단하기

HTTP 요청 전체에 200 ms가 더 걸렸다면 파일을 여는 데도 200 ms가 더 걸렸을까요? 이 실습에서는 한 요청당 파일을 한 번 여는 작은 Python 서버를 띄웁니다. 지연을 넣기 전후로 HTTP 응답 시간과 eBPF로 잰 파일 열기 시간을 비교합니다.

## 실습 준비

[파일 열기 실습](03-count-file-opens.md)과 같은 Linux VM에서 Python과 bpftrace를 사용하며, HTTP 요청에는 `curl`이 필요합니다. 서버는 VM 내부의 루프백 주소 `127.0.0.1`에만 연결을 받습니다. 예제 명령은 각 터미널의 현재 디렉터리에서 실행합니다.

1. 터미널 A에서 서버를 시작하고 PID를 기록합니다. 포트 8765가 이미 사용 중이면 서버와 아래 `curl` 명령에서 함께 바꿉니다.

    ```bash
    python3 -u - <<'PY'
    import os
    import time
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ("/fast", "/slow"):
                self.send_error(404)
                return
            if self.path == "/slow":
                time.sleep(0.2)

            fd = os.open("/dev/null", os.O_RDONLY)
            os.close(fd)
            body = b"OK\n"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 8765), Handler) as server:
        print(f"PID={os.getpid()}")
        server.serve_forever()
    PY
    ```

2. 터미널 B에서 두 경로가 모두 HTTP 200을 내는지 확인합니다. 초기 요청은 서버를 예열하는 데만 쓰고 뒤의 집계에는 포함하지 않습니다.

    ```bash
    for route in fast slow; do
      curl -fsS -o /dev/null -w "$route %{http_code} %{time_total} s\n" \
        "http://127.0.0.1:8765/$route"
    done
    ```

    `time_total`은 클라이언트가 느낀 전체 시간(초)입니다. 가벼운 실습 VM에서는 `slow`가 `fast`보다 대략 0.2초 길게 나옵니다. 측정값에는 로컬 연결, HTTP 처리와 스케줄링 시간도 포함됩니다.

## 두 경로를 따로 측정하기

1. 터미널 C에서 [지연 분포 실습](04-measure-latency.md#collect-latency)의 스크립트를 서버 PID로 실행합니다. 연결 메시지가 나올 때까지 기다립니다.
2. 터미널 B에서 `fast` 요청을 5회 보냅니다. 오류가 나면 해당 회차를 중단하고 원인을 확인합니다.

    ```bash
    route=fast
    for i in 1 2 3 4 5; do
      curl -fsS -o /dev/null -w "$route %{http_code} %{time_total} s\n" \
        "http://127.0.0.1:8765/$route" || break
    done
    ```

3. 터미널 C에서 Ctrl+C를 눌러 `@samples`와 `@latency_ns`를 기록합니다. 같은 PID에 새 추적을 시작하고, 터미널 B에서 `route=slow`로 바꿔 5회 실행한 뒤 결과를 기록합니다. 경로마다 추적을 새로 시작해야 맵이 섞이지 않습니다.
4. 비교를 마치면 터미널 C의 추적을 끝내고 터미널 A에서 Ctrl+C로 서버를 종료합니다.

## 두 측정값을 해석하기

| 관측값 | 확인할 내용 |
|---|---|
| `curl`의 HTTP 코드와 시간 | 두 경로 모두 200인지 확인합니다. 실습 환경이 안정적이라면 `/slow`의 시간이 대략 0.2초 더 깁니다. |
| `@samples` | 두 회차 모두 5가 예상됩니다. 다른 프로세스 PID를 관측했거나 서버가 추가 파일을 열었다면 표본 수가 달라질 수 있습니다. |
| `@latency_ns` | 히스토그램 구간은 달라질 수 있지만, 의도한 0.2초 대기는 파일 열기 **전에** 발생합니다. 그 시간은 시스템 호출 진입과 반환 사이에 들어가지 않습니다. |

이 예에서 지연의 위치는 Python 코드로 확인할 수 있습니다. 실제 서비스에서 파일 열기 지연이 낮게 나왔다면, 파일 열기 호출 전체가 느려지지 않았다는 단서일 뿐입니다. 애플리케이션 대기 시간을 직접 측정하거나 CPU·네트워크 신호를 더 수집해 원인 후보를 좁힙니다. 이 실습에서는 요청을 순차로 보내 측정 구간을 직접 나눴습니다. 실제 서버에서는 여러 요청이 같은 작업자에서 겹치므로 PID나 시각만으로 커널 이벤트를 특정 HTTP 요청과 일대일로 대응시키면 안 됩니다.

## 실제 웹서버에 적용하기

| 서비스에서 보이는 신호 | eBPF로 확인할 후보 | 함께 볼 애플리케이션 신호 |
|---|---|---|
| 정적 파일 응답만 느림 | 파일 열기 실패율과 지연, 필요하면 별도의 블록 I/O 지연 | 정적 파일 경로, 캐시 적중률 |
| 요청이 느리고 작업자의 CPU 사용률이 높음 | CPU 실행 지점을 주기적으로 표본화한 프로파일 | 요청 경로, 트래픽량, 처리 로직 |
| 업스트림 응답 대기가 길어짐 | 해당 연결의 TCP 재전송이나 연결 수립 시간 | DNS, TLS, 업스트림 처리 시간, 타임아웃 기록 |

먼저 서버 지표에서 느린 요청의 범위를 정합니다. 다음으로 관련 프로세스, 서비스나 연결에 한해 짧게 수집합니다. 시스템 신호와 애플리케이션 신호의 시간대가 맞는지 확인하고, 관측 결과를 바탕으로 입력이나 조건을 바꿔 다시 측정합니다. 높은 재전송률과 느린 응답이 함께 보이더라도, 그 사실만으로 네트워크가 유일한 원인이라고 할 수는 없습니다.

## 변형 과제

실습 서버에서 `if self.path == "/slow":`와 그 안의 `time.sleep(0.2)`를 함께 `os.close(fd)` 다음으로 옮깁니다. 서버를 다시 시작하고 새 PID로 추적합니다. `/slow`의 HTTP 시간과 파일 열기 시간이 각각 어떻게 될지 예측하세요.

??? note "기대 결과"
    HTTP 응답을 보내기 전에 0.2초를 기다리므로 `/slow`는 여전히 더 느립니다. 대기가 파일 열기 호출 바깥에 있으므로 이번에도 `openat` 지연에 추가되지 않습니다. 서버를 재시작하면 PID가 바뀌므로 새 PID로 추적합니다.
