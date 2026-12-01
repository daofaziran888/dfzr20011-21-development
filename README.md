# 水域生态巡护记录

巡护员、监测员和河长在移动端中记录水域生态巡护路线、水质采样与岸线变化，支持离线工作、断网回传和现场照片归档。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 巡护路线 | `patrol_route` | 路线 | 路线名称、起止点位、巡护频次 |
| 水质采样 | `water_sample` | 采样记录 | 采样点、pH值、溶解氧、采样日期、样瓶编号、河段 |
| 样瓶复测领取单 | `retest_pickup` | 领取单（按瓶） | 领取单编号、河段、样瓶编号、原登记编号、原始低值读数、复测时限、领取单状态 |
| 复测候选读数 | `retest_candidate` | 复测候选 | 候选编号、原登记编号、复测读数、复测人、到达序号、候选状态 |
| 复测正式回执 | `retest_receipt` | 正式回执 | 回执编号、采纳读数、复测人、签发人、签发时间 |
| 水质告警 | `water_alert` | 告警记录 | 告警编号、最初低值读数、阈值快照、复核结论、采纳读数、正式回执编号 |
| 岸线变化 | `bankline` | 岸线记录 | 观测点位、变化类型、变化幅度 |
| 物种观察 | `species` | 物种记录 | 物种名称、个体数量、观察生境 |
| 气象观测 | `weather` | 气象记录 | 观测时间、气温、风速 |
| 现场影像 | `photo` | 影像记录 | 拍摄位置、拍摄时间、图片描述 |
| 污染事件 | `pollution` | 事件记录 | 事件描述、发现位置、污染类型 |
| 监测设备 | `device` | 设备 | 设备编号、设备类型、安装位置 |
| 离线同步 | `offline_sync` | 同步队列 | 同步类型、数据条数、创建时间 |
| 任务派发 | `dispatch` | 任务单 | 任务内容、指派人员、执行时段 |
| 月度简报 | `report` | 简报 | 简报周期、覆盖河段、异常项数 |
| 整改督办 | `rectify` | 整改单 | 整改事项、责任单位、整改期限 |
| 季度评估 | `season_report` | 评估报告 | 评估指标、数据来源、评分结果 |
| 本底调查 | `baseline` | 调查记录 | 调查区域、调查方法、调查人员 |
| 预警阈值 | `warning` | 阈值配置 | 监测指标、预警上限、预警下限 |
| 巡护船艇 | `vehicle` | 船艇记录 | 船艇编号、船艇类型、巡航里程 |
| 协调会议 | `meeting` | 会议记录 | 会议主题、参会单位、决议事项 |
| 界桩标识 | `marker` | 界桩 | 界桩编号、经纬度、设置日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 样瓶复测领取与告警复核链路

水质采样手机页（`/water_sample`）顶部和每行的「按登记编号定位复测」入口进入
`/retest_pickup`（`frontend/src/views/RetestPickupView.vue`，移动端卡片式页面）。
预警阈值页 `/warning` 升级为「告警复核 + 阈值配置」中心（`WarningCenterView.vue`），
告警复核必须使用样瓶复测领取单办理。

场景数据（种子）：淠河中段 07（`WATE-20261128-07` / `YP-07`，最初溶解氧 4.12mg/L，
阈值快照 WARN-0001 v1.0 下限 5.0mg/L）与 08（`WATE-20261128-08` / `YP-08`，4.68mg/L）
各有一张领取单和一条待复核告警；另有 `WATE-20261201-09`（YP-09）为同点位不同日期的
例行采样，只作对照，不会被追溯为 07 瓶复测。

业务规则与接口（领域逻辑在 `backend/app/services/retest_pickup.py`）：

- 追溯：`GET /api/cross/retest/trace?原登记编号=...&河段=...` 严格按原登记编号 + 河段
  （AND）追到领取单、候选、告警、回执；同点位不同日期采样单列对照。
- 复采请求到达：`POST /api/retest_pickup/{pickup_id}/retest-requests`，校验复测读数数值、
  复测人、复测时限、采样合规；同一瓶多份候选按到达序号排序。手机离线时先入 localStorage
  队列，恢复联网后 `syncOfflineQueue` 对复测请求**逐条顺序** POST，保证两个请求先后抵达。
- 采纳唯一正式复测：`POST /api/retest_pickup/{pickup_id}/candidates/{candidate_id}/adopt`；
  采纳即生成 `retest_receipt` 正式回执，同瓶其余有效候选转为「待复查材料」；
  已办结领取单不能再报送/采纳第二份正式复测，手机卡片明确显示领取单是否还能用。
- 告警复核：`POST /api/water_alert/{alert_id}/review`，结论为「仍待复查」（告警状态
  `待复查`）或「可以结束」（`已结束`）；复核时可直接选定候选并原子完成采纳。
  没有复测候选的瓶（如 08）复核被拒绝，不会随 07 一起完成。
- 阈值调整：`POST /api/warning/{id}/adjust` 追加 `阈值调整历史`；告警行保存触发时刻的
  阈值快照，事后调整阈值不改写历史告警，仍可对照最初低值读数与采纳复测人。

后端场景回归测试：

```bash
cd backend
WORKBENCH_DB=/tmp/retest_test.sqlite3 .venv/bin/python -m unittest tests.test_retest_workflow -v
```

浏览器端到端脚本（需先启动后端 8000 与前端 5173，并安装 Playwright Chromium）：

```bash
node /workspace/e2e/retest-flow.mjs
```
