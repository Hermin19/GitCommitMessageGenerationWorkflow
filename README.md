# GitCMGhelper

> **基于 LLM 的 Git 智能工作流助手**
> 覆盖提交信息生成、代码审查、PR 描述、历史归档、仓库统计、多仓库管理、提交回滚、智能拆分十大场景，让每一次 `git commit` 都高质量、有迹可循。

---

## 功能概览

| 模块 | 功能 | CLI | WebUI Tab |
|------|------|-----|-----------|
| **CommitMessageGenerator** | 分析 diff，结合开发者意图，调用 LLM 生成 Conventional Commits 格式提交信息，支持中英文 | `generate` | 生成提交 |
| **CommitValidator** | 校验提交信息格式，实时反馈，给出修复建议 | `validate` | 内嵌于生成提交 |
| **DiffCleaner** | 语义感知 Diff 压缩：保留结构锚点（def/class/function），过滤噪声，减少约 28% Token | — | 所有 Tab 内嵌 |
| **CodeReviewer** | LLM 审查代码变更，输出评分、问题列表与修复建议，支持按文件/严重度分组，历史记录，Markdown 导出 | `review` | 代码审查 |
| **ChangelogGenerator** | 解析 git 历史，生成结构化 `CHANGELOG.md`，支持自动打 tag 与 JSON 导出 | `changelog` | 变更日志 |
| **PRDescriptionGenerator** | 汇总 commit 区间，生成结构化 Pull Request 描述 | `pr` | PR 描述 |
| **RepoStats** | 统计 commit type 分布、Top 10 改动文件、贡献者详情、提交健康度报告 | `stats` | 统计 |
| **RepoRegistry** | 多仓库注册与统一管理，持久化至 `~/.gcmg_repos.json` | — | 侧边栏 + 多仓库 |
| **CommitReverter** | LLM 分析回滚影响，执行 `git revert` 并自动生成规范 revert message | `revert` | 回滚 |
| **CommitTemplateManager** | 项目级提交规范配置，支持自定义 type/scope/长度约束，配置文件导出/导入 | — | 模板配置 |
| **CommitSplitter** | LLM 分析大 diff，建议拆分方案，按顺序逐条执行原子提交 | — | 智能拆分 |
| **CommitCluster** | 历史提交语义聚类，提取风格样本注入 Prompt | — | 历史聚类 |
| **HookManager** | 安装/卸载 git hooks，`commit-msg` 强制校验，`pre-commit` 大 diff 预警 | — | 侧边栏 |
| **i18n** | WebUI 中英文双语切换，90+ 字符串本地化 | — | 全局 |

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

### 方式一：直接运行（开发模式）

```bash
PYTHONPATH=. py -3.10 -m streamlit run interfaces/app.py
```

浏览器打开 `http://localhost:8501`。

### 方式二：打包为独立可执行文件

```bash
py -3.10 build_exe.py
```

生成 `dist/GitWorkflowAssistant/GitWorkflowAssistant.exe`，双击即可运行，无需安装 Python 或配置环境，3 秒后自动打开浏览器。

---

## 配置

```bash
# DeepSeek（推荐）
export OPENAI_API_KEY=你的APIKey
export OPENAI_BASE_URL=https://api.deepseek.com
export PYTHONIOENCODING=utf-8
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

所有命令在项目根目录下执行。

### generate — 生成提交信息

```bash
# 基础用法
PYTHONPATH=. py -3.10 -m interfaces.cli generate --model deepseek-chat

# 生成 3 个候选，交互式选择
PYTHONPATH=. py -3.10 -m interfaces.cli generate --top-k 3 --model deepseek-chat

# 预览模式，不实际提交
PYTHONPATH=. py -3.10 -m interfaces.cli generate --dry-run --model deepseek-chat
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--repo` | 仓库路径 | `.` |
| `--model` | LLM 模型名称 | `deepseek-chat` |
| `--backend` | `openai` / `anthropic` / `ollama` | 自动检测 |
| `--top-k` | 生成候选数量 | `1` |
| `--dry-run` | 仅预览，不执行 `git commit` | `False` |
| `--auto-add` | 是否自动执行 `git add .` | `True` |

---

### review — LLM 代码审查

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli review --model deepseek-chat
```

