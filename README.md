# GitCMGhelper — LLM Git Commit Message Generator

基于大语言模型（LLM）自动生成符合 [Conventional Commits](https://www.conventionalcommits.org/) 规范的 Git 提交信息。

## 功能特性

- **GitDiffParser** — 自动读取 `git diff --cached`，提取文件变更与统计信息
- **CommitMessageGenerator** — 调用 LLM（DeepSeek / OpenAI / Anthropic / Ollama）生成提交信息
- **CommitValidator** — 校验 Conventional Commits 规范，自动建议修复
- **CommitCluster** — 对历史提交做语义聚类，提取风格样本注入 Prompt
- 提供 **CLI** 和 **Streamlit WebUI** 两种使用方式

---

## 环境要求

- Python 3.10+
- Git

---

## 安装

```bash
# 克隆项目
git clone <your-repo-url>
cd GitCMGhelper

# 安装依赖
py -3.10 -m pip install typer rich openai streamlit -i https://pypi.tuna.tsinghua.edu.cn/simple/

# 可选：开启语义聚类（需下载约 90MB 模型）
py -3.10 -m pip install scikit-learn sentence-transformers -i https://pypi.tuna.tsinghua.edu.cn/simple/
```

---

## 配置

设置 LLM API Key（以 DeepSeek 为例）：

```bash
# Git Bash / Linux / macOS
export OPENAI_API_KEY=你的APIKey
export OPENAI_BASE_URL=https://api.deepseek.com

# 永久生效（写入 ~/.bashrc）
echo 'export OPENAI_API_KEY=你的APIKey' >> ~/.bashrc
echo 'export OPENAI_BASE_URL=https://api.deepseek.com' >> ~/.bashrc
source ~/.bashrc
```

支持的后端：

| 后端 | 环境变量 | 默认模型 |
|------|----------|----------|
| DeepSeek | `OPENAI_API_KEY` + `OPENAI_BASE_URL=https://api.deepseek.com` | `deepseek-chat` |
| OpenAI | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Anthropic | `ANTHROPIC_API_KEY` | `claude-3-5-haiku-20241022` |
| Ollama | 无需 Key，本地运行 | `llama3` |

---

## CLI 使用

所有命令在项目根目录下执行，使用 `PYTHONPATH=. py -3.10` 前缀。

### 生成提交信息

```bash
# 先暂存变更
git add .

# 生成并直接提交（使用 DeepSeek）
PYTHONPATH=. py -3.10 -m interfaces.cli generate --model deepseek-chat

# 预览生成结果，不实际提交
PYTHONPATH=. py -3.10 -m interfaces.cli generate --dry-run --model deepseek-chat

# 生成 3 个候选，交互式选择
PYTHONPATH=. py -3.10 -m interfaces.cli generate --top-k 3 --model deepseek-chat

# 指定仓库路径
PYTHONPATH=. py -3.10 -m interfaces.cli generate --repo D:/path/to/repo --model deepseek-chat

# 从 .patch 文件读取 diff
PYTHONPATH=. py -3.10 -m interfaces.cli generate --diff-file changes.patch --model deepseek-chat
```

### 校验提交信息

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli validate "feat(auth): add OAuth2 login"
# 输出：Valid: feat(auth): add OAuth2 login

PYTHONPATH=. py -3.10 -m interfaces.cli validate "update something"
# 输出：Invalid: Missing ": " separator
#        Fix: chore: update something
```

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--model` | LLM 模型名称 | `deepseek-chat` |
| `--backend` | 后端：`openai` / `anthropic` / `ollama` | 自动检测 |
| `--top-k` | 生成候选数量 | `1` |
| `--dry-run` | 预览模式，不执行 `git commit` | `False` |
| `--repo` | 仓库路径 | `.`（当前目录） |
| `--diff-file` | 从文件读取 diff | 无 |

---

## WebUI 使用

### 启动

```bash
PYTHONPATH=. py -3.10 -m streamlit run interfaces/app.py
```

浏览器会自动打开 `http://localhost:8501`。

### 左侧边栏配置

| 配置项 | 说明 |
|--------|------|
| Backend | 选择 LLM 后端（openai / anthropic / ollama） |
| Model | 填写模型名，如 `deepseek-chat` |
| API Key | 填写 Key（也可提前设好环境变量） |
| Base URL | DeepSeek 填 `https://api.deepseek.com`，OpenAI 留空 |
| Candidates (top-k) | 生成候选数量，1~5 |
| Repository path | 填写本地仓库绝对路径，如 `D:\1_Graduation_design\GitCMGhelper` |

### Tab 1：Generate Commit（生成提交）

1. 选择 diff 来源：
   - **From repo (staged)**：点击 `Load diff from repo` 自动读取已暂存的变更
   - **Paste diff manually**：手动粘贴 diff 文本
2. 点击 **Generate** 按钮，等待 LLM 返回结果
3. 查看生成的候选信息，每条显示校验状态（OK / FAIL）
4. 点击 **Use this** 选择满意的提交信息
5. 点击 **git commit** 执行提交，或 **Copy to clipboard** 复制后手动提交

> 注意：点击 `git commit` 前需确保已有 staged 变更（`git add .`）

### Tab 2：History Clusters（历史聚类）

1. 设置分析的历史提交数量（默认 50 条）
2. 选择聚类模式：
   - 默认：按 Conventional Commit type 关键词分组，无需额外依赖
   - 勾选 **Semantic clustering**：使用 sentence-transformers 做语义向量聚类（需安装）
3. 点击 **Run clustering** 查看聚类结果
4. 点击 **Use style examples in next generation** 将风格样本注入下次生成的 Prompt，使生成风格更贴近本仓库

---

## 项目结构

```
GitCMGhelper/
├── mycore/
│   ├── __init__.py
│   ├── schemas.py        # 数据模型：DiffContext、ValidationResult、ClusterResult
│   ├── parser.py         # GitDiffParser
│   ├── generator.py      # CommitMessageGenerator
│   ├── validator.py      # CommitValidator
│   └── cluster.py        # CommitCluster
├── interfaces/
│   ├── cli.py            # CLI（Typer）
│   └── app.py            # WebUI（Streamlit）
├── test/
│   └── test_mvp.py       # 单元测试
├── .gitignore
├── pyproject.toml
└── README.md
```

---

## 运行测试

```bash
PYTHONPATH=. py -3.10 -m pytest test/ -v
```

---

## Conventional Commits 规范速查

```
<type>(<scope>): <subject>

type 可选值：
  feat      新功能
  fix       Bug 修复
  docs      文档变更
  style     代码格式（不影响逻辑）
  refactor  重构
  perf      性能优化
  test      测试相关
  chore     构建/工具链
  ci        CI 配置
  build     构建系统

示例：
  feat(auth): add OAuth2 login flow
  fix(api): handle null response from payment gateway
  docs: update README with setup instructions
  chore: bump openai to 1.x
```
