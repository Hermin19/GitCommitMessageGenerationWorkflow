# GitCMGhelper

> **基于 LLM 的 Git 智能工作流助手**
> 覆盖代码审查、提交信息生成、PR 描述、历史归档、仓库统计五大场景，让每一次 `git commit` 都高质量、有迹可循。

---

## 功能概览

| 模块 | 功能 | CLI 命令 | WebUI Tab |
|------|------|----------|-----------|
| **CommitMessageGenerator** | 分析 diff，调用 LLM 生成 Conventional Commits 格式提交信息 | `generate` | Generate Commit |
| **CommitValidator** | 校验提交信息格式，自动给出修复建议 | `validate` | 内嵌于 Generate |
| **CodeReviewer** | LLM 审查代码变更，输出评分、问题列表与修复建议 | `review` | Code Review |
| **ChangelogGenerator** | 解析 git 历史，生成结构化 `CHANGELOG.md` | `changelog` | Changelog |
| **PRDescriptionGenerator** | 汇总 commit 区间，生成 Pull Request 描述 | `pr` | PR Description |
| **RepoStats** | 统计 commit type 分布与最常改动文件 Top 10 | `stats` | Stats |
| **CommitCluster** | 对历史提交做语义聚类，提取风格样本注入 Prompt | — | History Clusters |

---

## 环境要求

- Python 3.10+
- Git

---

## 安装

```bash
git clone <your-repo-url>
cd GitCMGhelper

# 核心依赖
py -3.10 -m pip install typer rich openai streamlit altair -i https://pypi.tuna.tsinghua.edu.cn/simple/

# 可选：语义聚类（需下载约 90MB 模型）
py -3.10 -m pip install scikit-learn sentence-transformers -i https://pypi.tuna.tsinghua.edu.cn/simple/
```

---

## 配置

```bash
# DeepSeek（推荐）
export OPENAI_API_KEY=你的APIKey
export OPENAI_BASE_URL=https://api.deepseek.com

# 永久写入 ~/.bashrc（Git Bash）
echo 'export OPENAI_API_KEY=你的APIKey' >> ~/.bashrc
echo 'export OPENAI_BASE_URL=https://api.deepseek.com' >> ~/.bashrc
echo 'export PYTHONIOENCODING=utf-8' >> ~/.bashrc
source ~/.bashrc
```

支持的 LLM 后端（通过环境变量自动检测）：

| 后端 | 触发条件 | 默认模型 |
|------|----------|----------|
| DeepSeek | `OPENAI_API_KEY` + `OPENAI_BASE_URL=https://api.deepseek.com` | `deepseek-chat` |
| OpenAI | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Anthropic | `ANTHROPIC_API_KEY` | `claude-3-5-haiku-20241022` |
| Ollama | 无需 Key，本地运行 | `llama3` |

---

## CLI 使用

所有命令在项目根目录下执行，使用 `PYTHONPATH=.` 前缀确保模块路径正确。

### generate — 生成提交信息

```bash
# 基础用法（自动 git add + 生成 + 提交）
PYTHONPATH=. py -3.10 -m interfaces.cli generate --model deepseek-chat

# 预览模式，不实际提交
PYTHONPATH=. py -3.10 -m interfaces.cli generate --dry-run --model deepseek-chat

# 生成 3 个候选，交互式选择
PYTHONPATH=. py -3.10 -m interfaces.cli generate --top-k 3 --model deepseek-chat

# 指定其他仓库路径
PYTHONPATH=. py -3.10 -m interfaces.cli generate --repo "D:/path/to/repo" --model deepseek-chat
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--repo` | 仓库路径 | `.` |
| `--model` | LLM 模型名称 | `deepseek-chat` |
| `--backend` | `openai` / `anthropic` / `ollama` | 自动检测 |
| `--top-k` | 生成候选数量 | `1` |
| `--dry-run` | 仅预览，不执行 `git commit` | `False` |
| `--auto-add / --no-auto-add` | 是否自动执行 `git add .` | `True` |
| `--diff-file` | 从 `.patch` 文件读取 diff | 无 |

---

### review — LLM 代码审查

对当前 staged 变更进行代码审查，输出质量评分、问题列表与修复建议。

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli review --model deepseek-chat

# 审查指定仓库
PYTHONPATH=. py -3.10 -m interfaces.cli review --repo "D:/path/to/repo" --model deepseek-chat
```

审查维度：

| 类别 | 说明 |
|------|------|
| `bug` | 逻辑错误、空指针风险、未处理异常 |
| `security` | 硬编码密钥、SQL 注入、不安全输入处理 |
| `performance` | 冗余循环、不必要的重复计算 |
| `style` | 命名不规范、遗留 debug print、注释代码 |
| `todo` | TODO / FIXME / HACK 注释 |

---

### changelog — 生成 CHANGELOG.md

```bash
# 生成 Unreleased 变更日志
PYTHONPATH=. py -3.10 -m interfaces.cli changelog

# 指定版本号和范围
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --version v1.1.0 --since v1.0.0

# 仅预览，不写入文件
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --preview
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--version` | 版本标签 | `Unreleased` |
| `--since` | 起始 tag/ref | 无（从头开始） |
| `--until` | 结束 tag/ref | `HEAD` |
| `--max` | 最多包含的提交数 | `100` |
| `--preview` | 仅打印，不保存文件 | `False` |
| `--output` | 输出文件路径 | `<repo>/CHANGELOG.md` |

---

### pr — 生成 Pull Request 描述

汇总指定 commit 区间，调用 LLM 生成结构化 PR 描述（标题、摘要、变更列表、影响范围、测试清单）。

```bash
# 从 main 分支到 HEAD 之间的所有提交
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since main --model deepseek-chat

