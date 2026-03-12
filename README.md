# GitCMGhelper

> **基于 LLM 的 Git 智能工作流助手**
> 覆盖提交信息生成、代码审查、PR 描述、历史归档、仓库统计、多仓库管理、提交回滚八大场景，让每一次 `git commit` 都高质量、有迹可循。

---

## 功能概览

| 模块 | 功能 | CLI 命令 | WebUI Tab |
|------|------|----------|-----------|
| **CommitMessageGenerator** | 分析 diff，调用 LLM 生成 Conventional Commits 格式提交信息，支持中英文切换 | `generate` | Generate Commit |
| **CommitValidator** | 校验提交信息格式，自动给出修复建议 | `validate` | 内嵌于 Generate |
| **DiffCleaner** | 清洗 diff 噪声，压缩上下文行，降低 Token 消耗 | — | 内嵌于所有 Tab |
| **CodeReviewer** | LLM 审查代码变更，输出评分、问题列表与修复建议，支持按文件/严重度分组，保存审查历史 | `review` | Code Review |
| **ChangelogGenerator** | 解析 git 历史，生成结构化 `CHANGELOG.md`，支持自动打 tag 与 JSON 导出 | `changelog` | Changelog |
| **PRDescriptionGenerator** | 汇总 commit 区间，生成 Pull Request 描述 | `pr` | PR Description |
| **RepoStats** | 统计 commit type 分布、Top 10 改动文件、贡献者详情 | `stats` | Stats |
| **RepoRegistry** | 多仓库注册与统一管理，持久化保存至 `~/.gcmg_repos.json` | — | 侧边栏 + Multi-Repo |
| **CommitReverter** | LLM 分析回滚影响，执行 `git revert` 并自动生成规范 revert message | — | Revert |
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
py -3.10 -m pip install typer rich openai streamlit altair pandas -i https://pypi.tuna.tsinghua.edu.cn/simple/

# 可选：语义聚类（需下载约 90MB 模型）
py -3.10 -m pip install scikit-learn sentence-transformers -i https://pypi.tuna.tsinghua.edu.cn/simple/
```

---

## 快速启动

将项目根目录下的 `start.bat` 中的 API Key 填写完整后，**双击即可启动**，无需打开命令行。

```bat
# start.bat（填写 API Key 后双击运行）
set OPENAI_API_KEY=你的APIKey
set OPENAI_BASE_URL=https://api.deepseek.com
```

也可以右键 `start.bat` → **发送到 → 桌面快捷方式**，之后从桌面一键打开。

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
# 基础用法
PYTHONPATH=. py -3.10 -m interfaces.cli generate --model deepseek-chat

# 生成 3 个候选，交互式选择
PYTHONPATH=. py -3.10 -m interfaces.cli generate --top-k 3 --model deepseek-chat

# 预览模式，不实际提交
PYTHONPATH=. py -3.10 -m interfaces.cli generate --dry-run --model deepseek-chat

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

```bash
# 从 main 分支到 HEAD 之间的所有提交
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since main --model deepseek-chat

# 保存到文件
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since main --output pr.md --model deepseek-chat
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--since` | 基础分支或 tag | 无 |
| `--until` | 目标 ref | `HEAD` |
| `--max` | 最多包含提交数 | `50` |
| `--output` | 保存路径 | 无（直接打印） |

---

### stats — 仓库统计看板

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli stats

# 指定仓库与分析深度
PYTHONPATH=. py -3.10 -m interfaces.cli stats --repo "D:/path/to/repo" --max 200
```

输出内容：总提交数、贡献者数、时间跨度、Commit Type 分布、Top 10 最常改动文件。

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

浏览器打开 `http://localhost:8501`。

### 侧边栏

- **LLM Backend**：选择后端（openai / anthropic / ollama）与模型名称
- **API Keys**：填写 API Key 和 Base URL（DeepSeek 填 `https://api.deepseek.com`）
- **Repository**：从已注册仓库中下拉选择，显示当前分支、staged/unstaged 状态与 Remote URL
- **➕ Add / remove repo**：展开后填写本地路径即可注册新仓库，Remote URL 自动检测

---

### Tab 1：Generate Commit

1. 选择 diff 来源（从仓库读取 / 手动粘贴）
2. 加载后 diff 以**文件树折叠**展示，点开单个文件查看变更内容
3. 选择生成语言（**English** / **中文**）
4. 点击 **Generate**，每条候选以 ✅ / ❌ 显示校验状态，校验失败时同行展示修复建议
5. 点击 **Use this** 选中后，可选择：
   - **git commit**：仅提交
   - **commit + push**：提交并推送，若缺少 upstream 自动提示设置命令

---

### Tab 2：Code Review

1. 选择 diff 来源，点击 **Run Review**
2. 顶部显示总评分（0-100）与审查状态（APPROVED / NEEDS WORK）
3. 通过 **severity 过滤**（error / warning / info）和 **category 过滤**缩小问题范围
4. 切换 **Group by** 在"按严重度"与"按文件"两种视图间切换
5. 每次审查结果自动保存至 `.git/gcmg_reviews.json`，底部展开 **Review History** 可查看历史评分趋势

