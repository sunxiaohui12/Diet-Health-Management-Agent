# Diet & Health Management Agent

`Diet & Health Management` 是一个基于 LangGraph 编排的健康饮食管理 Agent，面向个人健康评估、饮食建议、每日饮食图片记录与反馈分析。项目同时提供 Web 前端、FastAPI 后端和 CLI 入口。

## 前端界面预览

以下界面为基于当前 Agent 功能通过 vibe coding 方式快速迭代出的 Web 前端，用于展示健康评估、饮食建议和每日饮食上传分析的完整交互流程。

### 1. 健康评估入口

![健康评估入口](front-end%20imgs/1.png)

### 2. 健康指标与健康报告

![健康指标与健康报告](front-end%20imgs/2.png)

### 3. 饮食建议与一日饮食规划

![饮食建议与一日饮食规划](front-end%20imgs/3.png)

### 4. 每日饮食上传

![每日饮食上传](front-end%20imgs/4.png)

### 5. 每日饮食汇总与反馈

![每日饮食汇总与反馈](front-end%20imgs/5.png)

## 功能模块

### 1. 身体健康状况评估与健康报告

用户输入或读取历史画像后，系统会根据身高、体重、年龄、性别、活动水平、目标体重和围度信息生成结构化健康评估。

核心能力：

- BMI 计算与体重状态分类
- BMR 基础代谢计算
- TDEE 每日总消耗估算
- 减脂/维持/塑形目标热量区间
- 腰臀比、肩臀比与体型倾向分析
- 体重变化感知：新体重会与历史记录比较，并进入健康报告
- LLM 生成自然语言健康报告

主要文件：

- `profile.py`：用户画像模型与字段校验
- `metrics.py`：BMI、BMR、TDEE、热量目标和体型分析
- `metrics_report.py`：健康报告 prompt 与 LLM 调用
- `langgraph_pipeline.py`：健康饮食主流程 LangGraph 编排

### 2. 饮食建议与一日饮食规划

系统会根据健康评估结果、用户目标、预算、饮食偏好和饮食限制，生成一日饮食方案和自然语言饮食建议报告。

核心能力：

- 生成早餐、午餐、晚餐、加餐建议
- 计算每日总热量、蛋白质、碳水和脂肪
- 根据饮食限制过滤不适合食物
- 根据预算和目标选择更合适的食物
- LLM 生成自然语言饮食建议

主要文件：

- `diet_planner.py`：结构化饮食规划
- `diet_planner_report.py`：饮食报告 prompt 与 LLM 调用
- `memory.py`：饮食计划写入 episodic memory

### 3. 每日饮食上传与分析

用户可以选择餐次并上传食物图片，系统会调用本地 VLM 识别食物，估算热量和宏量营养，并写入 Agent memory。每日汇总模块会按餐次统计当天摄入，并生成反馈。

支持餐次：

- 早餐：`breakfast`
- 午餐：`lunch`
- 晚餐：`dinner`
- 加餐：`snack`

核心能力：

- 图片食物识别
- 份量标签识别：`small`、`medium`、`large`
- 热量、蛋白质、碳水、脂肪估算
- 图片饮食记录写入 memory
- 按天、按餐次汇总饮食
- 根据目标热量和记录完整性生成反馈
- 根据最近体重和饮食记录生成策略调整建议

主要文件：

- `food_vision_agent.py`：OpenAI-compatible VLM 图片识别
- `food_photo_pipeline.py`：图片识别、热量估算、memory 写入
- `nutrition_mapper.py`：本地营养库匹配与份量换算
- `calorie_estimator.py`：热量与宏量营养估算
- `daily_summary.py`：每日摄入汇总
- `diet_feedback_engine.py`：饮食反馈分析
- `strategy_adjuster.py`：策略调整建议

### 4. Memory 与数据

项目使用轻量 JSON memory 保存用户状态与事件记录。

核心数据：

- `data/user_memory.json`：用户画像、体重历史、健康评估、饮食计划、饮食图片记录等
- `data/food_nutrition_db.json`：本地营养数据库
- `food_rag_kb_50.jsonl`：饮食知识与份量提示 RAG 知识库

Memory 类型：

- structured state：用户画像、体重历史
- semantic memory：长期稳定偏好和限制
- episodic memory：健康评估、饮食计划、图片饮食记录、策略调整

## 核心技术

- LangGraph：编排健康饮食主流程
- FastAPI：提供 Web 后端 API
- React + Vite：提供前端交互界面
- Qwen2.5-VL：本地视觉语言模型，用于食物图片识别
- vLLM OpenAI-compatible server：为 VLM 提供 `/v1/chat/completions` 接口
- LLM 报告生成：健康报告、饮食报告和反馈文本
- JSON Memory：轻量持久化用户画像和事件记录
- 本地营养库 + RAG：食物营养估算和份量提示

## LangGraph 主流程

```mermaid
flowchart LR
  profileInput["用户画像输入"] --> prepareUser["prepare_user 保存画像和体重"]
  prepareUser --> healthReport["generate_health_report 健康评估与报告"]
  healthReport --> dietReport["generate_diet_report 饮食规划与报告"]
  dietReport --> memorySnapshot["load_memory_snapshot 读取记忆快照"]
```