# 指定版本区间
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since v1.0.0 --until v1.1.0 --model deepseek-chat

# 保存到文件
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since main --output pr.md --model deepseek-chat
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--since` | 基础分支或 tag | 无（取最近提交） |
| `--until` | 目标 ref | `HEAD` |
| `--max` | 最多包含提交数 | `50` |
| `--output` | 保存路径 | 无（直接打印） |

**输出示例：**

```
Title:   feat(auth): add OAuth2 login and session management
Summary: This PR introduces OAuth2 authentication flow with session handling.

Changes:
  - Add OAuth2 login endpoint in auth module
  - Implement session token generation and validation
  - Add user logout and token refresh support

Affected areas: auth, api, models
Testing checklist:
  [ ] Verify login flow with valid/invalid credentials
  [ ] Test token expiry and refresh logic
  [ ] Check session persistence across requests
```

---

### stats — 仓库统计看板

统计 commit type 分布与最常改动的文件，无需 LLM，纯本地分析。

```bash
# 分析当前仓库
PYTHONPATH=. py -3.10 -m interfaces.cli stats

# 分析其他仓库
PYTHONPATH=. py -3.10 -m interfaces.cli stats --repo "D:/path/to/repo"

# 指定分析的最大提交数
PYTHONPATH=. py -3.10 -m interfaces.cli stats --max 200
```

**输出内容：**

- 总览：总提交数、贡献者数、时间跨度
- Commit Type 分布表（带横向进度条与百分比）
- Top 10 最常改动文件（带横向进度条）

---

### validate — 校验提交信息

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli validate "feat(auth): add OAuth2 login"
# Valid: feat(auth): add OAuth2 login

PYTHONPATH=. py -3.10 -m interfaces.cli validate "update something"
# Invalid: Missing ": " separator
#    Fix: chore: update something
```

---

## WebUI 使用

```bash
PYTHONPATH=. py -3.10 -m streamlit run interfaces/app.py
```

浏览器打开 `http://localhost:8501`。左侧边栏配置 Backend / Model / API Key / Repo Path，并提供一键 `git add .` 按钮。

### Tab 1：Generate Commit

1. 选择 diff 来源（从仓库读取 / 手动粘贴）
2. 点击 **Generate** 调用 LLM，每条候选以 ✅ / ❌ 显示校验状态，校验失败时同行展示修复建议
3. 点击 **Use this** 选中后，可选择 **git commit**（仅提交）或 **commit + push**（提交并推送）

### Tab 2：Code Review

1. 选择 diff 来源
2. 点击 **Run Review**，LLM 返回总评分（0-100）和审查状态（APPROVED / NEEDS WORK）
3. 按 severity 分组（🔴 Error / 🟡 Warning / 🔵 Info）展开查看每条问题详情与修复建议

### Tab 3：Changelog

1. 填写版本号、起止 tag（可选）
2. **Preview** 仅预览，**Save CHANGELOG.md** 直接写入仓库根目录
3. 右侧展示各 section 条目明细与完整 Markdown 预览

### Tab 4：PR Description

1. 填写 Since（基础分支/tag）和 Until（目标 ref，留空默认 HEAD）
2. 点击 **Generate PR Description**
3. 右侧显示结构化摘要与可直接复制到 GitHub / GitLab 的完整 Markdown

### Tab 5：Stats

1. 设置最大分析提交数，点击 **Analyse**
2. 顶部展示总提交数、贡献者数、时间跨度三个指标
3. 下方展示 Commit Type 分布柱状图与 Top 10 最常改动文件柱状图（依赖 `altair`，未安装时降级为表格）

### Tab 6：History Clusters

1. 设置分析的历史提交数量
2. 选择聚类模式（关键词分组 / 语义向量聚类）
3. 查看各风格聚类下的提交列表
4. 点击 **Use as style examples** 将代表样本注入 Generate Tab 的 Prompt

---

## 项目结构

```
GitCMGhelper/
├── mycore/
│   ├── __init__.py
│   ├── schemas.py          # 数据模型：DiffContext、ValidationResult、ReviewResult 等
│   ├── parser.py           # GitDiffParser — 提取 diff 与仓库元信息
│   ├── generator.py        # CommitMessageGenerator — LLM 生成提交信息
│   ├── validator.py        # CommitValidator — Conventional Commits 校验
│   ├── reviewer.py         # CodeReviewer — LLM 代码审查
│   ├── changelog.py        # ChangelogGenerator — 历史提交归档
│   ├── pr_generator.py     # PRDescriptionGenerator — PR 描述生成
│   ├── stats.py            # RepoStats — 仓库统计分析
│   └── cluster.py          # CommitCluster — 语义聚类与风格注入
├── interfaces/
│   ├── cli.py              # CLI（Typer + Rich）
│   └── app.py              # WebUI（Streamlit）
├── test/
│   └── test_mvp.py
├── .gitignore
├── pyproject.toml
└── README.md
```

---

## Conventional Commits 速查

```
<type>(<scope>): <subject>

type：feat | fix | docs | style | refactor | perf | test | chore | ci | build | revert
      加 ! 表示 Breaking Change，如：feat(api)!: redesign response format

示例：
  feat(auth): add OAuth2 login flow
  fix(api): handle null response from payment gateway
  docs: update README with setup instructions
  chore!: drop Python 3.8 support
```

---

## 系统结构

1. **Git Data Layer**
   - git diff
   - git log
   - commit metadata

2. **Processing Layer**
   - diff parser
   - commit clustering
   - history indexing

3. **LLM Intelligence Layer**
   - commit message generation
   - code review
   - PR description generation
   - Git history Q&A (RAG)

4. **Interface Layer**
   - CLI interface
   - Web UI (Streamlit)
