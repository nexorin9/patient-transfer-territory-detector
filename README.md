# 患者流转"领地保护"行为检测器

**Patient Transfer Territory Detector** — 科室间患者流转障碍分析工具

## 项目简介

从 HIS 患者流转日志中，自动识别科室间患者转科的"领地保护"行为模式：会诊邀请拒绝率异常高、转科壁垒（只出不进/只进不出）、患者留院时间异常等，构建科室间流转障碍指数，生成"领地意识"报告和 LLM 双向论证（指控/辩护），帮助医务科打破科室壁垒、优化患者流转效率。

## 核心功能

- **会诊拒绝率异常检测**：统计各科室会诊邀请的拒绝率，识别异常高的模式
- **转科壁垒模式检测**：检测"只出不进"、"只进不出"、"转入延迟"等壁垒异常
- **患者留院时间分析**：分析各科室平均住院日，检测异常留院情况
- **流转障碍指数**：综合计算科室"领地保护"综合指数
- **LLM 双向论证**：生成指控方报告与辩护方报告，辅助医务科决策
- **可视化报告**：生成 ASCII 流转拓扑图、JSON 图数据、HTML 可视化报告

## 技术栈

- **Python**：数据处理、图构建、规则引擎、LLM 分析
- **TypeScript/Node.js**：CLI 界面
- **NetworkX**：科室流转拓扑图构建
- **D3.js**：HTML 报告可视化（内联）

## 目录结构

```
patient-transfer-territory-detector/
├── src/
│   ├── python/           # Python 分析引擎
│   │   ├── data_loader.py
│   │   ├── models.py
│   │   ├── graph_builder.py
│   │   ├── consultation_analyzer.py
│   │   ├── barrier_detector.py
│   │   ├── los_analyzer.py
│   │   ├── territory_index.py
│   │   ├── llm_analyzer.py
│   │   ├── graph_visualizer.py
│   │   ├── report_generator.py
│   │   ├── data_adapter.py
│   │   ├── config.py
│   │   └── __main__.py
│   └── cli/              # TypeScript CLI
│       ├── index.ts
│       └── wrapper.ts
├── templates/
│   └── report.html       # HTML 报告模板
├── config/
│   └── default.yaml      # 默认配置
├── data/                 # 数据目录（可选）
├── .gitignore
├── .env.example
├── package.json
├── tsconfig.json
└── README.md
```

## 安装使用

### 环境要求

- Node.js >= 18
- Python >= 3.10

### 安装步骤

```bash
# 克隆项目后，进入目录
cd patient-transfer-territory-detector

# 安装 Node.js 依赖
npm install

# 安装 Python 依赖
pip install -r requirements.txt
```

### 使用方法

```bash
# 使用 Node.js CLI（推荐）
npx patient-transfer-territory analyze --input ./data/transfers.csv
npx patient-transfer-territory graph
npx patient-transfer-territory report --output ./output/report.html

# 或直接使用 Python 模块
python -m src.python analyze --input ./data/transfers.csv
```

### 完整使用示例

#### 方式一：使用模拟数据快速体验

```bash
# 1. 进入项目目录
cd patient-transfer-territory-detector

# 2. 构建 TypeScript 项目
npm run build

# 3. 生成模拟数据
node dist/cli/index.js generate-data --output ./data

# 4. 运行完整分析（文本格式）
node dist/cli/index.js analyze --format text

# 5. 查看流转拓扑图
node dist/cli/index.js graph --format ascii

# 6. 生成 HTML 可视化报告
mkdir -p output
node dist/cli/index.js report --output ./output/report.html
# 报告将生成在 ./output/report.html，用浏览器打开即可查看
```

#### 方式二：使用真实 HIS 数据

```bash
# 1. 准备数据文件
# 确保数据包含以下格式之一：
#   - CSV: ./data/transfers.csv, ./data/consultations.csv
#   - JSON: ./data/transfers.json
#   - Excel: ./data/transfers.xlsx

# 2. 查看数据统计摘要
node dist/cli/index.js stats --input ./data/transfers.csv

# 3. 运行分析
node dist/cli/index.js analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format json \
  --output ./output/analysis.json

# 4. 生成可视化报告
node dist/cli/index.js report \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --output ./output/report.html

# 5. 如需自定义阈值，编辑 config/default.yaml 后重新运行分析
```

#### 方式三：Python 模块直接调用

```bash
# 1. 生成模拟数据
python -m src.python.sample_data_generator --output ./data

# 2. 运行分析（文本输出）
python -m src.python analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format text

# 3. 运行分析（JSON 输出）
python -m src.python analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format json \
  --output ./output/analysis.json

# 4. 生成流转图
python -m src.python graph --format ascii --top-n 10
```