审查维度：`bug` / `security` / `performance` / `style` / `todo`

---

### changelog — 生成 CHANGELOG.md

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli changelog --version v1.1.0 --since v1.0.0
```

---

### pr — 生成 Pull Request 描述

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli pr --since main --model deepseek-chat
```

---

### stats — 仓库统计

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli stats --max 200
```

---

### revert — LLM 辅助回滚

```bash
# 交互式选择提交后回滚
PYTHONPATH=. py -3.10 -m interfaces.cli revert --model deepseek-chat

# 直接指定 hash
PYTHONPATH=. py -3.10 -m interfaces.cli revert --hash abc1234 --model deepseek-chat
```

---

### validate — 校验提交信息

```bash
PYTHONPATH=. py -3.10 -m interfaces.cli validate "feat(auth): add OAuth2 login"
# ✅ Valid

PYTHONPATH=. py -3.10 -m interfaces.cli validate "update something"
# ❌ Invalid: Missing ": " separator
#    Fix: chore: update something
```

---

## WebUI 使用

### 侧边栏

- **🌐 界面语言**：顶部切换 English / 中文，全局实时生效
- **LLM 配置**：选择后端、填写 API Key 和 Base URL
- **仓库管理**：下拉选择已注册仓库，显示分支、staged/unstaged 状态、Remote URL
- **➕ 添加/删除仓库**：填入本地路径自动检测名称和 Remote
- **🪝 Git Hook 管理**：一键安装/卸载 `commit-msg`（格式强制校验）和 `pre-commit`（大 diff 预警）

---

### 生成提交 Tab

1. 选择 diff 来源（仓库 / 手动粘贴），diff 以**文件树折叠**展示
2. 超过 6000 tokens 显示🔴拆分建议，超过 3000 tokens 显示🟡警告
3. 展开 `💬 告诉 AI 你做了什么`，填写意图说明（可选，显著提升准确率）
4. 选择语言（English / 中文），点击**生成**
5. 候选列表每条显示 ✅/❌ 校验状态和修复建议，点击**使用**进入编辑区
6. 编辑区实时校验，格式合规显示绿色，不合规显示橙色警告
7. 点击**确认消息**，格式不合规时弹出 Soft Gate 二次确认
8. 选择 **git commit** 或 **提交并推送**，提交成功后历史记录自动更新

---

### 代码审查 Tab

1. 加载 diff，点击**开始审查**
2. 顶部显示总评分（0-100）和状态（APPROVED / NEEDS WORK）
3. 按 severity（error/warning/info）和 category 过滤，切换"按严重度"/"按文件"分组
4. 审查结果自动保存至 `.git/gcmg_reviews.json`，底部查看历史评分趋势
5. 点击**导出审查报告（Markdown）**，可直接粘贴到 GitHub/GitLab PR comment 或下载 `.md` 文件

---

### 变更日志 Tab

1. 填写版本号、起止 tag，可选勾选自动打 tag 和导出 JSON
2. **预览** / **保存 CHANGELOG.md** 写入仓库根目录

---

### PR 描述 Tab

填写 Since 和 Until，生成含标题、摘要、变更列表、影响范围、测试 checklist 的完整 PR 描述。

---

### 统计 Tab

- Commit Type 分布柱状图 + Top 10 改动文件
- 贡献者详情：选择贡献者查看 type 分布和月度活跃折线图
- **提交健康度报告**：Fix Ratio / Commit Size / 提交频率 / 消息合规率四项评分，100 分制，附改进建议

---

### 多仓库 Tab

点击**运行分析**后进入五个子 Tab：Overview 汇总表 / Commit Count 对比 / Type 热力图 / Hot Files / Timeline 月度折线图。

---

### 回滚 Tab

1. 加载最近 N 条提交，选中目标
2. 点击**分析影响**，LLM 输出功能摘要、回滚风险列表、受影响模块
3. 确认风险后执行 `git revert`，失败时自动 abort 恢复工作区

---

### 模板配置 Tab

- 自定义允许的 type 列表、建议 scope、最大长度、是否强制 scope、首选语言、额外 LLM 指令、Footer 模板
- **导出配置**：下载 `.gcmg_config.json` 分享给团队成员
- **导入配置**：上传其他仓库的配置文件，一键同步团队规范
- 保存后 Generate Tab 下次调用自动注入这些规则

---

### 智能拆分 Tab

1. 加载 staged diff，点击**分析并建议拆分**
2. LLM 给出拆分方案：每条包含建议文件范围、commit message、拆分理由
3. 每条可单独编辑 message，按顺序执行，带进度条
4. 支持中途 Abort 恢复原始 staging

---

### 历史聚类 Tab

1. 选择聚类模式（关键词分组 / 语义向量聚类）
2. 查看各风格聚类下的提交列表
3. 点击**Use as style examples** 将代表样本注入 Generate 的 Prompt，风格持久化至 `.git/gcmg_style_examples.json`

---

## 项目结构

```
GitCMGhelper/
├── mycore/
│   ├── __init__.py
│   ├── schemas.py           # 数据模型：DiffContext、ValidationResult、ReviewResult 等
│   ├── parser.py            # GitDiffParser + DiffCleaner（语义感知压缩）
│   ├── generator.py         # CommitMessageGenerator（中英文双语、意图注入、风格注入）
│   ├── validator.py         # CommitValidator — Conventional Commits 校验
│   ├── reviewer.py          # CodeReviewer — LLM 代码审查
│   ├── changelog.py         # ChangelogGenerator — 历史提交归档
│   ├── pr_generator.py      # PRDescriptionGenerator — PR 描述生成
│   ├── stats.py             # RepoStats — 仓库统计 + 健康度报告
│   ├── registry.py          # RepoRegistry — 多仓库注册与管理
│   ├── reverter.py          # CommitReverter — LLM 辅助回滚
│   ├── splitter.py          # CommitSplitter — 智能提交拆分
│   ├── template_manager.py  # CommitTemplateManager — 项目级配置
│   ├── hook_manager.py      # HookManager — Git Hook 安装与管理
│   ├── i18n.py              # 双语字符串表（中英文 90+ 条目）
│   ├── cluster.py           # CommitCluster — 语义聚类与风格注入
│   └── qa.py                # GitHistoryQA（本地向量检索，可选）
├── interfaces/
│   ├── cli.py               # CLI（Typer + Rich）— 7 个命令
│   └── app.py               # WebUI（Streamlit）— 10 个 Tab
├── build_exe.py             # PyInstaller 一键打包脚本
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
  perf(db): reduce redundant queries in user lookup

