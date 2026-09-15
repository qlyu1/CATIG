# 发布状态与验收清单

> 当前状态：R1 功能主线已完成，发布验收进行中
> 最后更新：2026-09-04

本文档只维护发布前的剩余工作和验收结果。早期 M0–M6 的逐项实施记录已归档到 [implementation-plan-history.md](implementation-plan-history.md)，日常开发无需继续阅读。

## 当前结论

以下主线已经贯通并通过现有测试：

- Vue 3 用户端：任务向导、预检、提交、历史、刷新恢复、结果、QC、文件预览和下载。
- FastAPI + SQLite：任务、幂等、匿名任务访问、管理员会话、系统设置和审计边界。
- Design Worker：任务领取、lease、heartbeat、并发限制、取消、超时和产物校验。
- 真实算法：human/mouse、CRISPRi/CRISPRa/CRISPR-KO、CRISPRitz、CFD、筛选、QC 和结果产物。
- 交付形态：venv/Conda、Docker 镜像、正式 Compose、本地 Compose、Nginx 和运行时备份恢复。

最近一次代码基线验证：后端 `93 passed`；前端 `13` 个测试文件、`46 passed`，typecheck、lint 和 production build 均通过。

项目已经具备 R1 可用版的功能基础，但在完成下面的发布门禁前，不应标记为正式生产发布。

## 发布前必须完成

### 1. 参考数据可重建

- [x] 完成 `scripts/prepare_reference_data.py`，从原始 FASTA、GTF、FANTOM5、liftover 和 CRISPRitz 数据生成 V2 `reference-data/`；支持显式 FANTOM5 目录、压缩/未压缩 GTF 与 FASTA、临时目录原子替换和资源 checksum。
- [x] 使用小型离线 fixture 验证完整构建、manifest 深度校验、重复构建保护和 raw/output 路径保护；不读取仓库中的大型参考文件。
- [ ] 在目标部署机执行：

  ```bash
  ./scripts/prepare_reference_data.py --raw-dir /data/sgrna/raw --output-dir ./reference-data
  ./scripts/verify_reference_data.py --deep --require-complete
  ```

- [ ] 保存本次资源版本、manifest 和校验结果，确认运行时不依赖 V1 路径。

当前工作区的轻量 manifest 校验已通过；深度 checksum 仍应在目标部署机按发布窗口执行。

### 2. 质量和契约

- [x] 完成 API 契约跨端评审，并在后端测试中校验已提交契约与 FastAPI schema 无漂移。
- [x] 完成 Markdown 相对链接检查。
- [ ] 在干净环境执行后端测试、前端构建和 migration smoke test。
- [ ] 对真实资源执行一次全量算法性能评审，记录 CPU、内存、磁盘和耗时。

### 3. 部署和故障演练

- [x] Compose 两份文件已通过 `docker compose config` 语法校验，并包含 API/前端 liveness healthcheck。
- [ ] 使用 `deploy/compose.yml` 完成一次全新部署，并创建首个管理员。
- [ ] 验证 API/Worker 重启后的任务状态、lease 和产物一致性。
- [ ] 演练磁盘不足、CRISPRitz 失败/超时、任务取消和备份恢复。
- [ ] 验证 Nginx、HTTPS、健康检查、Worker heartbeat 和并发配置。
- [ ] 完成升级、回退和 runtime 替换演练。

### 4. 发布记录

- [ ] 发布说明记录应用版本、算法 Profile、参考数据版本、限制和升级步骤。
- [ ] 审核镜像 tag、`.env` 秘密、资源 checksum、SQLite 备份和宿主机权限。
- [ ] 确认 Git 仅跟踪源码、配置模板、manifest、schema 和小型 fixture。

## R1 之后再评估

这些事项不阻塞当前轮次的轮询式任务流程，但需要产品或工程评审后再排期：

- SSE event-session 和多任务实时事件流。
- interrupted 任务的自动重试、退避与最大 attempt 策略（当前支持用户确认后的显式重新排队）。
- 删除权限、多标签页冲突处理和更细的错误码。
- 更完整的全量资源回归和长期性能基线。

## 验收入口

日常命令集中在根目录 [README.md](../../README.md)；发布前按以下顺序执行：

```bash
./scripts/ops/verify_install.sh
./scripts/verify_reference_data.py --deep --require-complete
cd backend && .venv/bin/pytest
cd ../frontend && pnpm typecheck && pnpm lint && pnpm test && pnpm build
docker compose -f deploy/compose.yml config
```

完成所有“发布前必须完成”项并保留证据后，才将本文档状态改为“R1 已发布”。