#### 方式四：启用 LLM 分析

```bash
# 1. 复制环境变量模板
cp .env.example .env

# 2. 编辑 .env，填入 API 密钥
# 示例（OpenAI）:
# LLM_PROVIDER=openai
# LLM_API_KEY=sk-your-key-here
# LLM_MODEL=gpt-4

# 3. 运行带 LLM 分析的分析
node dist/cli/index.js analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format text \
  --llm
```

#### CLI 命令详解

| 命令 | 说明 | 常用选项 |
|------|------|----------|
| `generate-data` | 生成示例数据 | `--output`、`--num-transfers`、`--num-consultations` |
| `analyze` | 运行完整分析 | `--input-transfer`、`--input-consultation`、`--format`、`--output`、`--llm` |
| `graph` | 输出流转拓扑图 | `--input`、`--format`、`--top-n`、`--output` |
| `report` | 生成 HTML 报告 | `--input-transfer`、`--input-consultation`、`--output` |
| `stats` | 显示数据统计摘要 | `--input`、`--json` |

#### 常用选项说明

| 选项 | 说明 |
|------|------|
| `--input-transfer <path>` | 转科记录数据文件路径 |
| `--input-consultation <path>` | 会诊记录数据文件路径 |
| `--format <format>` | 输出格式：text、json、html |
| `--output <path>` | 输出文件路径 |
| `--config <path>` | 自定义配置文件路径 |
| `--llm` | 启用 LLM 分析 |
| `--verbose` | 显示详细日志 |
| `--top-n <n>` | 显示排名前 N 的项 |

### 输入数据格式

支持 CSV、Excel、JSON 格式。系统支持灵活列名映射，兼容中文、英文、混合列名。

#### 转科记录 (transfer_records)

**必需字段：**

| 字段 | 类型 | 说明 | 支持的列名变体 |
|------|------|------|---------------|
| patient_id | string | 患者唯一标识 | patient_id、患者ID、patientid、patient |
| from_dept | string | 转出科室 | from_dept、转出科室、source_dept、source |
| to_dept | string | 转入科室 | to_dept、转入科室、target_dept、target |
| transfer_time | datetime | 转科时间 | transfer_time、转科时间、transfertime、transfer_date |
| accepted | boolean | 是否接受转科 | accepted、是否接收、is_accepted、accepted_flag |

**可选字段：**

| 字段 | 类型 | 说明 | 支持的列名变体 |
|------|------|------|---------------|
| reason | string | 转科原因 | reason、原因、转科原因 |
| transfer_out_time | datetime | 转出确认时间 | transfer_out_time |
| transfer_in_time | datetime | 转入确认时间 | transfer_in_time |

**日期格式支持：** ISO8601 (`2024-01-15 10:30:00`)、中文格式 (`2024年01月15日 10:30:00`)、Excel序列号

#### 会诊记录 (consultations)

**必需字段：**

| 字段 | 类型 | 说明 | 支持的列名变体 |
|------|------|------|---------------|
| consultation_id | string | 会诊唯一标识 | consultation_id、会诊ID、consultationid |
| requester_dept | string | 申请科室 | requester_dept、申请科室、request_dept |
| target_dept | string | 被邀科室 | target_dept、被邀科室、target_department |
| request_time | datetime | 申请时间 | request_time、申请时间、request_time |
| accepted | boolean | 是否接受 | accepted、是否接受、is_accepted |

**可选字段：**

| 字段 | 类型 | 说明 | 支持的列名变体 |
|------|------|------|---------------|
| response_time | datetime | 响应时间 | response_time、响应时间 |
| reason | string | 会诊原因 | reason、原因、会诊原因 |

#### 数据格式示例

**CSV 格式 (transfers.csv):**
```csv
patient_id,from_dept,to_dept,transfer_time,reason,accepted
P001,心内科,呼吸内科,2024-01-15 10:30:00,心脏检查后需呼吸支持检查,1
P002,神经内科,骨科,2024-01-16 14:20:00,影像检查排除骨科问题,0
P003,消化内科,普外科,2024-01-17 09:15:00,保守治疗无效需手术评估,1
```

**JSON 格式 (transfers.json):**
```json
{
  "transfer_records": [
    {
      "patient_id": "P001",
      "from_dept": "心内科",
      "to_dept": "呼吸内科",
      "transfer_time": "2024-01-15 10:30:00",
      "reason": "心脏检查后需呼吸支持检查",
      "accepted": true
    }
  ]
}
```

**Excel 格式要求：**
- 数据放在第一个工作表中
- 第一行必须为列名
- 支持 .xlsx 和 .xls 格式

#### 数据验证

系统会自动检查：
- 必需字段是否存在
- 日期格式是否有效
- 布尔值是否为 true/false、1/0、yes/no
- 科室是否一致（from_dept 和 to_dept 不相同）

