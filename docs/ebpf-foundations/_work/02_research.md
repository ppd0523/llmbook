---
title: 조사 노트
status: final
owner: agent
---

# 조사 노트

| 근거 | 적용 범위 |
|---|---|
| [Linux 커널 eBPF verifier](https://docs.kernel.org/bpf/verifier.html) | 레지스터 타입, 포인터, 초기화된 스택 등 적재 전 정적 검사 |
| [Linux 커널 BPF maps](https://docs.kernel.org/bpf/maps.html) | 프로그램 간 또는 사용자 공간과 커널 사이에 상태 공유 |
| [Linux 커널 libbpf Overview](https://docs.kernel.org/bpf/libbpf/libbpf_overview.html) | 열기·적재·연결·정리 단계, BTF와 CO-RE의 역할 |
| [bpftrace 0.20.2 참조](https://github.com/bpftrace/bpftrace/blob/v0.20.2/docs/reference_guide.md) | `pid`, `tid`, `$1`, `args.ret`, `count()`, `hist()`, `nsecs`, `delete()` |
| [Linux v6.8 syscall 추적점 구현](https://github.com/torvalds/linux/blob/v6.8/kernel/trace/trace_syscalls.c) | 종료 추적점의 `ret` 필드와 시스템 호출 결과 |

Ubuntu 24.04 LTS의 x86-64 환경을 실습 기준으로 삼고, 도구 문법은 bpftrace 0.20 계열을 기준으로 한다. 배포판 업데이트나 커널 설정이 달라질 수 있어 실습 앞에서 실제 추적점과 필드를 확인한다.

| 추가 근거 | 적용 범위 |
|---|---|
| [Linux eBPF syscall](https://docs.kernel.org/userspace-api/ebpf/syscall.html) | 사용자 공간에서 프로그램 적재와 맵을 관리하는 인터페이스 |
| [Linux BPF ring buffer](https://docs.kernel.org/bpf/ringbuf.html) | 개별 관측 레코드를 사용자 공간으로 전송할 때의 용도와 실패 조건 |
| [bpftool feature 매뉴얼 v7.5.0](https://github.com/libbpf/bpftool/blob/v7.5.0/docs/bpftool-feature.rst) | 기능 검사와 호출자 권한의 관계 |
| [Linux tracepoints](https://docs.kernel.org/trace/tracepoints.html) | 커널 코드가 제공하는 계측 지점 |
| [Linux AF_XDP 문서](https://www.kernel.org/doc/html/latest/networking/af_xdp.html) | XDP 연결에서 모드에 따라 달라지는 드라이버 지원 |
| [Linux LSM BPF Programs](https://docs.kernel.org/bpf/prog_lsm.html) | 보안 연결 지점과 정책 적용 |
