# Patient Transfer "Territory Protection" Behavior Detector

**Patient Transfer Territory Detector** — Inter-departmental Patient Transfer Barrier Analysis Tool

## Project Overview

Automatically identify "territory protection" behavior patterns in inter-departmental patient transfers from HIS patient transfer logs: abnormally high consultation invitation rejection rates, transfer barriers (out-only/in-only), abnormal patient length of stay, etc. Build an inter-departmental transfer barrier index, generate "territorial awareness" reports and LLM dual-argumentation (accusation/defense), helping the medical affairs department break inter-departmental barriers and optimize patient transfer efficiency.

## Core Features

- **Consultation Rejection Rate Anomaly Detection**: Statistics on rejection rates of consultation invitations by department, identifying abnormally high patterns
- **Transfer Barrier Pattern Detection**: Detect barriers such as "out-only", "in-only", "transfer delay"
- **Patient Length of Stay Analysis**: Analyze average hospital stay by department, detect abnormal retention
- **Transfer Barrier Index**: Comprehensive calculation of department "territory protection" composite index
- **LLM Dual-Argumentation**: Generate accusation reports and defense reports to assist medical affairs department decision-making
- **Visual Reports**: Generate ASCII transfer topology graphs, JSON graph data, HTML visualization reports

## Tech Stack

- **Python**: Data processing, graph construction, rule engine, LLM analysis
- **TypeScript/Node.js**: CLI interface
- **NetworkX**: Department transfer topology graph construction
- **D3.js**: HTML report visualization (inline)

## Directory Structure

```
patient-transfer-territory-detector/
├── src/
│   ├── python/           # Python analysis engine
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
│   └── report.html       # HTML report template
├── config/
│   └── default.yaml      # Default configuration
├── data/                 # Data directory (optional)
├── .gitignore
├── .env.example
├── package.json
├── tsconfig.json
└── README.md
```

## Installation

### Environment Requirements

- Node.js >= 18
- Python >= 3.10

### Installation Steps

```bash
# After cloning, enter the directory
cd patient-transfer-territory-detector

# Install Node.js dependencies
npm install

# Install Python dependencies
pip install -r requirements.txt
```

## Usage

### Quick Start

```bash
# Using Node.js CLI (recommended)
npx patient-transfer-territory analyze --input ./data/transfers.csv
npx patient-transfer-territory graph
npx patient-transfer-territory report --output ./output/report.html

# Or use Python module directly
python -m src.python analyze --input ./data/transfers.csv
```

### Complete Usage Examples

#### Method 1: Quick Experience with Simulated Data

```bash
# 1. Enter project directory
cd patient-transfer-territory-detector

# 2. Build TypeScript project
npm run build

# 3. Generate simulated data
node dist/cli/index.js generate-data --output ./data

# 4. Run full analysis (text format)
node dist/cli/index.js analyze --format text

# 5. View transfer topology graph
node dist/cli/index.js graph --format ascii

# 6. Generate HTML visualization report
mkdir -p output
node dist/cli/index.js report --output ./output/report.html
# Report will be generated at ./output/report.html, open it in browser to view
```

#### Method 2: Using Real HIS Data

```bash
# 1. Prepare data file
# Ensure data contains one of the following formats:
#   - CSV: ./data/transfers.csv, ./data/consultations.csv
#   - JSON: ./data/transfers.json
#   - Excel: ./data/transfers.xlsx

# 2. View data statistics summary
node dist/cli/index.js stats --input ./data/transfers.csv

# 3. Run analysis
node dist/cli/index.js analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format json \
  --output ./output/analysis.json

# 4. Generate visualization report
node dist/cli/index.js report \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --output ./output/report.html

# 5. To customize thresholds, edit config/default.yaml and re-run analysis
```

#### Method 3: Python Module Direct Invocation

```bash
# 1. Generate simulated data
python -m src.python.sample_data_generator --output ./data

# 2. Run analysis (text output)
python -m src.python analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format text

# 3. Run analysis (JSON output)
python -m src.python analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format json \
  --output ./output/analysis.json

# 4. Generate transfer graph
python -m src.python graph --format ascii --top-n 10
```

#### Method 4: Enable LLM Analysis

```bash
# 1. Copy environment variable template
cp .env.example .env

# 2. Edit .env, fill in API key
# Example (OpenAI):
# LLM_PROVIDER=openai
# LLM_API_KEY=sk-your-key-here
# LLM_MODEL=gpt-4

# 3. Run analysis with LLM analysis
node dist/cli/index.js analyze \
  --input-transfer ./data/transfers.csv \
  --input-consultation ./data/consultations.csv \
  --format text \
  --llm
```

