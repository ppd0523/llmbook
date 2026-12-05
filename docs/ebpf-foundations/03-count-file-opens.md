# 파일 열기 시도와 실패 세기

지정한 프로세스에서 파일 열기 세 번을 관측합니다. 정상 파일을 두 번 열고 존재하지 않는 파일을 한 번 열면, bpftrace 종료 시 전체 3회와 실패 1회가 표시됩니다.

## 준비 조건

Ubuntu 24.04 LTS x86-64 가상 머신과 관리자 권한이 필요합니다. 스크립트는 배포판의 bpftrace 0.20 계열 문법을 기준으로 합니다. 터미널 A에서는 추적을, 터미널 B에서는 입력 생성을 맡습니다. 모든 명령은 각 터미널의 현재 디렉터리에서 실행할 수 있습니다.

1. 터미널 A에서 도구를 설치하고 환경을 확인합니다.

    ```bash
    sudo apt update
    sudo apt install bpftrace python3
    uname -r
    bpftrace --version
    sudo bpftrace -l 'tracepoint:syscalls:sys_*_openat'
    sudo bpftrace -lv 'tracepoint:syscalls:sys_exit_openat'
    ```

    진입·반환 이벤트가 목록에 있고, 반환 이벤트의 필드 목록에 `ret`이 있어야 합니다. `openat`은 프로그램이 운영체제에 파일 열기를 요청할 때 사용하는 **시스템 호출(system call)** 중 하나입니다.

## 입력을 만들고 결과 확인하기

1. 터미널 B에서 다음 명령을 실행합니다. 첫 줄에 표시되는 PID를 메모하고, 입력 대기 상태를 유지합니다.

    ```bash
    python3 -u -c '
    import os
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        present = os.path.join(directory, "present")
        missing = os.path.join(directory, "missing")
        with open(present, "w"):
            pass

        print(f"PID={os.getpid()}")
        input("추적이 시작되면 Enter: ")
        for path in (present, present, missing):
            try:
                fd = os.open(path, os.O_RDONLY)
            except FileNotFoundError:
                print("열기 실패: 파일 없음")
            else:
                os.close(fd)
                print("열기 성공")
        input("집계를 확인한 뒤 Enter: ")
    '
    ```

2. 터미널 A에서 `12345`를 실제 PID로 바꾸고 추적을 시작합니다. 스크립트가 이벤트에 연결됐다는 메시지를 기다립니다.

    ```bash
    sudo bpftrace -e '
    tracepoint:syscalls:sys_exit_openat
    /pid == $1/
    {
      @attempts = count();
      if (args.ret < 0) {
        @failed = count();
      }
    }' 12345
    ```

3. 터미널 B에서 Enter를 한 번 눌러 호출을 일으킵니다. 터미널 B에 성공이 두 줄, 실패가 한 줄 나오면 터미널 A에서 Ctrl+C를 눌러 집계를 확인합니다. 그다음 터미널 B에서 Enter를 눌러 임시 디렉터리를 정리하고 종료합니다.

    ```text
    @attempts: 3
    @failed: 1
    ```

## 스크립트 읽기

`/pid == $1/`은 관측할 프로세스를 고르는 조건입니다. `pid`는 이벤트가 일어난 프로세스의 ID, `$1`은 스크립트에 넘긴 첫 번째 인자입니다. `args.ret`은 커널이 반환한 값입니다. `openat`이 성공하면 열린 파일을 가리키는 0 이상의 정수인 **파일 디스크립터**가 돌아오고, 커널 수준에서 실패하면 음수 오류 코드가 돌아옵니다. `count()`는 조건에 맞는 이벤트의 횟수를 누적합니다. 이 예제에서는 결과 맵을 별도로 출력하지 않아도 bpftrace 종료 시 자동으로 표시합니다.

## 출력이 기대와 다를 때

| 증상 | 확인할 점 |
|---|---|
| 이벤트가 목록에 없음 | 커널의 추적점 노출과 `/sys/kernel/tracing` 접근을 확인합니다. 컨테이너를 쓰고 있다면 실습 VM에서 시도합니다. |
| 적재나 연결 단계에서 권한 오류 | 관리자 권한 여부와 VM의 커널 보안 정책을 확인합니다. |
| 집계가 나오지 않음 | PID와 이벤트 이름, 추적 연결이 완료된 뒤 입력을 실행했는지 확인합니다. `openat2` 같은 별도 호출은 `openat` 집계에 포함되지 않습니다. |
| 3회보다 많이 나옴 | 추적 전에 입력이 준비됐는지 확인합니다. 터미널 B에서 마지막 Enter를 먼저 누르면 임시 파일 정리 과정이 관측 구간에 들어갈 수 있습니다. |

## 변형 과제

입력 코드의 `(present, present, missing)`을 `(present, missing, missing, missing)`으로 바꿔 다시 실행합니다. 입력 프로세스의 PID가 달라지므로 새 PID를 사용합니다.

??? note "기대 결과"
    `@attempts: 4`, `@failed: 3`입니다. 실패 비율은 해당 프로세스의 관측 구간에서 3/4, 즉 75%입니다. 이 수치를 시스템 전체로 일반화할 수는 없습니다.

## 참고자료

- bpftrace 프로젝트, [0.20.2 Reference Guide](https://github.com/bpftrace/bpftrace/blob/v0.20.2/docs/reference_guide.md)
- Linux 커널 구현, [v6.8 trace_syscalls.c](https://github.com/torvalds/linux/blob/v6.8/kernel/trace/trace_syscalls.c)
