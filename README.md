# IP 产出物推送复核队列与审核结果回写

个人 IP 内容助手（Stage v · AI 辅助工具）的复核队列对接模块：流水线在 `push_review` 步骤把四类 AI
产出（章节、节目介绍、金句候选集、切片脚本）送进平台统一复核队列（L1），接收带 HMAC 签名的
复核结果回调并回写状态，提供采纳率统计。模块**不提供任何把产出直接对外发布或发送的接口**。

> 所有数据均为虚构演示数据；仓库不含任何真实个人信息、企业信息或客户名称。

## 1. 范围

1. `push_review` 为每个产出物创建 1 条 L1 复核条目，携带项目 ID、产出类型、版本号、待处置敏感标记数、`prompt_version`。
2. 产出物 `review_status` 由 `draft` 改为 `in_review`，并保存 `review_item_id`。
3. `POST /api/ip/review-callbacks` 接收 `approved` / `rejected` 与意见，回写 `review_status`；被驳回的产出保留意见，可重新生成。
4. 回调校验 HMAC 签名（密钥只从环境变量读取），重复回调幂等（`event_id` 唯一 + 行锁）。
5. 只有 `approved` 且嘉宾已确认的产出才能导出为**本地发布稿**；另统计每类产出的采纳率。

## 2. 技术栈与目录

Python 3.11+ / FastAPI / SQLAlchemy 2 / Alembic / PostgreSQL 16（psycopg 3 同步驱动）。

```
app/
  main.py                 FastAPI 应用与错误处理
  config.py               环境变量（数据库、回调密钥、租户默认值）
  models.py               6 张业务表（统一 id/org_id/site_id/created_at/created_by/updated_at/deleted_at）
  security.py             HMAC 规范串、重放窗口、常量时间比较
  route_policy.py         路由清单与「禁止外发」策略（审计脚本的唯一事实源）
  services/
    generation.py         产出物生成桩 + 敏感标记扫描 + 发布稿渲染
    review_queue.py       复核队列接口桩（ReviewQueueClient / StubReviewQueueClient）
    pipeline.py           generate -> sensitive_scan -> push_review
    callbacks.py          回调落账、行锁、幂等、状态回写
    export.py             嘉宾确认与唯一导出路径（双层门槛）
    adoption.py           分类采纳率
  api/                    项目、产出物、回调、报表路由
alembic/versions/         初始迁移（6 张表、部分唯一索引）
scripts/route_inventory.py  路由清单检查（AC3）+ 反向对照 --self-test
scripts/smoke_demo.py       一条命令演示流水线与回调
tests/                    26 个 pytest 用例
```

## 3. 环境变量

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | 应用数据库连接串（`postgresql+psycopg://...`） |
| `TEST_DATABASE_URL` | 测试 | 一次性测试库；不设时回退到 `DATABASE_URL` |
| `IP_REVIEW_CALLBACK_SECRET` | 回调 | 与复核队列共享的 HMAC 密钥，缺失时回调返回 401 |
| `IP_REVIEW_CALLBACK_TOLERANCE_SECONDS` | 否 | 时间戳重放窗口，默认 300 |
| `IP_REVIEW_QUEUE_MODE` | 否 | 默认 `stub`（接口桩） |
| `IP_DEFAULT_ORG_ID` / `IP_DEFAULT_SITE_ID` / `IP_DEFAULT_ACTOR_ID` | 否 | 无租户头时的演示默认值 |

配置与密钥只从环境变量读取，仓库内没有任何口令或令牌；`.env.example` 只有键名。

