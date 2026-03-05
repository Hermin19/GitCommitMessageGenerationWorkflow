# GitCMGhelper

> **基于 LLM 的 Git 智能工作流助手**
> 覆盖代码审查、提交信息生成、历史 Changelog 归档三大场景，让每一次 `git commit` 都高质量、有迹可循。

---

## 功能概览

| 模块 | 功能 | CLI 命令 | WebUI Tab |
|------|------|----------|-----------|
| **CommitMessageGenerator** | 分析 diff，调用 LLM 生成 Conventional Commits 格式提交信息 | `generate` | Generate Commit |
| **CommitValidator** | 校验提交信息格式，自动给出修复建议 | `validate` | 内嵌于 Generate |
| **CodeReviewer** | LLM 审查代码变更，输出评分、问题列表与修复建议 | `review` | Code Review |
| **ChangelogGenerator** | 解析 git 历史，生成结构化 `CHANGELOG.md` | `changelog` | Changelog |
| **CommitCluster** | 对历史提交做语义聚类，提取风格样本注入 Prompt | — | History Clusters |
| **PRDesciptionGenerator** | 基于 commit 区间自动生成结构化 PR/MR 描述（标题、摘要、变更列表等） | `pr` | PR Description |
| **GitHistoryQA** | Git 历史问答系统（RAG）：从历史提交中检索并回答开发问题 | `ask` | History Q&A |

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
py -3.10 -m pip install typer rich openai streamlit -i https://pypi.tuna.tsinghua.edu.cn/simple/

# 可选：语义聚类（需下载约 90MB 模型）
py -3.10 -m pip install scikit-learn sentence-transformers -i https://pypi.tuna.tsinghua.edu.cn/simple/
```

---

## 配置

```bash
# DeepSeek（推荐）
export OPENAI_API_KEY=你的APIKey
export OPENAI_BASE_URL=https://api.deepseek.com

# 永久写入 ~/.bashrc
echo 'export OPENAI_API_KEY=你的APIKey' >> ~/.bashrc
echo 'export OPENAI_BASE_URL=https://api.deepseek.com' >> ~/.bashrc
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
# 审查当前仓库的变更
PYTHONPATH=. py -3.10 -m interfaces.cli review --model deepseek-chat

# 审查指定仓库
PYTHONPATH=. py -3.10 -m interfaces.cli review --repo "D:/path/to/repo" --model deepseek-chat
```

**输出示例：**

```
┌─ Review Result ──────────────────────────────────────────┐
│ Score:    82/100                                          │
│ Status:   APPROVED                                        │
│ Summary:  Overall good quality. Minor style issues found. │
└──────────────────────────────────────────────────────────┘

Issues Found:
  WARN  style   auth.py   print statement left in   → Remove before production
  INFO  todo    api.py    TODO: handle edge case     → Consider implementing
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

从 git 历史自动生成结构化的版本日志。

```bash
# 生成 Unreleased 变更日志（默认）
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --model deepseek-chat

# 指定版本号和范围
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --version v1.1.0 --since v1.0.0

# 仅预览，不写入文件
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --preview

# 指定输出路径
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --version v1.0.0 --output ./docs/CHANGELOG.md
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--version` | 版本标签 | `Unreleased` |
| `--since` | 起始 tag/ref（如 `v1.0.0`） | 无（从头开始） |
| `--until` | 结束 tag/ref | `HEAD` |
| `--max` | 最多包含的提交数 | `100` |
| `--preview` | 仅打印，不保存文件 | `False` |
| `--output` | 输出文件路径 | `<repo>/CHANGELOG.md` |

**生成格式示例：**

```markdown
## [v1.1.0] — 2025-06-01

### Breaking Changes

- **api**: redesign response format (abc1234)

### Features

- **auth**: add OAuth2 login flow (def5678)
- add dark mode support (ghi9012)

### Bug Fixes

- **parser**: handle empty diff edge case (jkl3456)

### Documentation

- update README with setup instructions (mno7890)
```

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

### pr—

根据指定 commit 区间自动生成结构化 Pull Request / Merge Request 描述。

系统会：

1. 读取指定分支或 tag 之间的 commit
2. 提取变更摘要
3. 调用 LLM 生成标准化 PR 描述

生成内容包括：

- PR 标题
- 一句话摘要
- 主要变更列表
- 影响范围
- 测试建议
- 完整 Markdown 描述

### 示例

```
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since main --model deepseek-chat
```

输出示例：

```
## Title
feat: improve authentication and API error handling

## Summary
This PR improves the authentication workflow and fixes several API error handling issues.

## Changes
- refactor login validation logic
- add error handling for token expiration
- improve API response format

## Impact
- authentication module
- API response schema

## Testing
- unit tests for login module
- API integration tests
```

参数：

| 参数      | 说明           |
| --------- | -------------- |
| `--since` | 起始分支或 tag |
| `--until` | 结束 commit    |
| `--repo`  | 仓库路径       |
| `--model` | LLM 模型       |

------

# Git 历史问答（ask）

GitHistoryQA 提供 **基于 Git 历史的开发问答能力**。

系统会：

1. 读取 Git 历史 commit
2. 构建本地语料库
3. 根据用户问题检索相关提交
4. 将检索结果作为上下文输入 LLM
5. 生成解释性回答

该模块采用 **RAG（Retrieval-Augmented Generation）架构**。

### 示例

```
PYTHONPATH=. py -3.10 -m interfaces.cli ask --model deepseek-chat
```

进入交互模式：

```
Ask a question about the repository history.

> why was authentication refactored?

Answer:
The authentication module was refactored in commit 3a82f1 to improve token validation
and reduce duplicated logic.

Relevant commits:
- 3a82f1 refactor auth validation
- 9b7f33 fix token expiration bug
```

## WebUI 使用

```bash
PYTHONPATH=. py -3.10 -m streamlit run interfaces/app.py
```

浏览器打开 `http://localhost:8501`，左侧边栏配置 Backend / Model / API Key / Repo Path。

### Tab 1：Generate Commit

1. 选择 diff 来源（从仓库读取 / 手动粘贴）
2. 点击 **Generate** 调用 LLM，每条候选显示 OK / FAIL 校验状态
3. 点击 **Use this** 选中，再点 **git commit** 一键提交

### Tab 2：Code Review

1. 选择 diff 来源（与 Generate 独立）
2. 点击 **Run Review**，等待 LLM 审查
3. 查看总评分（0-100）、审查状态（APPROVED / NEEDS WORK）
4. 按 severity 分组展开查看每条问题的详细描述与修复建议

### Tab 3：Changelog

1. 填写版本号、起止 tag（可选）、最大提交数
2. 点击 **Preview** 仅预览，或 **Save CHANGELOG.md** 直接写入仓库
3. 右侧展示各 section 条目明细与完整 Markdown 预览

### Tab 4：History Clusters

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
│   ├── schemas.py        # 数据模型：DiffContext、ValidationResult、ReviewResult、ChangelogResult
│   ├── parser.py         # GitDiffParser — 提取 diff 与仓库元信息
│   ├── generator.py      # CommitMessageGenerator — LLM 生成提交信息
│   ├── validator.py      # CommitValidator — Conventional Commits 校验
│   ├── reviewer.py       # CodeReviewer — LLM 代码审查
│   ├── changelog.py      # ChangelogGenerator — 历史提交归档
│   └── cluster.py        # CommitCluster — 语义聚类与风格注入
├── interfaces/
│   ├── cli.py            # CLI（Typer + Rich）
│   └── app.py            # WebUI（Streamlit）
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