中文示例：
  feat(auth): 新增 OAuth2 登录功能
  fix(api): 修复支付接口空响应异常
  perf(db): 减少用户查询中的冗余数据库调用
```

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                      Interface Layer                         │
│         CLI (Typer + Rich)  │  WebUI (Streamlit + i18n)     │
└────────────────────────┬────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────┐
│                   LLM Intelligence Layer                      │
│  CommitGenerator │ CodeReviewer  │ PRGenerator               │
│  CommitReverter  │ CommitSplitter│ ChangelogGenerator        │
└────────────────────────┬────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────┐
│                    Processing Layer                           │
│  DiffCleaner（语义压缩）│ CommitValidator │ RepoStats        │
│  CommitCluster          │ CommitTemplateManager              │
│  RepoRegistry           │ HookManager    │ i18n              │
└────────────────────────┬────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────┐
│                      Git Data Layer                           │
│        git diff │ git log │ git hooks │ commit metadata      │
└─────────────────────────────────────────────────────────────┘
```

---

## Prompt 工程设计要点

| 技术 | 应用模块 | 作用 |
|------|----------|------|
| 角色设定（Role Prompting） | 全部模块 | 锁定专业身份，提升输出质量 |
| 硬约束 + 负面示例 | CommitGenerator | 把超长率从 30% 压至 5% 以下 |
| 开发者意图注入 | CommitGenerator | 解决 LLM 只知 what 不知 why 的问题 |
| Few-shot 风格注入 | CommitGenerator | 与项目历史保持风格一致 |
| 强制 JSON 输出 | CodeReviewer / PRGenerator / CommitReverter | 消除 markdown 包裹，解析失败率降至 0% |
| 枚举约束 | CodeReviewer | 防止模型自造 severity/category 字段 |
| 双语 Prompt | CommitGenerator | 中文模式按汉字数约束，非简单翻译 |
