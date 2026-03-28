"""i18n — minimal bilingual string table for the WebUI.

Usage:
    from mycore.i18n import t, set_lang
    set_lang("zh")
    print(t("sidebar.title"))   # → "⚙️ 配置"
"""
from __future__ import annotations

_STRINGS: dict[str, dict[str, str]] = {
    # ── Sidebar ───────────────────────────────────────────────────────────────
    "sidebar.title":              {"en": "⚙️ Configuration",         "zh": "⚙️ 配置"},
    "sidebar.llm_backend":        {"en": "LLM Backend",               "zh": "LLM 后端"},
    "sidebar.backend":            {"en": "Backend",                   "zh": "后端"},
    "sidebar.model":              {"en": "Model",                     "zh": "模型"},
    "sidebar.api_keys":           {"en": "API Keys",                  "zh": "API 密钥"},
    "sidebar.api_key":            {"en": "API Key",                   "zh": "API Key"},
    "sidebar.base_url":           {"en": "Base URL",                  "zh": "Base URL"},
    "sidebar.repository":         {"en": "Repository",                "zh": "仓库"},
    "sidebar.active_repo":        {"en": "Active repo",               "zh": "当前仓库"},
    "sidebar.repo_path":          {"en": "Repo path",                 "zh": "仓库路径"},
    "sidebar.git_add":            {"en": "git add .",                 "zh": "git add ."},
    "sidebar.staged_all":         {"en": "Staged all changes.",       "zh": "已暂存所有改动。"},
    "sidebar.add_remove_repo":    {"en": "➕ Add / remove repo",      "zh": "➕ 添加 / 删除仓库"},
    "sidebar.local_path":         {"en": "Local path",                "zh": "本地路径"},
    "sidebar.display_name":       {"en": "Display name (auto if blank)", "zh": "显示名称（留空自动检测）"},
    "sidebar.add_registry":       {"en": "Add to registry",           "zh": "添加到仓库列表"},
    "sidebar.remove_repo":        {"en": "Remove repo",               "zh": "删除仓库"},
    "sidebar.remove":             {"en": "Remove",                    "zh": "删除"},
    "sidebar.enter_path":         {"en": "Enter a local path first.", "zh": "请先输入本地路径。"},
    "sidebar.candidates":         {"en": "Candidates (top-k)",        "zh": "候选数量（top-k）"},
    "sidebar.hook_mgmt":          {"en": "🪝 Git Hook Management",    "zh": "🪝 Git Hook 管理"},
    "sidebar.hook_caption":       {"en": "Install hooks into `.git/hooks/` to enforce rules automatically.", "zh": "安装 hook 到 `.git/hooks/`，自动执行规范校验。"},
    "sidebar.install":            {"en": "Install",                   "zh": "安装"},
    "sidebar.installed":          {"en": "✅ Installed",              "zh": "✅ 已安装"},
    "sidebar.not_installed":      {"en": "⬜ Not installed",          "zh": "⬜ 未安装"},
    "sidebar.force_install":      {"en": "Force install (backup existing)", "zh": "强制安装（备份原 hook）"},
    "sidebar.ui_language":        {"en": "🌐 UI Language",            "zh": "🌐 界面语言"},

    # ── Tab names ─────────────────────────────────────────────────────────────
    "tab.generate":    {"en": "Generate Commit",    "zh": "生成提交"},
    "tab.review":      {"en": "Code Review",        "zh": "代码审查"},
    "tab.changelog":   {"en": "Changelog",          "zh": "变更日志"},
    "tab.pr":          {"en": "PR Description",     "zh": "PR 描述"},
    "tab.stats":       {"en": "Stats",              "zh": "统计"},
    "tab.multi":       {"en": "Multi-Repo",         "zh": "多仓库"},
    "tab.revert":      {"en": "Revert",             "zh": "回滚"},
    "tab.template":    {"en": "Templates",          "zh": "模板配置"},
    "tab.split":       {"en": "Smart Split",        "zh": "智能拆分"},
    "tab.cluster":     {"en": "History Clusters",   "zh": "历史聚类"},

    # ── Generate Tab ──────────────────────────────────────────────────────────
    "gen.diff_input":       {"en": "Diff Input",                      "zh": "Diff 输入"},
    "gen.source":           {"en": "Source",                          "zh": "来源"},
    "gen.from_repo":        {"en": "From repo (staged)",              "zh": "从仓库读取（已暂存）"},
    "gen.paste":            {"en": "Paste diff manually",             "zh": "手动粘贴 diff"},
    "gen.load_diff":        {"en": "Load diff from repo",             "zh": "从仓库加载 diff"},
    "gen.paste_placeholder":{"en": "diff --git a/foo.py ...",         "zh": "diff --git a/foo.py ..."},
    "gen.generated":        {"en": "Generated Messages",              "zh": "生成结果"},
    "gen.load_first":       {"en": "Load or paste a diff on the left.", "zh": "请在左侧加载或粘贴 diff。"},
    "gen.empty_diff":       {"en": "Empty diff.",                     "zh": "Diff 为空。"},
    "gen.intent_expander":  {"en": "💬 Tell the AI what you did (optional but recommended)", "zh": "💬 告诉 AI 你做了什么（可选，但推荐填写）"},
    "gen.intent_caption":   {"en": "The AI can only see *what* changed, not *why*. Your note is injected as high-priority context.", "zh": "AI 只能看到改了什么，不知道为什么改。你的说明会作为高优先级上下文注入 Prompt。"},
    "gen.intent_placeholder":{"en": "e.g. Optimised login endpoint, also patched a null-pointer edge case.", "zh": "例如：优化了登录接口性能，顺带修了一个空指针边界问题。"},
    "gen.lang_label":       {"en": "Message language",                "zh": "消息语言"},
    "gen.generate_btn":     {"en": "Generate",                        "zh": "生成"},
    "gen.style_injected":   {"en": "Style injection: {n} examples loaded.", "zh": "风格注入：已加载 {n} 个样本。"},
    "gen.template_loaded":  {"en": "Template: {n} types · scope={s}","zh": "模板：{n} 种类型 · scope={s}"},
    "gen.candidates_label": {"en": "**Candidates** — click Use to select and edit:", "zh": "**候选列表** — 点击「使用」选中并编辑："},
    "gen.use_this":         {"en": "Use this",                        "zh": "使用"},
    "gen.edit_title":       {"en": "✏️ Edit & finalise",             "zh": "✏️ 编辑 & 确认"},
    "gen.edit_caption":     {"en": "The message below is editable. Validator runs on every keystroke.", "zh": "下方消息可自由编辑，每次按键触发实时校验。"},
    "gen.valid_msg":        {"en": "✅ Format valid — ready to commit.", "zh": "✅ 格式合规 — 可以提交。"},
    "gen.confirm_btn":      {"en": "Confirm message",                 "zh": "确认消息"},
    "gen.discard_btn":      {"en": "Discard",                         "zh": "丢弃"},
    "gen.override_warning": {"en": "⚠️ Message does not pass Conventional Commits. Use it anyway?", "zh": "⚠️ 消息不符合 Conventional Commits 规范，确定仍要使用吗？"},
    "gen.yes_use_anyway":   {"en": "Yes, use it anyway",              "zh": "是，仍然使用"},
    "gen.cancel":           {"en": "Cancel",                          "zh": "取消"},
    "gen.ready_to_commit":  {"en": "Ready to commit: `{msg}`",        "zh": "即将提交：`{msg}`"},
    "gen.commit_btn":       {"en": "git commit",                      "zh": "git commit"},
    "gen.commit_push_btn":  {"en": "commit + push",                   "zh": "提交并推送"},
    "gen.committed":        {"en": "Committed!",                      "zh": "提交成功！"},
    "gen.pushed":           {"en": "Pushed successfully!",            "zh": "推送成功！"},
    "gen.commit_failed":    {"en": "Commit failed: {err}",            "zh": "提交失败：{err}"},
    "gen.push_failed":      {"en": "Push failed: {err}",              "zh": "推送失败：{err}"},
    "gen.upstream_tip":     {"en": "Tip: run `git push --set-upstream origin {branch}` once.", "zh": "提示：请先执行 `git push --set-upstream origin {branch}` 设置上游。"},
    "gen.history_title":    {"en": "📋 Recent commits via this tool", "zh": "📋 本工具近期提交记录"},
    "gen.no_history":       {"en": "No history yet — recorded after each successful commit.", "zh": "暂无记录，每次成功提交后自动保存。"},
    "gen.diff_large":       {"en": "⚠️ **Diff is very large (~{n} tokens).** Recommend splitting.", "zh": "⚠️ **Diff 非常大（约 {n} tokens）。** 建议拆分提交。"},
    "gen.diff_medium":      {"en": "🟡 **Diff is moderately large (~{n} tokens).** Consider splitting.", "zh": "🟡 **Diff 较大（约 {n} tokens）。** 可考虑拆分。"},

    # ── Code Review Tab ───────────────────────────────────────────────────────
    "rev.title":            {"en": "LLM Code Review",                 "zh": "LLM 代码审查"},
    "rev.caption":          {"en": "Get quality feedback on staged changes before committing.", "zh": "提交前获取 LLM 对暂存改动的质量反馈。"},
    "rev.run_review":       {"en": "Run Review",                      "zh": "开始审查"},
    "rev.export_md":        {"en": "📄 Export Review as Markdown",    "zh": "📄 导出审查报告（Markdown）"},
    "rev.download_md":      {"en": "⬇️ Download as .md file",        "zh": "⬇️ 下载 .md 文件"},
    "rev.history":          {"en": "Review History",                  "zh": "审查历史"},

    # ── Template Tab ──────────────────────────────────────────────────────────
    "tmpl.title":           {"en": "Commit Message Templates",        "zh": "提交信息模板配置"},
    "tmpl.caption":         {"en": "Customise commit rules — saved to `.gcmg_config.json`.", "zh": "自定义提交规范，保存至 `.gcmg_config.json`。"},
    "tmpl.allowed_types":   {"en": "**Allowed Commit Types**",        "zh": "**允许的提交类型**"},
    "tmpl.types_hint":      {"en": "One type per line",               "zh": "每行一个类型"},
    "tmpl.scopes":          {"en": "**Suggested Scopes**",            "zh": "**建议的 Scope**"},
    "tmpl.scopes_hint":     {"en": "One scope per line (optional)",   "zh": "每行一个 scope（可选）"},
    "tmpl.constraints":     {"en": "**Constraints**",                 "zh": "**约束条件**"},
    "tmpl.max_len":         {"en": "Max subject length (chars)",      "zh": "主题最大长度（字符）"},
    "tmpl.req_scope":       {"en": "Require scope on every commit",   "zh": "每次提交强制填写 scope"},
    "tmpl.pref_lang":       {"en": "Preferred language",              "zh": "首选语言"},
    "tmpl.extra_llm":       {"en": "**Extra LLM Instruction**",       "zh": "**额外 LLM 指令**"},
    "tmpl.footer":          {"en": "**Footer Template**",             "zh": "**Footer 模板**"},
    "tmpl.save":            {"en": "Save Config",                     "zh": "保存配置"},
    "tmpl.reset":           {"en": "Reset to Defaults",               "zh": "恢复默认"},
    "tmpl.export":          {"en": "📤 Export Config",                "zh": "📤 导出配置"},
    "tmpl.import":          {"en": "📥 Import Config",                "zh": "📥 导入配置"},
    "tmpl.export_caption":  {"en": "Download your template config to share with teammates.", "zh": "下载模板配置，可分享给团队成员。"},
    "tmpl.import_caption":  {"en": "Upload a `.gcmg_config.json` exported from another repo.", "zh": "上传从其他仓库导出的 `.gcmg_config.json` 文件。"},
    "tmpl.import_success":  {"en": "✅ Config imported and saved.",   "zh": "✅ 配置已导入并保存。"},
    "tmpl.import_error":    {"en": "❌ Invalid config file: {err}",   "zh": "❌ 配置文件无效：{err}"},
    "tmpl.active":          {"en": "Config file: `{name}` ✅",        "zh": "配置文件：`{name}` ✅"},
    "tmpl.no_config":       {"en": "No config file — using defaults.","zh": "无配置文件，使用默认值。"},
    "tmpl.preview_prompt":  {"en": "Preview LLM prompt hint",         "zh": "预览 LLM Prompt 规则"},
    "tmpl.no_hints":        {"en": "(no custom hints — all defaults)","zh": "（无自定义规则，全部使用默认值）"},

    # ── Stats Tab ─────────────────────────────────────────────────────────────
    "stats.title":          {"en": "Repository Statistics",           "zh": "仓库统计"},
    "stats.max_commits":    {"en": "Max commits to analyse",          "zh": "最大分析提交数"},
    "stats.analyse":        {"en": "Analyse",                         "zh": "开始分析"},
    "stats.total_commits":  {"en": "**Total Commits**",               "zh": "**总提交数**"},
    "stats.contributors":   {"en": "**Contributors**",                "zh": "**贡献者**"},
    "stats.date_range":     {"en": "**Date Range**",                  "zh": "**时间跨度**"},
    "stats.health_title":   {"en": "**Commit Health Report**",        "zh": "**提交健康度报告**"},
    "stats.health_caption": {"en": "Rule-based analysis of commit habits.", "zh": "基于规则的提交习惯分析。"},

    # ── Common ────────────────────────────────────────────────────────────────
    "common.load_diff":     {"en": "Load diff",                       "zh": "加载 diff"},
    "common.paste_diff":    {"en": "Paste diff",                      "zh": "粘贴 diff"},
    "common.branch":        {"en": "Branch",                          "zh": "分支"},
    "common.error":         {"en": "Error: {err}",                    "zh": "错误：{err}"},
    "common.no_staged":     {"en": "No staged changes found.",        "zh": "未找到已暂存的改动。"},
    "common.required":      {"en": "required",                        "zh": "必填"},
    "common.optional":      {"en": "optional",                        "zh": "可选"},
}

_lang: str = "en"


def set_lang(lang: str) -> None:
    """Set the active language ('en' or 'zh')."""
    global _lang
    if lang in ("en", "zh"):
        _lang = lang


def get_lang() -> str:
    return _lang


def tem(key: str, **kwargs) -> str:
    """Return the translated string for *key* in the current language.

    Supports simple format substitution via keyword args:
        t("gen.style_injected", n=3)  →  "Style injection: 3 examples loaded."
    """
    row = _STRINGS.get(key)
    if row is None:
        return key   # fallback: show the key itself
    text = row.get(_lang) or row.get("en") or key
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, ValueError):
            pass
    return text
