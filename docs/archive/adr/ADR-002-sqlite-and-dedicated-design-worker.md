# ADR-002：SQLite 与专用 Design Worker

- 状态：Accepted
- 日期：2026-09-02
- 关联：[总体架构](../../architecture.md) · [后端架构](../../backend.md)

## 背景

设计任务包含长时间计算、外部 CRISPRitz 进程、进度、取消、超时和崩溃恢复。首期目标是单机或小规模 Docker Compose 部署，引入 Redis/Celery/PostgreSQL 会扩大运维面，但在 FastAPI 请求线程或 BackgroundTasks 中执行又无法提供可靠任务语义。

## 决策

首期使用 SQLite 保存业务和任务元数据，并运行独立的专用 Design Worker：

- API 只在短事务中创建/管理任务。
- Worker 通过原子条件更新、lease 和 heartbeat 领取任务。
- 每个任务在独立子进程中运行，外部命令受限。
- SQLite 开启 WAL、`busy_timeout`，进度写入限频。
- 大型结果和日志保存在任务目录，SQLite 记录元数据与相对路径。
- Repository 隔离持久化细节；首期数据库实现为 SQLite。

## 影响

- 部署简单，仍具备持久任务、取消和恢复能力。
- 必须严格控制短事务、并发和文件系统锁语义。
- SQLite 的适用范围是单机 Worker 和中低写入吞吐；达到多主机或高吞吐触发条件时另立 ADR。

## 备选方案评估

- FastAPI BackgroundTasks：进程重启、状态恢复和取消能力不足。
- Celery/Redis：首期复杂度和运维成本高于收益。
- 通用 Job 平台：会稀释 DesignTask 的领域状态和诊断语义。

## 验证

- 并发领取测试证明一个任务只被一个 Worker 持有。
- 崩溃、lease 过期、取消和 API 重启均有集成测试。
- Worker 运行阶段仅在领取、心跳和状态变更时使用短事务。