## 4. 从零运行

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DATABASE_URL='postgresql+psycopg://<user>:<password>@<host>:5432/ip_review'
export IP_REVIEW_CALLBACK_SECRET='<shared-secret>'
python -m alembic upgrade head
python -m uvicorn app.main:app --port 8000
```

OpenAPI 位于 `/api/ip/openapi.json`；`GET /healthz` 用于存活探测。

## 5. 测试

```bash
export TEST_DATABASE_URL='postgresql+psycopg://<user>:<password>@<host>:5432/ip_review_test'
export IP_REVIEW_CALLBACK_SECRET='demo-hmac-secret-for-tests'
python -m pytest -q
python scripts/route_inventory.py            # AC3 审计，退出码 0
python scripts/route_inventory.py --self-test # 反向对照，证明审计能变红
python scripts/smoke_demo.py                 # 可选：真实 JSON 演示
```

`tests/conftest.py` 会自动对测试库执行 `alembic upgrade head`，并在每个用例前清空业务表。
测试日志见 `docs/test-log.txt`，演示输出见 `docs/smoke-output.txt`。

## 6. 验收标准对照

| AC | 覆盖用例 | 说明 |
| --- | --- | --- |
| 1. 一次完整流水线为 4 类产出各创建 1 条 L1 复核条目 | `tests/test_pipeline_review.py::test_pipeline_creates_one_l1_item_for_each_of_four_types` | 复核队列为本地接口桩；断言 4 条 L1、类型/版本/敏感标记数/`prompt_version`/`review_item_id` 对应 |
| 2. 签名错误返回 401、重复回调不重复改状态 | `tests/test_callbacks.py`（7 个用例） | 含错误密钥、缺头、过期时间戳、同 `event_id` 重放、同决定新 `event_id`、冲突改判 409、并发双回调只生效一次 |
| 3. 路由清单确认无免复核外发接口 | `tests/test_route_inventory.py` + `scripts/route_inventory.py` | 14 条路由全部登记且 `external_send=false`；源码扫描无外发客户端 |

## 7. 复核队列对接点（接口桩先在）

本模块只定义契约，不直连平台服务。评审环境使用 `StubReviewQueueClient`：条目写入本库
`ip_review_queue_items`，字段与真实队列一一对应，便于集成测试与联调。

真实服务上线时替换 `app/services/review_queue.py::get_review_queue_client()`，按下列契约调用平台
复核队列的「创建复核条目」接口（由平台工单提供，本单不实现网络调用）：

```json
{
  "source_module": "ip_content_assistant",
  "source_type": "ip_artifact",
  "org_id": "<uuid>", "site_id": "<uuid>", "project_id": "<uuid>", "artifact_id": "<uuid>",
  "artifact_type": "chapter|episode_intro|quote_candidates|clip_script",
  "artifact_version": 1, "level": "L1",
  "sensitive_flag_count": 2, "prompt_version": "pv-2026-12-07"
}
```

对接约定：

- `level` 固定 `L1`；`sensitive_flag_count` 为 0 时也必须创建条目（本单不允许跳过复核）。
- 调用失败时流水线整体回滚（`IPPipelineRun.status=failed` 由调用方重跑），不会留下「已送审但无条目」的产出。
- 条目的 `id` 即 `review_item_id`，回写到产出物；同一 `(artifact_id, artifact_version)` 有部分唯一索引，重复送审返回原条目。

## 8. 回调协议

请求头：`X-IP-Signature: sha256=<hex>`、`X-IP-Timestamp: <unix 秒>`。

签名规范串：`<timestamp>.<原始请求体字节>`，算法 `HMAC-SHA256`，密钥来自 `IP_REVIEW_CALLBACK_SECRET`；
服务端常量时间比较，时间戳偏差超过窗口返回 401（`timestamp_out_of_tolerance`）。

```json
{"review_item_id": "<uuid>", "event_id": "evt-0001",
 "decision": "approved|rejected", "comment": "复核意见"}
```

幂等语义（`ip_review_callbacks.event_id` 唯一）：

- 同一 `event_id` 再次到达：200，`applied=false, idempotent=true`，不写业务状态、不改 `reviewed_at`。
- 不同 `event_id` 但决定相同：200，`applied=false, idempotent=true`，只落账不重复改状态。
- 已决定后改判：409 `review_item_already_decided`。
- 并发重复回调：`SELECT ... FOR UPDATE` 锁条目行 + 事件唯一约束，只允许一次生效（有用例）。

## 9. 状态机与导出边界

```
draft --push_review--> in_review --approved--> approved --guest-confirm--> approved+confirmed --export--> 发布稿
                                   \--rejected--> rejected --regenerate--> 新版本 draft
```

- 送审只接受 `draft`；重生成只接受 `rejected`，生成新版本（`version+1`）并保留旧版本与驳回意见。
- 导出仅一条路径 `POST /api/ip/artifacts/{id}/export`，双重门槛：`review_status=approved` 且
  `guest_confirmed_at` 非空；只返回本地 `ip_publish_drafts` 草稿，不调用任何外部通道。
- `scripts/route_inventory.py` 断言：路由清单 14 条、外发路由 0、外发令牌命中 0、源码外发客户端 0、
  导出路由守卫必须为 `approved,guest_confirmed`。

## 10. 采纳率口径

`GET /api/ip/adoption-rates?project_id=...` 的主指标按订单口径：`adoption_rate = approved_count / total_artifacts`
（分母是该类型全部版本数，含 draft/in_review，保留 4 位小数），返回体 `denominator = "total_artifacts"`。

同时附带「已完成决策」口径作为附加字段：`adoption_rate_reviewed = approved_count / (approved + rejected)`
（保留 3 位小数，`denominator_reviewed = "reviewed_artifacts(approved+rejected)"`），仅供评审吞吐参考，
不改变主指标。每行另返回 `approved_count`、`rejected_count`、`total_reviewed`、`total_artifacts`。
无产出时两条比率均为 0。

## 11. 环境说明

开发与验收使用本机 PostgreSQL 16.16 实例的 15433 端口。该实例**未安装 pg_trgm 扩展**；本单的
复核队列、回调幂等与采纳率统计都不需要相似度或模糊匹配，因此不依赖 pg_trgm。若后续工单需要
模糊检索，可改用同机 15435 端口（PostgreSQL 16.16 + pg_trgm 1.6，同一套环境变量切换）。

## 12. 已知边界

- 鉴权与租户头（`X-Org-Id` / `X-Site-Id` / `X-Actor-Id`）由平台网关注入；本模块只做租户隔离校验，不实现登录。
- 复核队列为接口桩；真实队列服务与回调发送方属平台其他工单，本仓库只定义契约。
- 产出物内容由桩生成器产生（确定性文本，含演示用敏感标记），不接入真实模型服务。