### 配置说明

编辑 `config/default.yaml` 调整检测阈值和权重。

#### 阈值配置 (thresholds)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `consultation_rejection_rate` | 0.3 | 会诊拒绝率异常阈值。超过此值的科室会被标记为异常高拒绝率 |
| `avg_los_outlier_zscore` | 2.0 | 留院时间异常 Z-score 阈值。超过此值的科室会被标记为留院时间异常 |
| `barrier_sensitivity` | 0.5 | 壁垒检测灵敏度 (0-1)。数值越高越容易检测出壁垒。例如 0.5 表示 balance_ratio < -0.5 视为 dominant_out |
| `transfer_delay_hours` | 72 | 转科延迟阈值（小时）。超过此时间视为延迟 |
| `transfer_balance_ratio` | 0.2 | 转入转出平衡比例阈值。低于此值（负数）视为只出不进，高于此值的2倍视为只进不出 |
| `consultation_min_samples` | 5 | 会诊最小样本数。接收会诊数少于此值时不进行统计异常检测 |
| `los_outlier_method` | "iqr" | 留院时间异常检测方法。`"iqr"`（四分位距）或 `"zscore"`（标准差） |
| `los_iqr_multiplier` | 1.5 | IQR倍数阈值。1.5 = 宽松检测，2.0 = 严格检测 |
| `los_zscore_threshold` | 2.0 | Z-score阈值，用于留院时间异常检测 |
| `referral_loop_min_length` | 3 | 循环转科最小循环长度。患者转科序列中连续出现的不同科室数 |
| `referral_loop_min_count` | 2 | 循环转科最小循环次数。同一循环模式至少出现几次才算异常 |

#### 权重配置 (weights)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `rejection_score` | 0.4 | 会诊拒绝率在综合指数中的权重 |
| `barrier_score` | 0.3 | 转科壁垒在综合指数中的权重 |
| `los_score` | 0.3 | 留院时间异常在综合指数中的权重 |

三个权重之和应等于 1.0。

#### LLM 配置 (llm)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `provider` | "openai" | LLM 提供商。可选：`"openai"`、`"anthropic"`、`"local"` |
| `model` | "gpt-4" | 模型名称。OpenAI: gpt-4、gpt-3.5-turbo；Anthropic: claude-3-opus、claude-3-sonnet |
| `temperature` | 0.7 | 温度参数 (0-1)。较低 = 更确定性输出，较高 = 更有创造性 |
| `max_tokens` | 2000 | 最大 token 数 |
| `api_base` | null | API 基础 URL。用于代理或本地模型，设为 null 使用默认 API |

#### 输出配置 (output)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `format` | "json" | 输出格式。可选：`"json"`、`"text"`、`"html"` |
| `include_raw_data` | false | 是否在输出中包含原始数据 |
| `verbose` | true | 是否输出详细日志 |
| `max_display_items` | 50 | 报告中显示的最多记录数 |
| `ascii_graph` | true | 是否生成 ASCII 可视化图形 |

#### 数据配置 (data)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `date_format` | "%Y-%m-%d %H:%M:%S" | 日期格式 |
| `encoding` | "utf-8" | CSV/Excel 编码 |
| `skip_validation` | false | 是否跳过数据验证 |

#### 规则引擎配置 (rules)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `enabled` | true | 是否启用规则引擎 |
| `custom_rules_path` | null | 自定义规则文件路径（可选） |
| `priority` | (见下方) | 规则优先级配置 |

**规则优先级说明：**
- `critical`: 绝对违规规则（不考虑其他因素）：`only_out`（完全只出不进）、`only_in`（完全只进不出）
- `high`: 高优先级：`dominant_out`（转入远小于转出）、`high_rejection`（高拒绝率）
- `medium`: 中优先级：`slow_response`（响应慢）、`dominant_in`（转入远大于转出）
- `low`: 低优先级：`slow_rejection`（拒绝响应慢）

#### 配置示例

```yaml
# 宽松检测配置（更适合数据质量较差的情况）
thresholds:
  consultation_rejection_rate: 0.4
  barrier_sensitivity: 0.3
  los_iqr_multiplier: 2.0

# 严格检测配置（更适合数据质量较好的情况）
thresholds:
  consultation_rejection_rate: 0.2
  barrier_sensitivity: 0.7
  los_iqr_multiplier: 1.5
```

## LLM 分析

配置 API 密钥（可选）：

```bash
cp .env.example .env
# 编辑 .env 填入 LLM_API_KEY
```

支持的 LLM：OpenAI GPT-4、Claude、Local models（通过 OpenAI-compatible API）

## 输出示例