#### CLI Command Reference

| Command | Description | Common Options |
|---------|-------------|----------------|
| `generate-data` | Generate sample data | `--output`, `--num-transfers`, `--num-consultations` |
| `analyze` | Run full analysis | `--input-transfer`, `--input-consultation`, `--format`, `--output`, `--llm` |
| `graph` | Output transfer topology graph | `--input`, `--format`, `--top-n`, `--output` |
| `report` | Generate HTML report | `--input-transfer`, `--input-consultation`, `--output` |
| `stats` | Display data statistics summary | `--input`, `--json` |

#### Common Options Reference

| Option | Description |
|--------|-------------|
| `--input-transfer <path>` | Transfer records data file path |
| `--input-consultation <path>` | Consultation records data file path |
| `--format <format>` | Output format: text, json, html |
| `--output <path>` | Output file path |
| `--config <path>` | Custom config file path |
| `--llm` | Enable LLM analysis |
| `--verbose` | Show detailed logs |
| `--top-n <n>` | Display top N items |

### Input Data Format

Supports CSV, Excel, JSON formats. The system supports flexible column name mapping, compatible with Chinese, English, and mixed column names.

#### Transfer Records (transfer_records)

**Required Fields:**

| Field | Type | Description | Supported Column Name Variants |
|-------|------|-------------|-------------------------------|
| patient_id | string | Patient unique identifier | patient_id, 患者ID, patientid, patient |
| from_dept | string | Transfer-out department | from_dept, 转出科室, source_dept, source |
| to_dept | string | Transfer-in department | to_dept, 转入科室, target_dept, target |
| transfer_time | datetime | Transfer time | transfer_time, 转科时间, transfertime, transfer_date |
| accepted | boolean | Whether transfer accepted | accepted, 是否接收, is_accepted, accepted_flag |

**Optional Fields:**

| Field | Type | Description | Supported Column Name Variants |
|-------|------|-------------|-------------------------------|
| reason | string | Transfer reason | reason, 原因, 转科原因 |
| transfer_out_time | datetime | Transfer-out confirmation time | transfer_out_time |
| transfer_in_time | datetime | Transfer-in confirmation time | transfer_in_time |

**Date Format Support:** ISO8601 (`2024-01-15 10:30:00`), Chinese format (`2024年01月15日 10:30:00`), Excel serial numbers

#### Consultation Records (consultations)

**Required Fields:**

| Field | Type | Description | Supported Column Name Variants |
|-------|------|-------------|-------------------------------|
| consultation_id | string | Consultation unique identifier | consultation_id, 会诊ID, consultationid |
| requester_dept | string | Requesting department | requester_dept, 申请科室, request_dept |
| target_dept | string | Invited department | target_dept, 被邀科室, target_department |
| request_time | datetime | Request time | request_time, 申请时间, request_time |
| accepted | boolean | Whether accepted | accepted, 是否接受, is_accepted |

**Optional Fields:**

| Field | Type | Description | Supported Column Name Variants |
|-------|------|-------------|-------------------------------|
| response_time | datetime | Response time | response_time, 响应时间 |
| reason | string | Consultation reason | reason, 原因, 会诊原因 |

#### Data Format Examples

**CSV Format (transfers.csv):**
```csv
patient_id,from_dept,to_dept,transfer_time,reason,accepted
P001,Cardiology,Respiratory,2024-01-15 10:30:00,Cardiac exam requires respiratory support,1
P002,Neurology,Orthopedics,2024-01-16 14:20:00,Imaging to rule out orthopedic issues,0
P003,Gastroenterology,General Surgery,2024-01-17 09:15:00,Conservative treatment failed, surgical evaluation needed,1
```

**JSON Format (transfers.json):**
```json
{
  "transfer_records": [
    {
      "patient_id": "P001",
      "from_dept": "Cardiology",
      "to_dept": "Respiratory",
      "transfer_time": "2024-01-15 10:30:00",
      "reason": "Cardiac exam requires respiratory support",
      "accepted": true
    }
  ]
}
```

**Excel Format Requirements:**
- Data in the first worksheet
- First row must be column headers
- Supports .xlsx and .xls formats

#### Data Validation

The system automatically checks:
- Required fields exist
- Date formats are valid
- Boolean values are true/false, 1/0, yes/no
- Departments are consistent (from_dept and to_dept are not the same)

### Configuration

Edit `config/default.yaml` to adjust detection thresholds and weights.