实现文件：`langgraph_pipeline.py`

主节点：

- `prepare_user`：校验画像、保存体重、生成体重变化上下文、同步 memory
- `generate_health_report`：规则评估 + LLM 健康报告
- `generate_diet_report`：饮食规划 + LLM 饮食报告
- `load_memory_snapshot`：返回当前用户 memory 快照

## 每日饮食图片流程

```mermaid
flowchart LR
  uploadImage["上传图片和餐次"] --> vlmRecognize["Qwen2.5-VL 识别食物"]
  vlmRecognize --> calorieEstimate["营养库和 RAG 估算热量"]
  calorieEstimate --> saveMemory["写入 food_photo_estimation memory"]
  saveMemory --> dailySummary["按天和餐次汇总"]
  dailySummary --> feedback["生成饮食反馈和策略调整"]
```

图片记录只有在“识别成功 + 营养估算成功 + 有 user_id”时才会写入 memory。如果识别出的食物不在本地营养库中，需要先补充 `data/food_nutrition_db.json` 或加入手动纠正流程。

## Web 运行方式

### 1. 启动本地 VLM 服务

项目的图片识别默认调用 `http://127.0.0.1:8000/v1`。

示例命令：

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent
CUDA_VISIBLE_DEVICES=1 /root/group-shared/digital-human/conda/envs/sxh_envs/bin/python \
  -m vllm.entrypoints.openai.api_server \
  --model /root/group-shared/digital-human/sunxiaohui/my_Agent/qwen2.5vl-posttraining/Qwen/Qwen2.5-VL-7B-Instruct \
  --served-model-name Qwen/Qwen2.5-VL-7B-Instruct-AWQ \
  --host 127.0.0.1 \
  --port 8000 \
  --trust-remote-code \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.75 \
  --limit-mm-per-prompt '{"image":1}' \
  --enforce-eager
```

### 2. 启动 FastAPI 后端

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent
PYTHONPATH=. /root/group-shared/digital-human/conda/envs/sxh_envs/bin/python \
  -m uvicorn Diet_Manage.web.backend.app:app \
  --host 0.0.0.0 \
  --port 8010
```

健康检查：

```bash
curl http://127.0.0.1:8010/api/health
```

### 3. 启动 React 前端

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent/Diet_Manage/web/frontend
npm install --registry=https://registry.npmmirror.com
npm run dev
```

打开 Vite 输出的地址，例如：

```text
http://localhost:5173/
```

## CLI 运行方式

必须以模块方式运行，不能直接执行 `cli_app.py` 文件。

健康评估与饮食建议：

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent
PYTHONPATH=. /root/group-shared/digital-human/conda/envs/sxh_envs/bin/python -m Diet_Manage.cli_app
```

图片饮食记录：

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent
PYTHONPATH=. /root/group-shared/digital-human/conda/envs/sxh_envs/bin/python \
  -m Diet_Manage.cli_app \
  --image /path/to/food.jpg \
  --user-id 001 \
  --meal-type 午餐
```

## Web API 概览

- `GET /api/health`：后端健康检查
- `GET /api/users/{user_id}/profile`：读取用户画像和 memory 快照
- `POST /api/health/run`：运行健康评估、饮食建议和 LangGraph 主流程
- `POST /api/food/upload`：上传图片并写入每日饮食记录
- `GET /api/daily-summary?user_id=001&date=YYYY-MM-DD`：读取每日饮食汇总
- `GET /api/daily-feedback?user_id=001&date=YYYY-MM-DD`：生成每日饮食反馈

## 注意事项

- `data/user_memory.json` 是真实用户 memory 数据，清理或测试前请谨慎备份。
- 图片识别依赖本地 VLM 服务；如果 8000 端口未启动，图片上传会失败。
- 健康报告和饮食报告依赖 `.env` 中的 LLM 配置，例如 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL_ID`。
- Vite 前端默认把 `/api` 代理到 `http://127.0.0.1:8010`，因此后端和前端需要同时运行。
- 当前营养库是轻量版本，复合菜覆盖有限；新增菜品请更新 `data/food_nutrition_db.json`。

## 当前保留的主要文件

```text
Diet_Manage/
  web/                       # FastAPI + React Web UI
  data/                      # memory 和营养库
  langgraph_pipeline.py       # LangGraph 主流程
  cli_app.py                  # CLI 入口
  profile.py                  # 用户画像
  metrics.py                  # 健康指标计算
  metrics_report.py           # 健康报告
  diet_planner.py             # 饮食规划
  diet_planner_report.py      # 饮食报告
  food_vision_agent.py        # VLM 图片识别
  food_photo_pipeline.py      # 图片饮食记录管线
  calorie_estimator.py        # 热量估算
  nutrition_mapper.py         # 营养库匹配
  daily_summary.py            # 每日饮食汇总
  diet_feedback_engine.py     # 饮食反馈
  strategy_adjuster.py        # 策略调整
  memory.py                   # Memory 持久化
  food_rag.py                 # 食物 RAG
  test_*.py                   # 测试
```