---

### Tab 3：Changelog

1. 填写版本号、起止 tag（可选）
2. 可选勾选：
   - **Also create git tag**：保存后自动执行 `git tag <version>`
   - **Also export JSON**：同步生成 `CHANGELOG.json`，供 CI/CD 流水线消费
3. **Preview** 仅预览，**Save CHANGELOG.md** 写入仓库根目录
4. 右侧展示各 section 条目明细与完整 Markdown 预览

---

### Tab 4：PR Description

1. 填写 Since（基础分支/tag）和 Until（目标 ref，留空默认 HEAD）
2. 点击 **Generate PR Description**
3. 右侧显示结构化摘要与可直接复制到 GitHub / GitLab 的完整 Markdown（含测试 checklist）

---

### Tab 5：Stats

1. 设置最大分析提交数，点击 **Analyse**
2. 顶部展示总提交数、贡献者数、时间跨度
3. Commit Type 分布柱状图 + Top 10 最常改动文件柱状图
4. **Contributor Details**：下拉选择贡献者，展开该贡献者的 commit type 分布与月度活跃折线图

---

### Tab 6：Multi-Repo

统一管理和横向对比所有已注册仓库。点击 **Run Analysis** 后进入五个子 Tab：

| 子 Tab | 内容 |
|--------|------|
| **Overview** | 汇总表：各仓库提交数、贡献者、主力 type、时间跨度 |
| **Commit Count** | 柱状图对比各仓库总提交数与贡献者数 |
| **Type Heatmap** | 热力图：横轴 type、纵轴仓库，颜色深浅表示该 type 占比，格子内显示百分比 |
| **Hot Files** | 所有仓库 Top 10 文件合并横向柱状图，颜色区分仓库 |
| **Timeline** | 按月统计各仓库提交折线图，直观对比项目活跃周期 |

---

### Tab 7：Revert

安全回滚历史提交，避免误操作。

1. 点击 **Load Commits** 加载最近 N 条提交
2. 点击 **Select** 选中目标提交
3. 点击 **Analyse Impact**，LLM 输出：
   - 该提交的功能摘要
   - 回滚后的潜在风险列表
   - 受影响的模块/文件区域
4. 确认风险后勾选"I understand"，可编辑 revert message
5. 点击 **Execute Revert** 执行 `git revert --no-commit` + `git commit`

---

### Tab 8：History Clusters

1. 设置分析的历史提交数量
2. 选择聚类模式：
   - **关键词分组**：基于 commit type 正则，无需额外依赖
   - **语义向量聚类**：使用 `sentence-transformers` + KMeans，需额外安装
3. 查看各风格聚类下的提交列表
4. 点击 **Use as style examples** 将代表样本注入 Generate Tab 的 Prompt，风格持久化保存至 `.git/gcmg_style_examples.json`

---

## 项目结构

```
GitCMGhelper/
├── mycore/
│   ├── __init__.py
│   ├── schemas.py          # 数据模型：DiffContext、ValidationResult、ReviewResult 等
│   ├── parser.py           # GitDiffParser + DiffCleaner
│   ├── generator.py        # CommitMessageGenerator（支持中英文）
│   ├── validator.py        # CommitValidator — Conventional Commits 校验
│   ├── reviewer.py         # CodeReviewer — LLM 代码审查
│   ├── changelog.py        # ChangelogGenerator — 历史提交归档
│   ├── pr_generator.py     # PRDescriptionGenerator — PR 描述生成
│   ├── stats.py            # RepoStats — 仓库统计分析
│   ├── registry.py         # RepoRegistry — 多仓库注册与管理
│   ├── reverter.py         # CommitReverter — LLM 辅助回滚
│   ├── cluster.py          # CommitCluster — 语义聚类与风格注入
│   └── qa.py               # GitHistoryQA（本地向量检索，可选）
├── interfaces/
│   ├── cli.py              # CLI（Typer + Rich）
│   └── app.py              # WebUI（Streamlit）
├── start.bat               # Windows 一键启动脚本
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

英文示例：
  feat(auth): add OAuth2 login flow
  fix(api): handle null response from payment gateway
  refactor: extract user validation helper

中文示例（系统支持中文模式）：
  feat(auth): 新增 OAuth2 登录功能
  fix(api): 修复支付接口空响应异常
  refactor: 提取用户校验为独立函数
```

---

## 系统架构

```
┌─────────────────────────────────────────────────────┐
│                   Interface Layer                    │
│            CLI (Typer)  │  WebUI (Streamlit)         │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                  LLM Intelligence Layer              │
│  CommitGenerator │ CodeReviewer │ PRGenerator        │
│  CommitReverter  │ ChangelogGenerator                │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                   Processing Layer                   │
│  DiffCleaner │ CommitCluster │ RepoStats             │
│  CommitValidator │ RepoRegistry                      │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                   Git Data Layer                     │
│       git diff │ git log │ commit metadata           │
└─────────────────────────────────────────────────────┘
```