```
=== 科室流转障碍指数报告 ===

排名 | 科室       | 综合指数 | 壁垒得分 | 拒绝得分 | 留院得分
-----|------------|----------|----------|----------|----------
1    | 呼吸内科    | 0.85     | 0.92     | 0.78     | 0.85
2    | 心内科      | 0.72     | 0.65     | 0.88     | 0.63
3    | 消化内科    | 0.58     | 0.45     | 0.62     | 0.67
...

=== 壁垒检测 ===
⚠️ 只出不进：神经内科、骨科
⚠️ 转入延迟：肾内科（平均延迟 3.2 天）
```

## 常见问题解答

### 数据准备

**Q: 我的 HIS 系统导出的数据格式与示例不同怎么办？**

A: 系统支持灵活列名映射，会自动识别常见的中英文列名变体。例如 `患者ID`、`patient_id`、`patientid` 都会被正确识别。如果仍有字段无法识别，可以通过修改列名或编辑 `data_adapter.py` 添加新的映射规则。

**Q: 如何处理日期格式不统一的数据？**

A: 系统支持多种日期格式自动解析：ISO8601 (`2024-01-15 10:30:00`)、中文格式 (`2024年01月15日 10:30:00`)、Excel 序列号等。如遇到特殊格式，可在 `config/default.yaml` 的 `data.date_format` 中指定格式。

**Q: 数据量多大比较合适？**

A: 建议至少包含 100 条转科记录和 50 条会诊记录以获得有统计意义的分析结果。数据量越大，异常检测的准确性越高。系统对数据量没有硬性上限。

### 配置调整

**Q: 如何调整检测的敏感度？**

A: 修改 `config/default.yaml` 中的 `thresholds` 部分：
- 想更严格地检测异常：降低 `consultation_rejection_rate`、提高 `barrier_sensitivity`
- 想更宽松地检测异常：提高 `consultation_rejection_rate`、降低 `barrier_sensitivity`

**Q: 如何修改综合指数的权重？**

A: 编辑 `weights` 部分：
```yaml
weights:
  rejection_score: 0.5   # 提高拒绝率的权重
  barrier_score: 0.3
  los_score: 0.2        # 降低留院时间的权重
```

**Q: 不同科室的正常基准值不同怎么办？**

A: 系统支持通过 `rules.priority` 配置不同规则的重要性。另外可以分批次分析不同科室群体（如内科系、外科系），或修改 `los_outlier_method` 使用 IQR 方法替代 Z-score 方法。

### LLM 分析

**Q: LLM 分析需要付费吗？**

A: LLM 分析需要使用 OpenAI GPT-4、Claude 或兼容 API，需要您自行准备 API 密钥并支付相应费用。不配置 API 密钥时，系统会使用模拟输出。

**Q: 本地部署的 LLM 能用吗？**

A: 可以。将 `llm.provider` 设为 `"local"`，并配置 `llm.api_base` 指向您的本地模型 API 端点（如 Ollama、vLLM 等）。

**Q: 如何提升 LLM 分析的质量？**

A: 建议：1) 准备更完整的数据；2) 适当调低 `temperature` 参数（如 0.3-0.5）获得更稳定的输出；3) 在 prompt 中提供更多背景信息。

### 输出解读

**Q: 综合指数 (Territory Index) 多少算异常？**

A: 一般来说：
- > 0.6：高风险科室，存在明显的流转障碍
- 0.3-0.6：中风险科室，需要关注
- < 0.3：低风险科室，流转相对正常

**Q: "只出不进" 一定是坏事吗？**

A: 不一定。某些专科科室（如急诊、ICU）天然转出多、转入少，这是正常业务模式。建议结合会诊拒绝率和留院时间综合判断，或在分析时过滤掉特殊科室。

**Q: 如何区分真正的"领地保护"和数据质量问题？**

A: 检查：1) 数据完整性（是否有大量缺失字段）；2) 样本量是否足够（样本太少可能导致统计偏差）；3) 查看 `stats` 命令输出的数据质量报告；4) 结合 LLM 分析中的"辩护报告"了解背后原因。

### 技术问题

**Q: Windows 系统运行报错怎么办？**

A: 确保：1) Node.js >= 18；2) Python >= 3.10；3) 使用 `pip install -r requirements.txt` 安装 Python 依赖；4) PowerShell 或 cmd 中运行命令。

**Q: 构建失败怎么解决？**

A: 运行 `npm run build` 前先确保 `npm install` 成功。如果 TypeScript 编译错误，检查 `tsconfig.json` 配置是否正确。

**Q: Python 模块导入报错？**

A: 确保在项目根目录运行，或将项目根目录添加到 `PYTHONPATH`：
```bash
export PYTHONPATH="${PWD}:${PYTHONPATH}"
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