#### Threshold Configuration (thresholds)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `consultation_rejection_rate` | 0.3 | Consultation rejection rate anomaly threshold. Departments exceeding this value are flagged as abnormally high rejection rate |
| `avg_los_outlier_zscore` | 2.0 | Length of stay anomaly Z-score threshold. Departments exceeding this value are flagged as abnormal length of stay |
| `barrier_sensitivity` | 0.5 | Barrier detection sensitivity (0-1). Higher values make barrier detection easier. E.g. 0.5 means balance_ratio < -0.5 is considered dominant_out |
| `transfer_delay_hours` | 72 | Transfer delay threshold (hours). Exceeding this time is considered delayed |
| `transfer_balance_ratio` | 0.2 | Transfer in/out balance ratio threshold. Below this value (negative) is considered out-only, above 2x this value is considered in-only |
| `consultation_min_samples` | 5 | Minimum consultation sample count. Statistical anomaly detection is skipped if received consultations are below this value |
| `los_outlier_method` | "iqr" | Length of stay anomaly detection method. `"iqr"` (interquartile range) or `"zscore"` (standard deviation) |
| `los_iqr_multiplier` | 1.5 | IQR multiplier threshold. 1.5 = loose detection, 2.0 = strict detection |
| `los_zscore_threshold` | 2.0 | Z-score threshold for length of stay anomaly detection |
| `referral_loop_min_length` | 3 | Minimum loop length for referral loops. Number of distinct departments in a continuous patient transfer sequence |
| `referral_loop_min_count` | 2 | Minimum loop count for referral loops. Same loop pattern must appear at least this many times to be considered anomalous |

#### Weight Configuration (weights)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `rejection_score` | 0.4 | Weight of consultation rejection rate in composite index |
| `barrier_score` | 0.3 | Weight of transfer barrier in composite index |
| `los_score` | 0.3 | Weight of length of stay anomaly in composite index |

The sum of the three weights should equal 1.0.

#### LLM Configuration (llm)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `provider` | "openai" | LLM provider. Options: `"openai"`, `"anthropic"`, `"local"` |
| `model` | "gpt-4" | Model name. OpenAI: gpt-4, gpt-3.5-turbo; Anthropic: claude-3-opus, claude-3-sonnet |
| `temperature` | 0.7 | Temperature parameter (0-1). Lower = more deterministic output, higher = more creative |
| `max_tokens` | 2000 | Maximum token count |
| `api_base` | null | API base URL. Used for proxy or local models, set to null to use default API |

#### Output Configuration (output)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `format` | "json" | Output format. Options: `"json"`, `"text"`, `"html"` |
| `include_raw_data` | false | Whether to include raw data in output |
| `verbose` | true | Whether to output detailed logs |
| `max_display_items` | 50 | Maximum number of records to display in report |
| `ascii_graph` | true | Whether to generate ASCII visualization graphs |

#### Data Configuration (data)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `date_format` | "%Y-%m-%d %H:%M:%S" | Date format |
| `encoding` | "utf-8" | CSV/Excel encoding |
| `skip_validation` | false | Whether to skip data validation |

#### Rules Engine Configuration (rules)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `enabled` | true | Whether to enable rules engine |
| `custom_rules_path` | null | Custom rules file path (optional) |
| `priority` | (see below) | Rules priority configuration |

**Rules Priority Description:**
- `critical`: Absolute violation rules (not considering other factors): `only_out` (completely out-only), `only_in` (completely in-only)
- `high`: High priority: `dominant_out` (transfer-in far less than transfer-out), `high_rejection` (high rejection rate)
- `medium`: Medium priority: `slow_response` (slow response), `dominant_in` (transfer-in far greater than transfer-out)
- `low`: Low priority: `slow_rejection` (slow rejection response)

#### Configuration Examples

```yaml
# Loose detection configuration (more suitable for poor data quality)
thresholds:
  consultation_rejection_rate: 0.4
  barrier_sensitivity: 0.3
  los_iqr_multiplier: 2.0

# Strict detection configuration (more suitable for good data quality)
thresholds:
  consultation_rejection_rate: 0.2
  barrier_sensitivity: 0.7
  los_iqr_multiplier: 1.5
```

## LLM Analysis

Configure API key (optional):

```bash
cp .env.example .env
# Edit .env to fill in LLM_API_KEY
```

Supported LLMs: OpenAI GPT-4, Claude, Local models (via OpenAI-compatible API)

## Output Example

