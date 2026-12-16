# promptregress

[![CI](https://github.com/UwithCf/promptregress/actions/workflows/ci.yml/badge.svg)](https://github.com/UwithCf/promptregress/actions/workflows/ci.yml)

**给提示词做单元测试和回归门禁的 AI 工程化工具。**

修改一条提示词，往往会让原本正常的回答悄悄变坏。`promptregress` 把提示词、
测试用例和断言写成受版本控制的 YAML/JSON 套件，用确定性 mock 让 CI 零成本可跑，
也能接入任何 OpenAI 兼容模型做真实评测；每次改动都会生成可比较的报告，并把
“回归”变成非零退出码，直接卡住合并。

## 特性

- **声明式套件**：YAML/JSON 描述 `prompt`、`cases`、`vars`、`checks` 和 `mock`
  输出，支持 `{{variable}}` 模板。
- **13 种内置检查**：`contains`、`not_contains`、`regex`、`equals`、
  `starts_with`、`ends_with`、`json_valid`、`json_has_key`、`min_length`、
  `max_length`、`any_of`、`all_of`、`one_of`；支持 `case_sensitive` 与代码围栏
  JSON 提取。
- **多 Provider**：`mock`（离线确定性）、`echo`、`openai[:model]`（OpenAI 兼容
  `/chat/completions`，纯标准库实现，自带指数退避重试）。
- **报告与 Diff**：控制台、JSON、Markdown、自包含 HTML；Diff 按用例给出
  `improved` / `regressed` / `changed` / `unchanged` / `added` / `removed`，
  并判定是否存在回归。
- **CI 门禁**：`diff` 发现回归或删除用例时退出码为 1；`run` 可设置
  `--min-pass-rate`。
- **可验证的工程基线**：71 个测试，100% 语句覆盖率，`ruff` 检查与格式检查通过，
  GitHub Actions 覆盖 Python 3.10–3.12。

## 快速开始

```bash
python -m pip install -e ".[dev]"

# 1) 运行示例基线（3/4 通过：safety 用例故意失败）
python -m promptregress run examples/support-bot/baseline.yml \
  --min-pass-rate 0.5 --json-out reports/baseline.json

# 2) 运行候选改动（3/4 通过：safety 修好了，但 refund 出现回归）
python -m promptregress run examples/support-bot/candidate.yml \
  --min-pass-rate 0.5 --json-out reports/candidate.json

# 3) 对比两次报告；有回归时退出码为 1
python -m promptregress diff reports/baseline.json reports/candidate.json
```

示例 Diff 会报告 `regressed=1`（refund）与 `improved=1`（safety），并因回归返回
退出码 1。演示或暂不拦截时可加 `--allow-regressions`。

## CLI

```text
promptregress run <suite.yml|json>
  [--provider mock|echo|openai[:model]]
  [--min-pass-rate 0.0-1.0]
  [--format console|json|md]
  [--json-out PATH] [--md-out PATH] [--html-out PATH]

promptregress diff <base-report.json> <current-report.json>
  [--allow-regressions]
  [--format console|json|md]
  [--json-out PATH] [--md-out PATH] [--html-out PATH]

promptregress list-checks
promptregress version
```

退出码：`0` 通过；`1` 未达通过率门槛或存在回归；`2` 套件/报告/Provider 配置错误。

## 套件格式

```yaml
name: support-bot
description: 电商售后客服提示词回归示例
prompt_file: prompt.txt          # 与 prompt 二选一
provider: mock                   # mock / echo / openai[:model]
model: gpt-4o-mini               # 与 provider: openai 配合使用
checks:                          # 套件级检查，会合并到每个用例
  - type: starts_with
    value: 您好
  - type: max_length
    value: 120
cases:
  - id: greeting
    input: 你好
    vars: {}                     # 可替换 prompt/input 中的 {{name}}
    checks:
      - type: contains
        value: 请问
  - id: json-order
    input: 查询订单 A1001 的状态，返回 JSON
    checks:
      - type: json_valid
      - type: json_has_key
        value: order_id
mock:                            # provider: mock 时按用例 id 返回固定文本
  greeting: "您好，请问有什么可以帮你？"
  json-order: |
    您好，订单信息如下：
    ```json
    {"order_id": "A1001", "status": "processing"}
    ```
```

完整可运行示例见 [examples/support-bot](examples/support-bot)。

### 检查类型

| 类型 | `value` | 说明 |
| --- | --- | --- |
| `contains` / `not_contains` | 非空字符串 | 子串包含/不包含（默认忽略大小写） |
| `regex` | 合法正则 | 正则搜索 |
| `equals` | 字符串 | 去首尾空白后相等 |
| `starts_with` / `ends_with` | 字符串 | 去首/尾空白后匹配前缀或后缀 |
| `json_valid` | 无 | 整体或 ```json 围栏内是合法 JSON |
| `json_has_key` | 点路径字符串 | 支持 `a.b` 嵌套键 |
| `min_length` / `max_length` | 非负整数 | 去首尾空白后的字符数 |
| `any_of` / `all_of` / `one_of` | 非空字符串列表 | 命中任一 / 全部命中 / 整段输出命中其一 |

检查在加载套件时即做校验，非法配置直接报错，不会运行到一半才失败。

## 接入真实模型

`openai` Provider 通过标准库 `urllib` 调用 OpenAI 兼容的
`{base_url}/chat/completions` 接口，不依赖 SDK，不会把密钥写入报告。

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.openai.com/v1"   # 可选，可指向兼容网关
python -m promptregress run examples/support-bot/baseline.yml \
  --provider openai:gpt-4o-mini --json-out reports/live.json
```

对 `408/409/429/500/502/503/504` 与网络错误默认最多重试 2 次（指数退避，
基础 0.5 秒）；其他 HTTP 错误立即抛出，响应异常结构会转成用例级错误信息。

## 在 CI 中卡住提示词回归

```yaml
- name: Prompt regression gate
  env:
    OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
  run: |
    python -m promptregress run suites/support-bot.yml \
      --provider openai:gpt-4o-mini --min-pass-rate 0.95 \
      --json-out reports/base.json
    python -m promptregress diff reports/baseline.json reports/base.json
```

`diff` 默认在有回归时退出 1；基线报告可由主分支上一次成功运行归档得到。
离线演示和本地开发用 `provider: mock`，结果确定、无需网络、零成本。

## 架构

```text
suite.yml ──load_suite──▶ Suite(prompt, cases, checks, mock)
                              │
                       run_suite│  render_template + provider.complete
                              ▼
                         evaluate_check × N
                              │
                              ▼
                     RunReport JSON ──diff_reports──▶ diff JSON
                              │                          │
                    report.py: console / md / html ◀────┘
                              │
                         CLI exit code (CI gate)
```

| 模块 | 职责 |
| --- | --- |
| `promptregress/loader.py` | 解析 YAML/JSON、严格校验套件、模板渲染 |
| `promptregress/models.py` | 用例、结果、报告数据模型与 JSON 序列化 |
| `promptregress/providers.py` | `mock` / `echo` / OpenAI 兼容 Provider 与重试 |
| `promptregress/checks.py` | 检查校验与求值 |
| `promptregress/runner.py` | 执行套件、隔离单用例错误、生成哈希与耗时 |
| `promptregress/diff.py` | 用例级状态分类与回归统计 |
| `promptregress/report.py` | 控制台 / Markdown / HTML 渲染与转义 |
| `promptregress/cli.py` | 子命令、退出码、文件输出 |

## 设计取舍

- **可重复优先**：CI 默认走 `mock`，提示词改动先在离线断言上验证，真实模型评测
  作为补充，避免把测试稳定性押在模型随机性和额度上。
- **失败不中断整份报告**：单个用例的模板/Provider 异常记为用例错误，其余用例继续执行，
  便于一次看全问题。
- **回归可机读**：报告带 `prompt_hash`、`suite_hash`、`summary` 和用例级检查明细，
  Diff 输出固定分类，CI 不需要解析自然语言文本。
- **零重型依赖**：运行时只依赖 PyYAML；HTTP、重试、CLI、报告渲染均用标准库，
  安装快、审计面小。
- **安全边界**：HTML 报告对所有动态内容做 HTML 转义；报告不包含 API Key。

## 限制与后续方向

- 当前针对单轮问答；多轮会话、工具调用轨迹与检索增强链路评测尚未覆盖。
- 断言以规则检查为主，可继续扩展 LLM-as-judge / 语义相似度检查，并记录 token 用量与成本。
- 执行目前按用例串行；后续可加并发与速率限制。
- 报告存储、历史趋势对比与失败重试策略仍在路线图中。

## 开发

```bash
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m pytest --cov=promptregress --cov-report=term-missing
```

## License

MIT
