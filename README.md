# S3-MINI-023 — 企业资料变更申请接口

ClawHunt 工单 **#2131** 的隔离实现：会员端读取企业资料、提交变更申请、查询最近申请及撤回待处理申请。

## 范围与对接边界

- `GET /api/mini/me/enterprise` 只返回会员端可读字段：`short_name`、`logo_url`、`intro`、`industry_tags`、`offer_tags`、`need_tags`、`employee_scale`、`street_code`。
- `POST /api/mini/me/enterprise/change-requests` 从当前 S2-CRM profile 读取 old value，不接受客户端提供的旧值；只有确实变化的字段进入 `diff`。`industry_tags`、`offer_tags`、`need_tags` 按元素集合比较，顺序变化不构成修改。变更请求和 `enterprise_change.submitted` outbox 事件在同一个事务提交。
- 对同一 `org_id + enterprise_id`，部分唯一索引保证最多只有一条未软删除的 `pending` 请求；应用层冲突响应为 409 `PENDING_REQUEST_EXISTS`。
- `GET /api/mini/me/enterprise/change-requests/current` 返回最近申请状态及驳回原因。尚无申请时返回空的 `id/status/reject_reason`。
- `POST /api/mini/me/enterprise/change-requests/{id}/cancel` 只允许撤回 pending 申请，状态变更使用条件更新避免并发重复撤回。
- `legal_name`、`unified_social_credit_code`、`member_level` 只作为 CRM stub 的不可写字段；提交任一字段会返回 422 `FIELD_NOT_EDITABLE`。
- `employee_scale` 的正式枚举来自 S2-CRM；本仓库通过本地 CRM adapter profile 的 `employee_scale_options` 提供枚举 catalog，没有擅自固定客户业务枚举值。
- 当前 `EnterpriseProfile` 是本单独立运行所需的最小 **S2-CRM adapter fixture**，不是 CRM 主数据的另一份权威副本。接入环境应把 `_profile_for()` 替换为 CRM repository/service，并沿用已认证 principal 的企业/租户作用域。
- IAM 通过 `X-User-Id`、`X-Org-Id`、`X-Site-Id`、`X-Enterprise-Id`、`X-Role` 展示可信身份适配点；这些头只能由验证过身份的内部网关注入。不得将当前 stub 直接暴露到公网。
- 文本使用本地规则拦截控制字符、HTML 标记、可执行协议，以及手机号、邮箱和常见即时通信联系方式模式；不调用外部审查或数据工具。此确定性检查不等价于完整语义内容审核。
- 所有测试数据均为虚构；未使用客户真实企业或个人信息。

## 运行

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
DATABASE_URL=sqlite+pysqlite:///./dev.db .venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

生产目标为 PostgreSQL 16；将 `DATABASE_URL` 设置为 PostgreSQL 连接串。PostgreSQL 使用原生 `JSONB`，本地 SQLite 只用于开发与轻量验证。

示例请求（UUID 均为虚构）：

```bash
curl -H 'X-User-Id: a0000000-0000-4000-8000-000000000004' \
  -H 'X-Org-Id: a0000000-0000-4000-8000-000000000001' \
  -H 'X-Site-Id: a0000000-0000-4000-8000-000000000002' \
  -H 'X-Enterprise-Id: a0000000-0000-4000-8000-000000000003' \
  -H 'X-Role: enterprise_admin' \
  http://127.0.0.1:8000/api/mini/me/enterprise
```

测试直接在此任务仓库中执行：

```bash
.venv/bin/python -m pytest -q
```

## 验收映射

| 验收标准（原文） | 对应实现 | 可复现验证 |
|---|---|---|
| pytest 覆盖提交、无变化 422、重复提交 409、撤回、非企业管理员 403、修改不可编辑字段 422 | `tests/test_enterprise_change_requests.py` | `.venv/bin/python -m pytest -q tests/test_enterprise_change_requests.py` |
| 测试断言 diff 只包含实际发生变化的字段 | `test_submit_generates_server_side_diff_and_outbox`，另验证标签顺序差异被视作无变化 | `.venv/bin/python -m pytest -q tests/test_enterprise_change_requests.py` |
| alembic upgrade head 与 downgrade -1 均成功（附输出） | `migrations/versions/0001_enterprise_change_requests.py`、`tests/test_migration_roundtrip.py` | `.venv/bin/python -m pytest -q tests/test_migration_roundtrip.py`；`scripts/migration-check.sh` 产生 `evidence/migration-check.txt` |

## 迁移与测试数据库安全

- 每个交付仓库独立维护依赖、迁移与 `.venv`；本实现不导入其他工单目录代码。
- `scripts/migration-check.sh` 使用仓库内唯一临时 SQLite 数据库，运行 `alembic upgrade head`、`alembic downgrade -1`、再 upgrade 确认；不连接或清理共享数据库。
- pytest 使用进程内 SQLite 数据库，不要求或清理共享 PostgreSQL schema。PostgreSQL 16 环境仍需在集成时复验 native JSONB 和并发索引行为。

## 本单未包含

员工审核端、实际 S2-CRM/IAM 接口调用、小程序页面、外部内容安全服务、真实身份/企业数据及平台交付提交。