```
=== Department Transfer Barrier Index Report ===

Rank | Department    | Composite Index | Barrier Score | Rejection Score | LOS Score
-----|---------------|-----------------|---------------|-----------------|----------
1    | Respiratory   | 0.85            | 0.92          | 0.78            | 0.85
2    | Cardiology    | 0.72            | 0.65          | 0.88            | 0.63
3    | Gastroenterology | 0.58          | 0.45          | 0.62            | 0.67
...

=== Barrier Detection ===
⚠️ Out-only: Neurology, Orthopedics
⚠️ Transfer delay: Nephrology (average delay 3.2 days)
```

## FAQ

### Data Preparation

**Q: My HIS system exports data in a different format than the example. What should I do?**

A: The system supports flexible column name mapping and automatically recognizes common Chinese and English column name variants. For example, `患者ID`, `patient_id`, `patientid` are all correctly recognized. If some fields still cannot be recognized, you can modify the column names or edit `data_adapter.py` to add new mapping rules.

**Q: How to handle data with inconsistent date formats?**

A: The system supports automatic parsing of multiple date formats: ISO8601 (`2024-01-15 10:30:00`), Chinese format (`2024年01月15日 10:30:00`), Excel serial numbers, etc. For special formats, you can specify the format in `data.date_format` in `config/default.yaml`.

**Q: How much data is appropriate?**

A: It is recommended to have at least 100 transfer records and 50 consultation records to get statistically meaningful analysis results. The larger the data volume, the higher the accuracy of anomaly detection. The system has no hard upper limit on data volume.

### Configuration Adjustment

**Q: How to adjust detection sensitivity?**

A: Modify the `thresholds` section in `config/default.yaml`:
- To be stricter in detecting anomalies: lower `consultation_rejection_rate`, increase `barrier_sensitivity`
- To be looser in detecting anomalies: increase `consultation_rejection_rate`, lower `barrier_sensitivity`

**Q: How to modify the weights of the composite index?**

A: Edit the `weights` section:
```yaml
weights:
  rejection_score: 0.5   # Increase rejection rate weight
  barrier_score: 0.3
  los_score: 0.2        # Decrease length of stay weight
```

**Q: What if different departments have different normal baselines?**

A: The system supports configuring different rule importance through `rules.priority`. You can also analyze different department groups (e.g., internal medicine, surgery) in batches, or modify `los_outlier_method` to use IQR instead of Z-score.

### LLM Analysis

**Q: Does LLM analysis require payment?**

A: LLM analysis requires OpenAI GPT-4, Claude, or compatible API. You need to prepare your own API key and pay the corresponding fees. Without an API key, the system uses simulated output.

**Q: Can I use a locally deployed LLM?**

A: Yes. Set `llm.provider` to `"local"` and configure `llm.api_base` to point to your local model API endpoint (such as Ollama, vLLM, etc.).

**Q: How to improve LLM analysis quality?**

A: Recommendations: 1) Prepare more complete data; 2) Appropriately lower the `temperature` parameter (e.g., 0.3-0.5) for more stable output; 3) Provide more background information in the prompt.

### Output Interpretation

**Q: What Territory Index score is considered anomalous?**

A: Generally:
- > 0.6: High-risk department with obvious transfer barriers
- 0.3-0.6: Medium-risk department requiring attention
- < 0.3: Low-risk department with relatively normal transfers

**Q: Is "out-only" always bad?**

A: Not necessarily. Some specialized departments (such as emergency, ICU) naturally have more transfers out and fewer transfers in, which is normal business logic. It is recommended to make comprehensive judgments combined with consultation rejection rate and length of stay, or filter out special departments during analysis.

**Q: How to distinguish between real "territory protection" and data quality issues?**

A: Check: 1) Data completeness (whether there are many missing fields); 2) Whether sample size is sufficient (too few samples may cause statistical bias); 3) Check the data quality report output by the `stats` command; 4) Understand the underlying reasons from the "defense report" in LLM analysis.

### Technical Issues

**Q: What to do if Windows reports errors?**

A: Ensure: 1) Node.js >= 18; 2) Python >= 3.10; 3) Use `pip install -r requirements.txt` to install Python dependencies; 4) Run commands in PowerShell or cmd.

**Q: How to resolve build failures?**

A: Before running `npm run build`, ensure `npm install` succeeds. If there are TypeScript compilation errors, check if `tsconfig.json` configuration is correct.

**Q: Python module import errors?**

A: Ensure you are running in the project root directory, or add the project root directory to `PYTHONPATH`:
```bash
export PYTHONPATH="${PWD}:${PYTHONPATH}"
```

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
