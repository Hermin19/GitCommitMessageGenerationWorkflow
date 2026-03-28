"""Streamlit WebUI for git-commit-gen."""
from __future__ import annotations
import sys, os, subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

st.set_page_config(
    page_title="Git Workflow Assistant",
    page_icon="🔀",
    layout="wide",
    initial_sidebar_state="expanded",
)

from mycore.i18n import tem, set_lang, get_lang
from mycore.parser import GitDiffParser
from mycore.generator import CommitMessageGenerator
from mycore.validator import CommitValidator
from mycore.cluster import CommitCluster
from mycore.reviewer import CodeReviewer
from mycore.changelog import ChangelogGenerator, SECTION_LABELS
from mycore.registry import RepoRegistry, RepoEntry
from mycore.stats import RepoStats

import json
from pathlib import Path

# ── Registry singleton (cached across reruns) ─────────────────────────────────
@st.cache_resource
def get_registry() -> RepoRegistry:
    return RepoRegistry()

STYLE_FILE = Path(".git") / "gcmg_style_examples.json"

def load_style_examples(repo: str) -> list:
    """Load persisted style examples for a repo."""
    p = Path(repo) / ".git" / "gcmg_style_examples.json"
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []

def save_style_examples(repo: str, examples: list) -> None:
    """Persist style examples inside the repo's .git folder."""
    p = Path(repo) / ".git" / "gcmg_style_examples.json"
    try:
        p.write_text(json.dumps(examples, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    # ── UI Language selector (always first) ───────────────────────────────────
    _ui_lang = st.radio(
        "🌐 UI Language / 界面语言",
        options=["English", "中文"],
        horizontal=True,
        key="ui_lang_radio",
        label_visibility="collapsed",
    )
    set_lang("zh" if _ui_lang == "中文" else "en")
    st.caption("🌐 UI Language / 界面语言")
    st.divider()

    st.title(tem("sidebar.title"))

    st.subheader(tem("sidebar.llm_backend"))
    backend = st.selectbox(tem("sidebar.backend"), ["openai", "anthropic", "ollama"], index=0)
    model_defaults = {"openai": "deepseek-chat", "anthropic": "claude-3-5-haiku-20241022", "ollama": "llama3"}
    model = st.text_input(tem("sidebar.model"), value=model_defaults[backend])

    st.subheader(tem("sidebar.api_keys"))
    api_key = st.text_input(tem("sidebar.api_key"), value=os.getenv("OPENAI_API_KEY", ""), type="password")
    base_url = st.text_input(tem("sidebar.base_url"), value=os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com"))
    if api_key:
        os.environ["OPENAI_API_KEY"] = api_key
    if base_url:
        os.environ["OPENAI_BASE_URL"] = base_url

    st.divider()
    st.subheader(tem("sidebar.repository"))

    registry = get_registry()
    repo_names = registry.names()

    if repo_names:
        selected_name = st.selectbox(
            tem("sidebar.active_repo"),
            options=repo_names,
            key="active_repo_name",
        )
        entry = registry.get(selected_name)
        repo_path = entry.local_path if entry else "."
        if entry:
            branch = entry.current_branch()
            staged = "🟡 staged" if entry.has_staged_changes() else ""
            unstaged = "🔴 unstaged" if entry.has_unstaged_changes() else ""
            status_parts = [s for s in [staged, unstaged] if s]
            status_str = "  ".join(status_parts) if status_parts else "✅ clean"
            st.caption(f"Branch: `{branch}`  |  {status_str}")
            if entry.remote_url:
                st.caption(f"Remote: {entry.remote_url}")
    else:
        repo_path = st.text_input("Repo path (no repos registered yet)", value=".")

    if st.button(tem("sidebar.git_add"), use_container_width=True):
        subprocess.run(["git", "add", "."], cwd=repo_path, capture_output=True)
        st.toast(tem("sidebar.staged_all"))

    # Quick-add current path to registry
    with st.expander(tem("sidebar.add_remove_repo")):
        new_path = st.text_input(tem("sidebar.local_path"), key="reg_path")
        new_name = st.text_input(tem("sidebar.display_name"), key="reg_name")
        if st.button(tem("sidebar.add_registry"), use_container_width=True):
            if new_path.strip():
                auto = RepoRegistry.detect_from_path(new_path.strip())
                name = new_name.strip() or auto.name
                registry.add(name=name, local_path=new_path.strip(),
                              remote_url=auto.remote_url)
                st.toast(f"Added: {name}")
                st.rerun()
            else:
                st.warning(tem("sidebar.enter_path"))
        if repo_names:
            del_name = st.selectbox(tem("sidebar.remove_repo"), options=["—"] + repo_names, key="reg_del")
            if st.button(tem("sidebar.remove"), use_container_width=True):
                if del_name != "—":
                    registry.remove(del_name)
                    st.toast(f"Removed: {del_name}")
                    st.rerun()

    st.divider()
    top_k = st.slider(tem("sidebar.candidates"), 1, 5, 3)

    # ── Git Hook Management ───────────────────────────────────────────────────
    st.divider()
    with st.expander(tem("sidebar.hook_mgmt"), expanded=False):
        st.caption(tem("sidebar.hook_caption"))
        from mycore.hook_manager import HookManager, HookStatus

        _hmgr = HookManager(repo_path=repo_path)

        for _hname, _hdesc in [
            ("commit-msg", "Validate commit message format (blocks bad messages)"),
            ("pre-commit", "Warn when staged diff is very large (>6000 tokens)"),
        ]:
            _hst = _hmgr.status(_hname)
            _col1, _col2 = st.columns([2, 1])
            with _col1:
                if _hst.installed:
                    st.success(f"✅ **{_hname}**")
                else:
                    st.warning(f"⬜ **{_hname}**")
                st.caption(_hdesc)
            with _col2:
                if _hst.installed:
                    if st.button("Remove", key=f"hook_rm_{_hname}",
                                 use_container_width=True):
                        _r = _hmgr.remove(_hname)
                        st.toast(_r.message)
                        st.rerun()
                else:
                    if st.button("Install", key=f"hook_inst_{_hname}",
                                 use_container_width=True, type="primary"):
                        _r = _hmgr.install(_hname)
                        if _r.installed:
                            st.toast(f"✅ {_hname} hook installed.")
                            st.rerun()
                        else:
                            # Foreign hook conflict — offer force install
                            st.session_state[f"hook_conflict_{_hname}"] = _r.message

            # Foreign hook conflict warning + force option
            _conflict_key = f"hook_conflict_{_hname}"
            if st.session_state.get(_conflict_key):
                st.error(st.session_state[_conflict_key])
                if st.button(f"Force install (backup existing)", 
                             key=f"hook_force_{_hname}", use_container_width=True):
                    _r2 = _hmgr.install_force(_hname)
                    st.toast(_r2.message)
                    st.session_state.pop(_conflict_key, None)
                    st.rerun()

# ── Title ─────────────────────────────────────────────────────────────────────
st.title("🔀 Git Workflow Assistant")
st.caption("Commit generation · Code review · Changelog — powered by LLM" if get_lang()=="en" else "提交生成 · 代码审查 · 变更日志 — LLM 驱动")

tab_gen, tab_review, tab_changelog, tab_pr, tab_stats, tab_multi, tab_revert, tab_template, tab_split, tab_cluster = st.tabs([
    tem("tab.generate"), tem("tab.review"), tem("tab.changelog"), tem("tab.pr"),
    tem("tab.stats"), tem("tab.multi"), tem("tab.revert"), tem("tab.template"),
    tem("tab.split"), tem("tab.cluster"),
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Generate Commit
# ══════════════════════════════════════════════════════════════════════════════

# ── Generate history helpers ──────────────────────────────────────────────────
import json as _json_gh
import datetime as _dt_gh
from pathlib import Path as _Path_gh

def _append_gen_history(repo_path: str, message: str, hint: str,
                         files: list, action: str) -> None:
    """Append a successful commit to .git/gcmg_gen_history.json."""
    try:
        hp = _Path_gh(repo_path) / ".git" / "gcmg_gen_history.json"
        hist = _json_gh.loads(hp.read_text(encoding="utf-8")) if hp.exists() else []
        hist.append({
            "time":    _dt_gh.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "action":  action,           # "commit" or "commit+push"
            "message": message,
            "hint":    hint,
            "files":   files,
        })
        hist = hist[-30:]                # keep last 30 entries
        hp.write_text(_json_gh.dumps(hist, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    except Exception:
        pass

def _load_gen_history(repo_path: str) -> list:
    try:
        hp = _Path_gh(repo_path) / ".git" / "gcmg_gen_history.json"
        return _json_gh.loads(hp.read_text(encoding="utf-8")) if hp.exists() else []
    except Exception:
        return []

with tab_gen:
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.subheader(tem("gen.diff_input"))
        input_mode = st.radio(tem("gen.source"), [tem("gen.from_repo"), tem("gen.paste")], horizontal=True)

        if input_mode == tem("gen.from_repo"):
            if st.button(tem("gen.load_diff"), use_container_width=True, key="load_gen"):
                try:
                    ctx = GitDiffParser(repo_path).parse()
                    st.session_state["gen_ctx"] = ctx
                except Exception as e:
                    st.error(str(e))
            if "gen_ctx" in st.session_state:
                ctx = st.session_state["gen_ctx"]
                ratio_info = (f" · compressed **{ctx.compression_ratio:.0%}** · ~{ctx.token_estimate} tokens"
                              if ctx.compression_ratio > 0 else f" · ~{ctx.token_estimate} tokens")
                st.success(f"Branch: `{ctx.branch}` · {ctx.stats or 'no stats'}{ratio_info}")

                # ── Diff size warning ─────────────────────────────────────────
                tokens = ctx.token_estimate
                if tokens > 6000:
                    st.error(
                        f"⚠️ **Diff is very large (~{tokens} tokens).** "
                        "LLM context may be exceeded and quality will degrade. "
                        "**Strongly recommend splitting into smaller commits.**"
                    )
                    with st.expander("How to split this commit"):
                        split_tips = [
                            "**Option A: Split by file**",
                            "```",
                            "git reset HEAD        # unstage all",
                            "git add path/to/file1.py",
                            "git commit -m 'feat(module): add feature X'",
                            "git add path/to/file2.py",
                            "git commit -m 'refactor: clean up utils'",
                            "```",
                            "",
                            "**Option B: Split by hunk (interactive)**",
                            "```",
                            "git add -p   # interactively stage hunks",
                            "```",
                            "",
                            "**Best practice:** Each commit should represent one logical change.",
                            "If your diff touches unrelated files or features, split it.",
                        ]
                        st.markdown("\n".join(split_tips))
                elif tokens > 3000:
                    st.warning(
                        f"🟡 **Diff is moderately large (~{tokens} tokens).** "
                        "Consider whether this can be split into smaller commits."
                    )

                # File-tree folded diff preview
                if ctx.files_changed:
                    import re as _re
                    blocks = _re.split(r'(?=^diff --git )', ctx.raw_diff, flags=_re.MULTILINE)
                    file_map = {}
                    for blk in blocks:
                        blk = blk.strip()
                        if not blk:
                            continue
                        # Match: diff --git a/path/to/file.py b/path/to/file.py
                        m = _re.match(r'diff --git a/\S+ b/(\S+)', blk)
                        if not m:
                            continue
                        fname = m.group(1)
                        file_map[fname] = blk
                    if file_map:
                        for fname, blk in file_map.items():
                            with st.expander(f"📄 `{fname}`", expanded=False):
                                st.code(blk[:1500] + ("..." if len(blk) > 1500 else ""), language="diff")
                    else:
                        st.code(ctx.raw_diff[:3000] + ("..." if len(ctx.raw_diff) > 3000 else ""), language="diff")
                else:
                    st.code(ctx.raw_diff[:3000] + ("..." if len(ctx.raw_diff) > 3000 else ""), language="diff")
        else:
            pasted = st.text_area(tem("common.paste_diff"), height=280, placeholder=tem("gen.paste_placeholder"))
            if pasted.strip():
                st.session_state["gen_ctx"] = GitDiffParser().parse_from_string(pasted)

    with col_right:
        st.subheader(tem("gen.generated"))
        if "gen_ctx" not in st.session_state:
            st.info(tem("gen.load_first"))
        else:
            ctx = st.session_state["gen_ctx"]
            if ctx.is_empty:
                st.warning(tem("gen.empty_diff"))
            else:
                # ── Developer intent input ─────────────────────────────────────
                user_hint = st.text_area(
                    tem("gen.intent_expander"),
                    height=80,
                    key="gen_hint",
                    placeholder=(
                        "e.g. Optimised login endpoint performance, "
                        "also fixed a null-pointer edge case in token expiry."
                    ),
                )

                # ── Mode selector + Language ───────────────────────────────────
                mode_col, lang_col = st.columns([1, 1])
                with mode_col:
                    use_agent = st.toggle(
                        "🤖 Agent 模式 / Agent Mode",
                        value=st.session_state.get("gen_use_agent", False),
                        key="gen_use_agent",
                        help=(
                            "Agent 模式：LLM 输出 Thought + Action，"
                            "Validator 自动校验，失败时将错误反馈给 LLM 重试，"
                            "直到生成完全合规的提交信息。\n\n"
                            "Agent Mode: LLM outputs Thought + Action. "
                            "Validator auto-checks; on failure the error is fed back "
                            "to the LLM for self-correction until the message is valid."
                        ),
                    )
                with lang_col:
                    lang_opt = st.radio(
                        tem("gen.lang_label"),
                        ["English", "中文"],
                        horizontal=True,
                        key="gen_lang",
                    )

                if use_agent:
                    agent_retries = st.slider(
                        "最大重试次数 / Max retries", 1, 5, 3, key="gen_agent_retries"
                    )

                # ── Generate button ────────────────────────────────────────────
                if st.button(tem("gen.generate_btn"), type="primary",
                              use_container_width=True, key="btn_gen"):
                    # Reset downstream state
                    for _k in ["chosen", "edited_msg", "candidates",
                                "agent_result", "agent_trace"]:
                        st.session_state.pop(_k, None)

                    _hint = st.session_state.get("gen_hint", "").strip()

                    # Collect template rules
                    _template_rules = ""
                    try:
                        from mycore.template_manager import CommitTemplateManager
                        _tmgr2 = CommitTemplateManager(repo_path)
                        if _tmgr2.exists():
                            _tmpl2 = _tmgr2.load()
                            _template_rules = _tmpl2.to_prompt_hint()
                    except Exception:
                        pass

                    # ── Agent mode ─────────────────────────────────────────────
                    if use_agent:
                        from mycore.agent import CommitAgent
                        _agent = CommitAgent.from_env(
                            model=model, backend=backend,
                            max_retries=agent_retries,
                            raise_on_failure=False,
                        )
                        if lang_opt == "中文":
                            _agent._gen.set_language("zh")
                        _style_ex = load_style_examples(repo_path)

                        with st.spinner("🤖 Agent 运行中 / Agent running..."):
                            try:
                                _ar = _agent.run(
                                    ctx,
                                    user_hint=_hint,
                                    template_rules=_template_rules,
                                    style_examples=_style_ex or None,
                                )
                                st.session_state["agent_result"] = _ar
                                st.session_state["agent_trace"]  = _ar.thought_chain
                                # Pre-populate edit box with agent result
                                st.session_state["chosen"]    = _ar.message
                                st.session_state["edited_msg"] = _ar.message
                            except Exception as _ae:
                                st.error(f"Agent error: {_ae}")

                    # ── Standard mode ──────────────────────────────────────────
                    else:
                        with st.spinner(f"Calling {backend}/{model}..."):
                            try:
                                _gen = CommitMessageGenerator(model=model, backend=backend)
                                _style_ex = load_style_examples(repo_path)
                                if _style_ex:
                                    _gen.set_style_examples(_style_ex)
                                if lang_opt == "中文":
                                    _gen.set_language("zh")
                                if _hint:
                                    _gen.set_user_hint(_hint)
                                if _template_rules:
                                    _gen.set_template_rules(_template_rules)
                                st.session_state["candidates"] = _gen.generate_candidates(ctx, k=top_k)
                            except Exception as _e:
                                st.error(str(_e))

                # ── Agent result display ───────────────────────────────────────
                if use_agent and "agent_result" in st.session_state:
                    _ar = st.session_state["agent_result"]
                    _trace = st.session_state.get("agent_trace", [])

                    # Summary banner
                    if _ar.success:
                        st.success(
                            f"✅ Agent 生成成功 / Agent succeeded · "
                            f"{_ar.attempts} 次调用 / attempt(s)"
                        )
                    else:
                        st.warning(
                            f"⚠️ Agent 已达最大重试次数，返回最佳候选 / "
                            f"Max retries reached, returning best candidate · "
                            f"{_ar.attempts} attempt(s)"
                        )

                    # Reasoning trace expander
                    if _trace:
                        with st.expander(
                            f"🧠 推理链 / Reasoning trace ({len(_trace)} step(s))",
                            expanded=len(_trace) > 1,
                        ):
                            for _step in _trace:
                                _icon = "✅" if _step.validation.valid else "❌"
                                with st.container(border=True):
                                    sc1, sc2 = st.columns([1, 4])
                                    sc1.markdown(f"**Attempt {_step.attempt}** {_icon}")
                                    sc1.caption(f"{_step.duration_ms} ms")
                                    sc2.markdown(f"**Thought:** {_step.thought}")
                                    sc2.code(_step.action, language=None)
                                    if not _step.validation.valid:
                                        _errs = ", ".join(_step.validation.errors)
                                        sc2.error(f"❌ {_errs}")
                                        if _step.validation.suggested_fix:
                                            sc2.caption(
                                                f"Suggested: `{_step.validation.suggested_fix}`"
                                            )

                # ── Standard mode candidates ───────────────────────────────────
                if not use_agent and "candidates" in st.session_state:
                    validator = CommitValidator()
                    st.write(tem("gen.candidates_label"))
                    for i, msg in enumerate(st.session_state["candidates"]):
                        res = validator.validate(msg)
                        badge = "✅" if res.valid else "❌"
                        fix_hint = (
                            f"  \n⚠️ `{res.suggested_fix}`"
                            if not res.valid and res.suggested_fix else ""
                        )
                        with st.container(border=True):
                            st.markdown(f"{badge} `{msg}`{fix_hint}")
                            if st.button(tem("gen.use_this"), key=f"use_{i}"):
                                st.session_state["chosen"] = msg
                                st.session_state["edited_msg"] = (
                                    res.suggested_fix
                                    if not res.valid and res.suggested_fix else msg
                                )
                                st.rerun()

                # ── Edit + live validation (shared by both modes) ──────────────
                if "chosen" in st.session_state:
                    st.divider()
                    st.write(tem("gen.edit_title"))
                    st.caption(tem("gen.edit_caption"))

                    edited = st.text_input(
                        "Commit message",
                        value=st.session_state.get("edited_msg",
                                                    st.session_state["chosen"]),
                        key="edited_msg",
                        label_visibility="collapsed",
                    )

                    # Live validation
                    _lv = CommitValidator()
                    live_res = _lv.validate(edited)
                    if live_res.valid:
                        st.success(tem("gen.valid_msg"))
                    else:
                        _err_msg = ", ".join(live_res.errors) if live_res.errors else "Invalid format"
                        st.error(
                            f"❌ {_err_msg}  \n"
                            f"Suggestion: `{live_res.suggested_fix or '—'}`"
                        )

                    # ── Commit / Push buttons ──────────────────────────────────
                    def _do_git_commit(msg: str, then_push: bool = False) -> bool:
                        """Commit (and optionally push). Returns True on success."""
                        subprocess.run(["git", "add", "."], cwd=repo_path,
                                       capture_output=True)
                        r_c = subprocess.run(
                            ["git", "commit", "-m", msg], cwd=repo_path,
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace",
                        )
                        if r_c.returncode != 0:
                            st.error(f"Commit failed: {r_c.stderr}")
                            return False
                        st.success(tem("gen.committed"))
                        st.code(r_c.stdout)
                        _hint_s = st.session_state.get("gen_hint", "")
                        _files_s = (st.session_state["gen_ctx"].files_changed
                                    if "gen_ctx" in st.session_state else [])
                        if then_push:
                            with st.spinner("Pushing..."):
                                r_p = subprocess.run(
                                    ["git", "push"], cwd=repo_path,
                                    capture_output=True, text=True,
                                    encoding="utf-8", errors="replace",
                                )
                            if r_p.returncode == 0:
                                _append_gen_history(repo_path, msg, _hint_s,
                                                    _files_s, "commit+push")
                                st.success(tem("gen.pushed"))
                                st.code(r_p.stdout or r_p.stderr)
                            else:
                                err = r_p.stderr
                                st.error(f"Push failed: {err}")
                                if "no upstream" in err or "no tracking" in err.lower():
                                    _br = subprocess.run(
                                        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                                        cwd=repo_path, capture_output=True, text=True,
                                    ).stdout.strip()
                                    st.info(
                                        f"Tip: run `git push --set-upstream origin {_br}` once."
                                    )
                                return False
                        else:
                            _append_gen_history(repo_path, msg, _hint_s,
                                                _files_s, "commit")
                        # Clear state after success
                        for _k in ["chosen", "edited_msg", "candidates",
                                    "agent_result", "agent_trace"]:
                            st.session_state.pop(_k, None)
                        return True

                    # ── Agent mode: show auto-push option after valid result ────
                    if use_agent and "agent_result" in st.session_state:
                        _ar = st.session_state["agent_result"]
                        if _ar.success and live_res.valid:
                            st.info(
                                "🤖 Agent 已生成合规提交信息。选择操作：\n\n"
                                "Agent produced a valid message. Choose an action:"
                            )
                            ag1, ag2, ag3 = st.columns(3)
                            with ag1:
                                if st.button("✅ git commit",
                                             type="primary",
                                             use_container_width=True,
                                             key="agent_commit"):
                                    _do_git_commit(edited, then_push=False)
                                    st.rerun()
                            with ag2:
                                if st.button("🚀 commit + push",
                                             type="primary",
                                             use_container_width=True,
                                             key="agent_commit_push"):
                                    _do_git_commit(edited, then_push=True)
                                    st.rerun()
                            with ag3:
                                if st.button("✏️ 继续编辑 / Keep editing",
                                             use_container_width=True,
                                             key="agent_keep_edit"):
                                    st.toast("继续编辑中 / Editing...")
                        else:
                            # Agent failed or message was manually edited to invalid
                            bc1, bc2 = st.columns(2)
                            with bc1:
                                if st.button(tem("gen.commit_btn"),
                                             type="primary",
                                             use_container_width=True,
                                             key="agent_force_commit"):
                                    if not live_res.valid:
                                        st.warning(
                                            "⚠️ 消息不符合规范，确定提交？/ "
                                            "Message is not valid, commit anyway?"
                                        )
                                    else:
                                        _do_git_commit(edited, then_push=False)
                                        st.rerun()
                            with bc2:
                                if st.button(tem("gen.commit_push_btn"),
                                             type="primary",
                                             use_container_width=True,
                                             key="agent_force_push"):
                                    if live_res.valid:
                                        _do_git_commit(edited, then_push=True)
                                        st.rerun()
                                    else:
                                        st.warning("❌ 请先修正格式再推送 / Fix format before pushing.")

                    # ── Standard mode buttons ──────────────────────────────────
                    else:
                        col_a, col_b, col_c = st.columns(3)
                        with col_b:
                            if st.button(tem("gen.commit_btn"), type="primary",
                                         use_container_width=True,
                                         key="std_commit"):
                                if not live_res.valid:
                                    st.warning(
                                        "⚠️ Message does not meet Conventional Commits. "
                                        "Commit anyway?"
                                    )
                                    if st.button("Yes, commit anyway", key="force_commit"):
                                        _do_git_commit(edited, then_push=False)
                                        st.rerun()
                                else:
                                    _do_git_commit(edited, then_push=False)
                                    st.rerun()
                        with col_c:
                            if st.button(tem("gen.commit_push_btn"), type="primary",
                                         use_container_width=True,
                                         key="std_commit_push"):
                                if not live_res.valid:
                                    st.warning("❌ Please fix the message format before pushing.")
                                else:
                                    _do_git_commit(edited, then_push=True)
                                    st.rerun()


# ══════════════════════════════════════════════════════════════════════════════
# Generate History panel (bottom of tab_gen)
# ══════════════════════════════════════════════════════════════════════════════
with tab_gen:
    st.divider()
    with st.expander("📋 Recent commits via this tool", expanded=False):
        _hist = _load_gen_history(repo_path)
        if not _hist:
            st.caption("No history yet — history is recorded after each successful commit.")
        else:
            for _entry in reversed(_hist):
                _action_icon = "🚀" if _entry.get("action") == "commit+push" else "✅"
                with st.container(border=True):
                    hc1, hc2 = st.columns([3, 1])
                    hc1.markdown(f"{_action_icon} `{_entry.get('message', '')}`")
                    hc2.caption(_entry.get("time", ""))
                    if _entry.get("hint"):
                        st.caption(f"💬 Intent: {_entry['hint']}")
                    if _entry.get("files"):
                        st.caption("Files: " + ", ".join(f"`{f}`" for f in _entry["files"][:5])
                                   + (" …" if len(_entry["files"]) > 5 else ""))

# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Code Review
# ══════════════════════════════════════════════════════════════════════════════
with tab_review:
    st.subheader(tem("rev.title"))
    st.caption(tem("rev.caption"))

    col_l, col_r = st.columns([1, 1], gap="large")

    with col_l:
        st.write("**Diff Input**")
        rev_mode = st.radio(tem("gen.source"), [tem("gen.from_repo"), tem("gen.paste")],
                            horizontal=True, key="rev_mode")
        if rev_mode == tem("gen.from_repo"):
            if st.button("Load diff", use_container_width=True, key="load_rev"):
                try:
                    st.session_state["rev_ctx"] = GitDiffParser(repo_path).parse()
                except Exception as e:
                    st.error(str(e))
            if "rev_ctx" in st.session_state:
                ctx = st.session_state["rev_ctx"]
                ratio_info = (f" · compressed **{ctx.compression_ratio:.0%}** · ~{ctx.token_estimate} tokens"
                              if ctx.compression_ratio > 0 else f" · ~{ctx.token_estimate} tokens")
                st.success(f"Branch: `{ctx.branch}` · {ctx.stats or 'no stats'}{ratio_info}")
                st.code(ctx.raw_diff[:2000] + ("..." if len(ctx.raw_diff) > 2000 else ""), language="diff")
        else:
            pasted_rev = st.text_area("Paste diff", height=260, key="rev_paste")
            if pasted_rev.strip():
                st.session_state["rev_ctx"] = GitDiffParser().parse_from_string(pasted_rev)

    with col_r:
        st.write("**Review Result**")
        if "rev_ctx" not in st.session_state:
            st.info(tem("gen.load_first"))
        else:
            ctx = st.session_state["rev_ctx"]
            if st.button("Run Review", type="primary", use_container_width=True):
                with st.spinner("Reviewing with LLM..."):
                    try:
                        result = CodeReviewer(model=model, backend=backend).review(ctx)
                        st.session_state["review_result"] = result
                    except Exception as e:
                        st.error(str(e))

            if "review_result" in st.session_state:
                res = st.session_state["review_result"]

                col_s1, col_s2, col_s3 = st.columns(3)
                col_s1.markdown(f"**Score**\n\n`{res.score}/100`")
                col_s2.markdown(f"**Status**\n\n{'✅ APPROVED' if res.approved else '❌ NEEDS WORK'}")
                col_s3.markdown(f"**Issues**\n\n`{len(res.issues)}`")
                st.progress(res.score / 100)
                st.info(res.summary)

                # Save review history
                import json as _json, datetime as _dt
                history_path = (
                    None if repo_path == "."
                    else __import__("pathlib").Path(repo_path) / ".git" / "gcmg_reviews.json"
                )
                if history_path:
                    try:
                        hist = _json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
                        entry = {
                            "time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "score": res.score,
                            "approved": res.approved,
                            "issues": [{"sev": i.severity, "cat": i.category,
                                        "file": i.file, "desc": i.description}
                                       for i in res.issues],
                        }
                        # Only append if this is a new result (not already saved)
                        if not hist or hist[-1].get("time") != entry["time"]:
                            hist.append(entry)
                            hist = hist[-20:]  # keep last 20
                            history_path.write_text(_json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
                    except Exception:
                        pass

                if res.issues:
                    st.divider()

                    # ── Filters ───────────────────────────────────────────────
                    fa, fb = st.columns(2)
                    with fa:
                        sev_filter = st.multiselect(
                            "Filter by severity",
                            ["error", "warning", "info"],
                            default=["error", "warning", "info"],
                            key="rev_sev_filter",
                        )
                    with fb:
                        all_cats = sorted({i.category for i in res.issues})
                        cat_filter = st.multiselect(
                            "Filter by category",
                            all_cats, default=all_cats,
                            key="rev_cat_filter",
                        )

                    filtered = [i for i in res.issues
                                if i.severity in sev_filter and i.category in cat_filter]

                    view_mode = st.radio("Group by", ["Severity", "File"],
                                         horizontal=True, key="rev_view")

                    if view_mode == "Severity":
                        for sev, label, icon in [("error","Errors","🔴"),
                                                  ("warning","Warnings","🟡"),
                                                  ("info","Info","🔵")]:
                            group = [i for i in filtered if i.severity == sev]
                            if not group:
                                continue
                            st.write(f"{icon} **{label}** ({len(group)})")
                            for issue in group:
                                with st.expander(f"`{issue.file}` [{issue.category}] — {issue.description[:55]}"):
                                    st.write(f"**Description:** {issue.description}")
                                    if issue.suggestion:
                                        st.success(f"Suggestion: {issue.suggestion}")
                    else:
                        files = sorted({i.file for i in filtered})
                        for fname in files:
                            file_issues = [i for i in filtered if i.file == fname]
                            has_err = any(i.severity == "error" for i in file_issues)
                            icon = "🔴" if has_err else "🟡"
                            with st.expander(f"{icon} `{fname}` — {len(file_issues)} issue(s)"):
                                for issue in file_issues:
                                    sev_icon = {"error":"🔴","warning":"🟡","info":"🔵"}.get(issue.severity,"")
                                    st.markdown(f"{sev_icon} **[{issue.category}]** {issue.description}")
                                    if issue.suggestion:
                                        st.success(f"Suggestion: {issue.suggestion}")
                else:
                    st.success("No issues found. Code looks good!")

                # ── Export Markdown ───────────────────────────────────────────
                st.divider()
                if st.button("📄 Export Review as Markdown", use_container_width=True, key="rev_export"):
                    _sev_icon = {"error": "🔴", "warning": "🟡", "info": "🔵"}
                    _lines = [
                        f"## Code Review Report",
                        f"",
                        f"| Item | Value |",
                        f"|------|-------|",
                        f"| Score | **{res.score}/100** |",
                        f"| Status | {'✅ APPROVED' if res.approved else '❌ NEEDS WORK'} |",
                        f"| Issues | {len(res.issues)} |",
                        f"",
                        f"### Summary",
                        f"",
                        f"{res.summary}",
                        f"",
                    ]
                    if res.issues:
                        _lines += ["### Issues", ""]
                        for _iss in res.issues:
                            _ico = _sev_icon.get(_iss.severity, "")
                            _lines.append(f"#### {_ico} `{_iss.file}` [{_iss.category}] — {_iss.severity.upper()}")
                            _lines.append(f"")
                            _lines.append(f"**{_iss.description}**")
                            if _iss.suggestion:
                                _lines.append(f"")
                                _lines.append(f"> 💡 **Suggestion:** {_iss.suggestion}")
                            _lines.append(f"")
                    _md = "\n".join(_lines)
                    st.session_state["rev_md_export"] = _md

                if "rev_md_export" in st.session_state:
                    st.text_area(
                        "Markdown (copy and paste into GitHub/GitLab PR comment)",
                        value=st.session_state["rev_md_export"],
                        height=280,
                        key="rev_md_area",
                    )
                    st.download_button(
                        label="⬇️ Download as .md file",
                        data=st.session_state["rev_md_export"],
                        file_name="code_review.md",
                        mime="text/markdown",
                        use_container_width=True,
                        key="rev_dl",
                    )

                # ── Review History ────────────────────────────────────────────
                if history_path and history_path.exists():
                    with st.expander("Review History", expanded=False):
                        try:
                            hist = _json.loads(history_path.read_text(encoding="utf-8"))
                            if hist:
                                import pandas as _pd
                                rows = [{"Time": h["time"], "Score": h["score"],
                                         "Status": "APPROVED" if h["approved"] else "NEEDS WORK",
                                         "Issues": len(h["issues"])} for h in hist]
                                st.dataframe(_pd.DataFrame(rows), use_container_width=True, hide_index=True)
                        except Exception:
                            pass


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Changelog
# ══════════════════════════════════════════════════════════════════════════════
with tab_changelog:
    st.subheader("Changelog Generator")
    st.caption("Generate structured CHANGELOG.md from your git commit history.")

    col_opt, col_out = st.columns([1, 2], gap="large")

    with col_opt:
        cl_version = st.text_input("Version", value="Unreleased", key="cl_version")
        cl_since = st.text_input("Since tag/ref (optional)", placeholder="v1.0.0", key="cl_since")
        cl_until = st.text_input("Until tag/ref (optional)", placeholder="HEAD", key="cl_until")
        cl_max = st.number_input("Max commits", min_value=10, max_value=500, value=100, key="cl_max")

        cl_auto_tag = st.checkbox("Also create git tag after saving", key="cl_tag")
        cl_json_export = st.checkbox("Also export JSON", key="cl_json")

        col_b1, col_b2 = st.columns(2)
        run_preview = col_b1.button("Preview", use_container_width=True, key="cl_preview")
        run_save = col_b2.button("Save CHANGELOG.md", type="primary", use_container_width=True, key="cl_save")

        if run_preview or run_save:
            with st.spinner("Reading git history..."):
                try:
                    gen = ChangelogGenerator(repo_path)
                    result = gen.generate(
                        version=cl_version,
                        since=cl_since or None,
                        until=cl_until or None,
                        max_commits=int(cl_max),
                    )
                    st.session_state["cl_result"] = result
                    if run_save:
                        path = gen.save(result)
                        st.success(f"Saved to `{path}`")
                        # Auto tag
                        if cl_auto_tag and cl_version.strip() not in ("Unreleased", ""):
                            import subprocess as _sp, json as _json
                            tr = _sp.run(["git", "tag", cl_version],
                                         cwd=repo_path, capture_output=True,
                                         text=True, encoding="utf-8")
                            if tr.returncode == 0:
                                st.success(f"Tagged `{cl_version}` successfully.")
                            else:
                                st.warning(f"Tag failed: {tr.stderr.strip()}")
                        # JSON export
                        if cl_json_export:
                            import json as _json
                            from pathlib import Path as _Path
                            json_data = {
                                "version": result.version,
                                "date": result.date,
                                "breaking_changes": [
                                    {"hash": e.commit_hash, "subject": e.subject}
                                    for e in result.breaking_changes
                                ],
                                "sections": {
                                    t: [{"hash": e.commit_hash, "scope": e.scope,
                                         "subject": e.subject, "breaking": e.breaking}
                                        for e in entries]
                                    for t, entries in result.sections.items()
                                },
                            }
                            json_path = _Path(repo_path) / "CHANGELOG.json"
                            json_path.write_text(
                                _json.dumps(json_data, ensure_ascii=False, indent=2),
                                encoding="utf-8")
                            st.success(f"JSON exported to `{json_path}`")
                            st.session_state["cl_json_data"] = json_data
                except Exception as e:
                    st.error(str(e))

    with col_out:
        if "cl_result" in st.session_state:
            res = st.session_state["cl_result"]
            total = sum(len(v) for v in res.sections.values())

            # Stats row
            c1, c2, c3, c4 = st.columns(4)
            c1.markdown(f"**Version**\n\n`{res.version}`")
            c2.markdown(f"**Date**\n\n`{res.date}`")
            c3.markdown(f"**Commits**\n\n`{total}`")
            c4.markdown(f"**Breaking**\n\n`{len(res.breaking_changes)}`")

            st.divider()

            # Section breakdown
            if res.sections:
                st.write("**Section Breakdown**")
                for type_key, label in [
                    (k, SECTION_LABELS.get(k, k)) for k in res.sections
                ]:
                    entries = res.sections[type_key]
                    with st.expander(f"**{label}** ({len(entries)})"):
                        for e in entries:
                            scope_str = f"**{e.scope}**: " if e.scope else ""
                            breaking_str = " ⚠️ BREAKING" if e.breaking else ""
                            st.markdown(f"- {scope_str}{e.subject}{breaking_str} `[{e.commit_hash}]`")

            st.divider()
            st.write("**Markdown Preview**")
            st.code(res.markdown, language="markdown")
        else:
            st.info("Configure options and click Preview or Save.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 — PR Description
# ══════════════════════════════════════════════════════════════════════════════
with tab_pr:
    st.subheader("PR / MR Description Generator")
    st.caption("Summarise a range of commits into a ready-to-paste Pull Request description.")

    col_l, col_r = st.columns([1, 2], gap="large")

    with col_l:
        pr_since = st.text_input("Since (base branch / tag)", placeholder="main  or  v1.0.0", key="pr_since")
        pr_until = st.text_input("Until (head ref)", placeholder="HEAD", key="pr_until")
        pr_max   = st.number_input("Max commits", 1, 200, 30, key="pr_max")

        if st.button("Generate PR Description", type="primary", use_container_width=True):
            with st.spinner("Reading commits and generating..."):
                try:
                    from mycore import PRDescriptionGenerator
                    gen = PRDescriptionGenerator(repo_path=repo_path, model=model, backend=backend)
                    result = gen.generate(
                        since=pr_since or None,
                        until=pr_until or None,
                        max_commits=int(pr_max),
                    )
                    st.session_state["pr_result"] = result
                except Exception as e:
                    st.error(str(e))

    with col_r:
        if "pr_result" in st.session_state:
            res = st.session_state["pr_result"]

            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**Commits**\n\n`{res.commit_count}`")
            c2.markdown(f"**Breaking**\n\n{'⚠️ YES' if res.breaking else '`No`'}")
            c3.markdown(f"**Areas**\n\n`{len(res.affected_areas)}`")

            st.divider()
            st.write(f"**Title:** {res.title}")
            st.write(f"**Summary:** {res.summary}")

            if res.changes:
                st.write("**Changes:**")
                for c in res.changes:
                    st.markdown(f"- {c}")

            if res.affected_areas:
                st.write("**Affected areas:** " + ", ".join(f"`{a}`" for a in res.affected_areas))

            if res.test_suggestions:
                st.write("**Testing checklist:**")
                for t in res.test_suggestions:
                    st.markdown(f"- [ ] {t}")

            st.divider()
            st.write("**Full Markdown (copy to GitHub/GitLab):**")
            st.code(res.body, language="markdown")
        else:
            st.info("Configure the commit range on the left and click Generate.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 — Stats
# ══════════════════════════════════════════════════════════════════════════════
with tab_stats:
    st.subheader("Repository Statistics")
    st.caption("Commit type distribution and most frequently changed files.")

    col_opt, col_main = st.columns([1, 3], gap="large")

    with col_opt:
        stats_max = st.number_input("Max commits to analyse", 50, 2000, 500, key="stats_max")
        if st.button("Analyse", type="primary", use_container_width=True):
            with st.spinner("Analysing git history..."):
                try:
                    from mycore import RepoStats
                    result = RepoStats(repo_path=repo_path).analyse(max_commits=int(stats_max))
                    st.session_state["stats_result"] = result
                except Exception as e:
                    st.error(str(e))

    with col_main:
        if "stats_result" not in st.session_state:
            st.info("Click Analyse to load statistics.")
        else:
            res = st.session_state["stats_result"]

            # ── Overview metrics ──────────────────────────────────────────────
            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**Total Commits**\n\n`{res.total_commits}`")
            c2.markdown(f"**Contributors**\n\n`{len(res.authors)}`")
            c3.markdown(f"**Date Range**\n\n`{res.date_range[0]}` ~ `{res.date_range[1]}`")

            st.divider()

            # ── Commit type distribution ──────────────────────────────────────
            st.write("**Commit Type Distribution**")

            try:
                import pandas as pd
                import altair as alt

                type_df = pd.DataFrame(
                    list(res.type_distribution.items()),
                    columns=["Type", "Count"]
                ).sort_values("Count", ascending=False)
                type_df["Percentage"] = (type_df["Count"] / res.total_commits * 100).round(1)

                chart = alt.Chart(type_df).mark_bar().encode(
                    x=alt.X("Count:Q", title="Number of Commits"),
                    y=alt.Y("Type:N", sort="-x", title=""),
                    color=alt.Color("Type:N", legend=None),
                    tooltip=["Type", "Count", "Percentage"],
                ).properties(height=max(180, len(type_df) * 28))
                st.altair_chart(chart, use_container_width=True)

            except ImportError:
                # Fallback: plain table
                total = res.total_commits or 1
                rows = []
                for t, cnt in res.type_distribution.items():
                    bar = "#" * int(cnt / total * 30)
                    rows.append({"Type": t, "Count": cnt,
                                 "Bar": bar, "%": f"{cnt/total*100:.1f}%"})
                import pandas as pd
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            st.divider()

            # ── Top changed files ─────────────────────────────────────────────
            st.write("**Top 10 Most Changed Files**")

            if res.top_files:
                try:
                    import pandas as pd
                    import altair as alt

                    file_df = pd.DataFrame(res.top_files, columns=["File", "Changes"])

                    chart2 = alt.Chart(file_df).mark_bar(color="#f4a261").encode(
                        x=alt.X("Changes:Q", title="Number of Changes"),
                        y=alt.Y("File:N", sort="-x", title=""),
                        tooltip=["File", "Changes"],
                    ).properties(height=max(200, len(file_df) * 28))
                    st.altair_chart(chart2, use_container_width=True)

                except ImportError:
                    import pandas as pd
                    file_df = pd.DataFrame(res.top_files, columns=["File", "Changes"])
                    st.dataframe(file_df, use_container_width=True, hide_index=True)

            st.divider()

            # ── Contributor drill-down ────────────────────────────────────────
            st.write("**Contributor Details**")
            if res.authors:
                import subprocess as _sp, re as _re
                from collections import Counter as _Counter
                selected_author = st.selectbox(
                    "Select contributor",
                    options=list(res.authors.keys()),
                    key="stats_author",
                )
                if selected_author:
                    # Fetch this author's commits
                    out = _sp.run(
                        ["git", "log", f"--max-count={stats_max}",
                         f"--author={selected_author}",
                         "--pretty=format:%s|||%ad", "--date=format:%Y-%m"],
                        cwd=repo_path, capture_output=True,
                        text=True, encoding="utf-8", errors="replace",
                    ).stdout.strip()

                    author_type_counter = _Counter()
                    month_counter = _Counter()
                    for line in out.splitlines():
                        if "|||" not in line:
                            continue
                        subj, month = line.split("|||", 1)
                        m = _re.match(r"^(\w+)[\(:]", subj.strip())
                        author_type_counter[m.group(1).lower() if m else "other"] += 1
                        month_counter[month] += 1

                    ca, cb = st.columns(2)
                    with ca:
                        st.write(f"**{selected_author}** — {res.authors[selected_author]} commits")
                        try:
                            import pandas as pd, altair as alt
                            type_df = pd.DataFrame(
                                list(author_type_counter.most_common()),
                                columns=["Type", "Count"]
                            )
                            st.altair_chart(
                                alt.Chart(type_df).mark_bar().encode(
                                    x=alt.X("Count:Q"),
                                    y=alt.Y("Type:N", sort="-x"),
                                    color=alt.Color("Type:N", legend=None),
                                    tooltip=["Type", "Count"],
                                ).properties(height=max(150, len(type_df)*25)),
                                use_container_width=True,
                            )
                        except ImportError:
                            for t, c in author_type_counter.most_common():
                                st.caption(f"`{t}`: {c}")

                    with cb:
                        st.write("**Monthly Activity**")
                        try:
                            import pandas as pd, altair as alt
                            month_df = pd.DataFrame(
                                sorted(month_counter.items()),
                                columns=["Month", "Commits"]
                            )
                            st.altair_chart(
                                alt.Chart(month_df).mark_line(point=True).encode(
                                    x=alt.X("Month:T", axis=alt.Axis(format="%Y-%m", labelAngle=-30)),
                                    y=alt.Y("Commits:Q"),
                                    tooltip=["Month", "Commits"],
                                ).properties(height=180),
                                use_container_width=True,
                            )
                        except ImportError:
                            for mo, c in sorted(month_counter.items()):
                                st.caption(f"`{mo}`: {c}")

            st.divider()

            # ── Commit Health Report ──────────────────────────────────────────
            st.write("**Commit Health Report**")
            st.caption("Rule-based analysis of commit habits and project health.")

            import subprocess as _sp2, re as _re2
            from collections import Counter as _Counter2
            from datetime import datetime as _dt2

            # Fetch raw commit data for health analysis
            health_out = _sp2.run(
                ["git", "log", f"--max-count={int(stats_max)}",
                 "--pretty=format:%s|||%ad|||%H", "--date=format:%Y-%m-%d"],
                cwd=repo_path, capture_output=True,
                text=True, encoding="utf-8", errors="replace",
            ).stdout.strip()

            health_rows = [l.split("|||") for l in health_out.splitlines() if l.count("|||") == 2]

            if len(health_rows) < 3:
                st.info("Not enough commits for health analysis (need at least 3).")
            else:
                subjects   = [r[0] for r in health_rows]
                dates_str  = [r[1] for r in health_rows]
                hashes     = [r[2] for r in health_rows]

                # ── Metric 1: Fix ratio ───────────────────────────────────────
                type_counter = _Counter2()
                for s in subjects:
                    m = _re2.match(r'^(\w+)[\(:]', s.strip())
                    type_counter[m.group(1).lower() if m else 'other'] += 1

                total = len(subjects)
                fix_count  = type_counter.get('fix', 0)
                feat_count = type_counter.get('feat', 0)
                fix_ratio  = fix_count / total if total else 0

                # ── Metric 2: Avg commit size (files changed per commit) ──────
                size_out = _sp2.run(
                    ["git", "log", f"--max-count={min(int(stats_max), 100)}",
                     "--pretty=format:COMMIT", "--name-only"],
                    cwd=repo_path, capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                ).stdout.strip()

                commit_sizes = []
                current = 0
                for line in size_out.splitlines():
                    if line == "COMMIT":
                        if current > 0:
                            commit_sizes.append(current)
                        current = 0
                    elif line.strip():
                        current += 1
                if current > 0:
                    commit_sizes.append(current)

                avg_size   = sum(commit_sizes) / len(commit_sizes) if commit_sizes else 0
                large_commits = sum(1 for s in commit_sizes if s > 10)

                # ── Metric 3: Commit frequency regularity ────────────────────
                dates = []
                for d in dates_str:
                    try:
                        dates.append(_dt2.strptime(d, "%Y-%m-%d"))
                    except Exception:
                        pass

                if len(dates) >= 2:
                    dates_sorted = sorted(dates)
                    gaps = [(dates_sorted[i+1] - dates_sorted[i]).days
                            for i in range(len(dates_sorted)-1)]
                    avg_gap  = sum(gaps) / len(gaps)
                    max_gap  = max(gaps)
                    long_gaps = sum(1 for g in gaps if g > 14)
                else:
                    avg_gap = max_gap = long_gaps = 0

                # ── Metric 4: Message quality ─────────────────────────────────
                from mycore import CommitValidator as _CV
                _v = _CV()
                valid_msgs   = sum(1 for s in subjects if _v.validate(s).valid)
                valid_ratio  = valid_msgs / total if total else 0

                # ── Scoring ───────────────────────────────────────────────────
                # Each metric contributes 25 points
                score_fix    = 25 if fix_ratio < 0.3 else (15 if fix_ratio < 0.5 else 5)
                score_size   = 25 if avg_size <= 5 else (15 if avg_size <= 10 else 5)
                score_freq   = 25 if long_gaps == 0 else (15 if long_gaps <= 2 else 5)
                score_msg    = round(valid_ratio * 25)
                total_score  = score_fix + score_size + score_freq + score_msg

                grade = ("🟢 Excellent" if total_score >= 85
                         else "🟡 Good" if total_score >= 65
                         else "🟠 Needs Improvement" if total_score >= 45
                         else "🔴 Poor")

                # ── Display ───────────────────────────────────────────────────
                hc1, hc2 = st.columns([1, 2])

                with hc1:
                    st.markdown(f"### Overall: {grade}")
                    st.markdown(f"**Score: {total_score} / 100**")
                    st.progress(total_score / 100)
                    st.caption(f"Based on {total} commits analysed")

                with hc2:
                    try:
                        import pandas as _pd3, altair as _alt3
                        metric_df = _pd3.DataFrame([
                            {"Metric": "Fix Ratio",     "Score": score_fix,  "Max": 25},
                            {"Metric": "Commit Size",   "Score": score_size, "Max": 25},
                            {"Metric": "Frequency",     "Score": score_freq, "Max": 25},
                            {"Metric": "Msg Quality",   "Score": score_msg,  "Max": 25},
                        ])
                        # Add color tier column for Altair v6 compatibility
                        metric_df["Color"] = metric_df["Score"].apply(
                            lambda s: "#2e7d32" if s >= 20 else ("#f9a825" if s >= 12 else "#c62828")
                        )
                        bar = _alt3.Chart(metric_df).mark_bar(cornerRadiusTopRight=4,
                                                              cornerRadiusBottomRight=4).encode(
                            x=_alt3.X("Score:Q", scale=_alt3.Scale(domain=[0,25])),
                            y=_alt3.Y("Metric:N", sort=None),
                            color=_alt3.Color("Color:N",
                                scale=_alt3.Scale(domain=["#2e7d32","#f9a825","#c62828"],
                                                  range=["#2e7d32","#f9a825","#c62828"]),
                                legend=None),
                            tooltip=["Metric", "Score", "Max"],
                        ).properties(height=160)
                        st.altair_chart(bar, use_container_width=True)
                    except ImportError:
                        for _, row in metric_df.iterrows():
                            st.caption(f"{row['Metric']}: {row['Score']}/25")

                st.divider()

                # ── Detail cards ──────────────────────────────────────────────
                d1, d2, d3, d4 = st.columns(4)

                with d1:
                    color = "normal" if fix_ratio < 0.3 else ("off" if fix_ratio < 0.5 else "inverse")
                    st.markdown("**Fix Ratio**")
                    st.markdown(f"`{fix_ratio:.0%}` of commits are fixes")
                    if fix_ratio >= 0.5:
                        st.caption("⚠️ High fix ratio suggests recurring bugs. Consider adding tests.")
                    elif fix_ratio >= 0.3:
                        st.caption("🟡 Moderate. Aim for more feat/refactor commits.")
                    else:
                        st.caption("✅ Healthy ratio.")

                with d2:
                    st.markdown("**Avg Commit Size**")
                    st.markdown(f"`{avg_size:.1f}` files/commit")
                    if large_commits:
                        st.caption(f"⚠️ {large_commits} commits touch >10 files. Consider splitting.")
                    elif avg_size > 5:
                        st.caption("🟡 Slightly large. Aim for atomic commits.")
                    else:
                        st.caption("✅ Commits are well-scoped.")

                with d3:
                    st.markdown("**Commit Frequency**")
                    st.markdown(f"`{avg_gap:.1f}` days avg gap")
                    if long_gaps:
                        st.caption(f"⚠️ {long_gaps} gaps >14 days. Try to commit more regularly.")
                    elif avg_gap > 7:
                        st.caption("🟡 Infrequent. Daily or bi-daily commits are healthier.")
                    else:
                        st.caption("✅ Regular commit cadence.")

                with d4:
                    st.markdown("**Message Quality**")
                    st.markdown(f"`{valid_ratio:.0%}` pass Conventional Commits")
                    if valid_ratio < 0.5:
                        st.caption("⚠️ Many messages don't follow the spec. Use this tool more!")
                    elif valid_ratio < 0.8:
                        st.caption("🟡 Room for improvement.")
                    else:
                        st.caption("✅ Great message discipline.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 6 — Multi-Repo Dashboard
# ══════════════════════════════════════════════════════════════════════════════
with tab_multi:
    st.subheader("Multi-Repo Dashboard")
    st.caption("Unified view across all registered repositories.")

    registry_m = get_registry()
    all_repos  = registry_m.all()

    if not all_repos:
        st.info("No repositories registered yet. Use the sidebar ➕ to add repos.")
    else:
        # ── Repo cards (always visible) ───────────────────────────────────────
        card_cols = st.columns(min(len(all_repos), 3))
        for i, repo in enumerate(all_repos):
            with card_cols[i % 3]:
                ok   = repo.exists() and repo.is_git_repo()
                icon = "✅" if ok else "❌"
                with st.container(border=True):
                    st.markdown(f"**{icon} {repo.name}**")
                    if ok:
                        staged   = "🟡" if repo.has_staged_changes()   else ""
                        unstaged = "🔴" if repo.has_unstaged_changes() else ""
                        flags    = " ".join(f for f in [staged, unstaged] if f) or "✨ clean"
                        st.caption(f"Branch `{repo.current_branch()}` · {repo.commit_count()} commits · {flags}")
                    else:
                        st.caption("⚠️ Not a valid git repo")
                    st.caption(f"`{repo.local_path}`")
                    if repo.remote_url:
                        short = repo.remote_url.replace("https://github.com/", "")
                        st.caption(f"[{short}]({repo.remote_url})")

        st.divider()

        # ── Analysis controls ─────────────────────────────────────────────────
        valid_repos = [r for r in all_repos if r.exists() and r.is_git_repo()]
        if not valid_repos:
            st.warning("No valid git repositories found.")
        else:
            ctl_l, ctl_r = st.columns([1, 4])
            with ctl_l:
                multi_max = st.number_input("Max commits / repo", 50, 1000, 200,
                                            key="multi_max")
                run_btn = st.button("Run Analysis", type="primary",
                                    use_container_width=True)

            if run_btn:
                results = {}
                prog = st.progress(0, text="Starting…")
                for idx, repo in enumerate(valid_repos):
                    prog.progress(idx / len(valid_repos),
                                  text=f"Analysing {repo.name}…")
                    try:
                        results[repo.name] = RepoStats(repo.local_path).analyse(int(multi_max))
                    except Exception as e:
                        st.warning(f"{repo.name}: {e}")
                prog.empty()
                st.session_state["multi_results"] = results

            # ── Sub-tabs (only shown after analysis) ──────────────────────────
            if "multi_results" in st.session_state and st.session_state["multi_results"]:
                results = st.session_state["multi_results"]
                import pandas as pd

                sub_overview, sub_commits, sub_heatmap, sub_files, sub_timeline = st.tabs([
                    "Overview", "Commit Count", "Type Heatmap",
                    "Hot Files", "Timeline",
                ])

                # ── Sub-tab 1: Overview table ─────────────────────────────────
                with sub_overview:
                    rows = []
                    for name, r in results.items():
                        top_type = max(r.type_distribution, key=r.type_distribution.get, default="—")
                        rows.append({
                            "Repo":        name,
                            "Commits":     r.total_commits,
                            "Contributors":len(r.authors),
                            "Top type":    top_type,
                            "Since":       r.date_range[0],
                            "Latest":      r.date_range[1],
                        })
                    st.dataframe(pd.DataFrame(rows), use_container_width=True,
                                 hide_index=True)

                # ── Sub-tab 2: Commit count bar ───────────────────────────────
                with sub_commits:
                    commit_df = pd.DataFrame([
                        {"Repo": n, "Commits": r.total_commits,
                         "Contributors": len(r.authors)}
                        for n, r in results.items()
                    ])
                    try:
                        import altair as alt
                        bar = (
                            alt.Chart(commit_df)
                            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                            .encode(
                                x=alt.X("Repo:N", title="", axis=alt.Axis(labelAngle=0)),
                                y=alt.Y("Commits:Q", title="Total commits"),
                                color=alt.Color("Repo:N", legend=None),
                                tooltip=["Repo", "Commits", "Contributors"],
                            )
                        )
                        text = bar.mark_text(dy=-8, fontSize=13).encode(
                            text="Commits:Q"
                        )
                        st.altair_chart((bar + text).properties(height=300),
                                        use_container_width=True)

                        # contributor side-by-side
                        st.write("**Contributors per Repo**")
                        contrib = (
                            alt.Chart(commit_df)
                            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4,
                                      color="#f4a261")
                            .encode(
                                x=alt.X("Repo:N", title="", axis=alt.Axis(labelAngle=0)),
                                y=alt.Y("Contributors:Q"),
                                tooltip=["Repo", "Contributors"],
                            )
                        )
                        st.altair_chart(contrib.properties(height=200),
                                        use_container_width=True)
                    except ImportError:
                        st.dataframe(commit_df, use_container_width=True, hide_index=True)

                # ── Sub-tab 3: Type heatmap ───────────────────────────────────
                with sub_heatmap:
                    all_types = sorted({t for r in results.values()
                                        for t in r.type_distribution})
                    heat_rows = []
                    for name, r in results.items():
                        total = r.total_commits or 1
                        for t in all_types:
                            cnt = r.type_distribution.get(t, 0)
                            heat_rows.append({
                                "Repo": name, "Type": t,
                                "Pct": round(cnt / total * 100, 1),
                                "Count": cnt,
                            })
                    heat_df = pd.DataFrame(heat_rows)

                    try:
                        import altair as alt
                        n_repos = len(results)
                        n_types = len(all_types)
                        cell_h  = max(40, min(80, 300 // n_repos))
                        cell_w_total = max(400, n_types * 60)

                        heatmap = (
                            alt.Chart(heat_df)
                            .mark_rect()
                            .encode(
                                x=alt.X("Type:N", title="Commit Type",
                                        axis=alt.Axis(labelAngle=-30)),
                                y=alt.Y("Repo:N", title="",
                                        axis=alt.Axis(labelLimit=200)),
                                color=alt.Color(
                                    "Pct:Q",
                                    scale=alt.Scale(scheme="blues"),
                                    title="% of commits",
                                ),
                                tooltip=["Repo", "Type",
                                         alt.Tooltip("Count:Q", title="Commits"),
                                         alt.Tooltip("Pct:Q",   title="%")],
                            )
                            .properties(
                                height=max(160, n_repos * cell_h),
                                width=cell_w_total,
                            )
                        )
                        # Overlay text labels
                        text_layer = (
                            alt.Chart(heat_df[heat_df["Count"] > 0])
                            .mark_text(fontSize=11, color="white")
                            .encode(
                                x=alt.X("Type:N"),
                                y=alt.Y("Repo:N"),
                                text=alt.Text("Pct:Q", format=".0f"),
                            )
                        )
                        st.altair_chart((heatmap + text_layer),
                                        use_container_width=True)
                    except ImportError:
                        pivot = heat_df.pivot(index="Repo", columns="Type",
                                              values="Pct").fillna(0)
                        st.dataframe(pivot.style.format("{:.0f}%"),
                                     use_container_width=True)

                # ── Sub-tab 4: Hot files ──────────────────────────────────────
                with sub_files:
                    try:
                        import altair as alt
                        file_rows = []
                        for name, r in results.items():
                            for fpath, cnt in r.top_files[:10]:
                                file_rows.append({
                                    "Repo": name,
                                    "File": fpath.split("/")[-1],
                                    "Full path": fpath,
                                    "Changes": cnt,
                                })
                        file_df = pd.DataFrame(file_rows)
                        chart = (
                            alt.Chart(file_df)
                            .mark_bar(cornerRadiusTopRight=4,
                                      cornerRadiusBottomRight=4)
                            .encode(
                                x=alt.X("Changes:Q", title="Number of changes"),
                                y=alt.Y("File:N", sort="-x", title=""),
                                color=alt.Color("Repo:N", title="Repo"),
                                tooltip=["Repo", "Full path", "Changes"],
                            )
                            .properties(
                                height=max(250, len(file_df) * 22),
                            )
                        )
                        st.altair_chart(chart, use_container_width=True)
                    except ImportError:
                        for name, r in results.items():
                            st.write(f"**{name}**")
                            st.dataframe(
                                pd.DataFrame(r.top_files[:10],
                                             columns=["File", "Changes"]),
                                use_container_width=True, hide_index=True,
                            )

                # ── Sub-tab 5: Timeline ───────────────────────────────────────
                with sub_timeline:
                    st.caption("Monthly commit activity per repository.")
                    import subprocess, re
                    timeline_rows = []
                    for name, repo_entry in [(r.name, r) for r in valid_repos
                                             if r.name in results]:
                        out = subprocess.run(
                            ["git", "log", f"--max-count={int(multi_max)}",
                             "--pretty=format:%ad", "--date=format:%Y-%m"],
                            cwd=repo_entry.local_path,
                            capture_output=True, text=True,
                            encoding="utf-8", errors="replace",
                        ).stdout.strip()
                        from collections import Counter
                        month_counts = Counter(out.splitlines())
                        for month, cnt in sorted(month_counts.items()):
                            timeline_rows.append({
                                "Repo": name,
                                "Month": month,
                                "Commits": cnt,
                            })

                    if timeline_rows:
                        tl_df = pd.DataFrame(timeline_rows)
                        try:
                            import altair as alt
                            line = (
                                alt.Chart(tl_df)
                                .mark_line(point=True)
                                .encode(
                                    x=alt.X("Month:T", title="Month",
                                            axis=alt.Axis(format="%Y-%m",
                                                          labelAngle=-30)),
                                    y=alt.Y("Commits:Q", title="Commits"),
                                    color=alt.Color("Repo:N"),
                                    tooltip=["Repo", "Month", "Commits"],
                                )
                                .properties(height=320)
                            )
                            st.altair_chart(line, use_container_width=True)
                        except ImportError:
                            st.dataframe(tl_df, use_container_width=True,
                                         hide_index=True)
                    else:
                        st.info("No timeline data available.")


# TAB 6 — History Clusters
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
# TAB 7 — Commit Reverter
# ══════════════════════════════════════════════════════════════════════════════
with tab_revert:
    st.subheader("Commit Reverter")
    st.caption("Select a commit, get LLM impact analysis, then safely revert with one click.")

    col_list, col_detail = st.columns([1, 1], gap="large")

    with col_list:
        st.write("**Recent Commits**")
        n_commits = st.slider("Show last N commits", 5, 50, 15, key="revert_n")

        if st.button("Load Commits", use_container_width=True, key="revert_load"):
            try:
                from mycore import CommitReverter
                rv = CommitReverter(repo_path=repo_path,
                                    model=model, backend=backend)
                commits = rv.list_commits(n_commits)
                st.session_state["revert_commits"] = commits
                st.session_state["revert_rv"] = rv
            except Exception as e:
                st.error(str(e))

        if "revert_commits" in st.session_state:
            commits = st.session_state["revert_commits"]
            for c in commits:
                label = f"`{c['hash']}` {c['date']}  {c['subject'][:45]}"
                selected = st.session_state.get("revert_selected", {})
                is_sel = selected.get("hash") == c["hash"]
                btn_label = "✅ Selected" if is_sel else "Select"
                with st.container(border=is_sel):
                    ca, cb = st.columns([4, 1])
                    with ca:
                        st.markdown(f"`{c['hash']}` **{c['subject'][:50]}**")
                        st.caption(f"{c['date']} · {c['author']}")
                    with cb:
                        if st.button(btn_label, key=f"sel_{c['hash']}",
                                     use_container_width=True):
                            st.session_state["revert_selected"] = c
                            st.session_state.pop("revert_analysis", None)
                            st.rerun()

    with col_detail:
        selected = st.session_state.get("revert_selected")
        if not selected:
            st.info("Select a commit on the left to analyse.")
        else:
            st.write(f"**Selected:** `{selected['hash']}` — {selected['subject']}")
            st.caption(f"{selected['date']} · {selected['author']}")

            if st.button("Analyse Impact", type="primary",
                         use_container_width=True, key="revert_analyse"):
                with st.spinner("LLM is analysing the impact of reverting..."):
                    try:
                        rv = st.session_state.get("revert_rv")
                        if not rv:
                            from mycore import CommitReverter
                            rv = CommitReverter(repo_path=repo_path,
                                               model=model, backend=backend)
                        analysis = rv.analyse(selected["hash"])
                        st.session_state["revert_analysis"] = analysis
                    except Exception as e:
                        st.error(str(e))

            if "revert_analysis" in st.session_state:
                a = st.session_state["revert_analysis"]

                st.divider()
                st.write("**Impact Analysis**")
                st.info(a.impact_summary)

                if a.risks:
                    st.write("**Risks if reverted:**")
                    for risk in a.risks:
                        st.warning(f"⚠️ {risk}")

                if a.affected_areas:
                    st.write("**Affected areas:** "
                             + "  ".join(f"`{x}`" for x in a.affected_areas))

                st.divider()
                st.write("**Revert Commit Message**")
                revert_msg = st.text_input(
                    "Edit if needed",
                    value=a.revert_message,
                    key="revert_msg_input",
                )

                st.error("⚠️ This will create a new commit that undoes the selected commit.")
                confirm = st.checkbox("I understand, proceed with revert", key="revert_confirm")
                if confirm:
                    if st.button("Execute Revert", type="primary",
                                 use_container_width=True, key="revert_exec"):
                        rv = st.session_state.get("revert_rv")
                        with st.spinner("Reverting..."):
                            ok, msg = rv.revert(selected["hash"], revert_msg)
                        if ok:
                            st.success(f"Reverted successfully!")
                            st.code(msg)
                            # Clear state
                            for k in ["revert_selected","revert_analysis","revert_confirm"]:
                                st.session_state.pop(k, None)
                        else:
                            st.error(f"Revert failed: {msg}")
                            if st.button("Abort Revert", key="revert_abort"):
                                rv.abort_revert()
                                st.warning("Revert aborted, working tree restored.")



# TAB 8 — Commit Message Templates
# ══════════════════════════════════════════════════════════════════════════════
with tab_template:
    st.subheader(tem("tmpl.title"))
    st.caption(tem("tmpl.caption"))

    from mycore.template_manager import CommitTemplateManager, CommitTemplate, DEFAULT_TYPES

    tmgr = CommitTemplateManager(repo_path=repo_path)
    tpl  = tmgr.load()

    col_tl, col_tr = st.columns([1, 1], gap="large")

    with col_tl:
        st.write("**Allowed Commit Types**")
        st.caption("Drag to reorder, uncheck to remove. These are shown to the LLM and enforced by the validator.")

        types_input = st.text_area(
            "One type per line",
            value="\n".join(tpl.allowed_types),
            height=220, key="tpl_types",
        )

        st.write("**Suggested Scopes**")
        st.caption("Leave blank for freeform. Shown as hints to the LLM.")
        scopes_input = st.text_area(
            "One scope per line (optional)",
            value="\n".join(tpl.suggested_scopes),
            height=100, key="tpl_scopes",
        )

    with col_tr:
        st.write("**Constraints**")
        max_len = st.slider("Max subject length (chars)", 50, 100, tpl.max_subject_length,
                            key="tpl_maxlen")
        req_scope = st.checkbox("Require scope on every commit", value=tpl.require_scope,
                                key="tpl_reqscope")
        pref_lang = st.radio("Preferred language", ["en", "zh"],
                             index=0 if tpl.preferred_language == "en" else 1,
                             horizontal=True, key="tpl_lang")

        st.write("**Extra LLM Instruction**")
        extra = st.text_area(
            "Additional instruction injected into every Generate prompt",
            value=tpl.extra_instruction,
            height=80, key="tpl_extra",
            placeholder="e.g. Always reference the ticket number in the scope",
        )

        st.write("**Footer Template**")
        footer = st.text_input(
            "Auto-appended to commit body (optional)",
            value=tpl.footer_template, key="tpl_footer",
            placeholder="Reviewed-by: {reviewer}",
        )

    st.divider()
    bc1, bc2, bc3 = st.columns(3)

    with bc1:
        if st.button(tem("tmpl.save"), type="primary", use_container_width=True):
            new_tpl = CommitTemplate(
                allowed_types=[_t.strip() for _t in types_input.splitlines() if _t.strip()],
                suggested_scopes=[s.strip() for s in scopes_input.splitlines() if s.strip()],
                max_subject_length=int(max_len),
                require_scope=req_scope,
                preferred_language=pref_lang,
                extra_instruction=extra.strip(),
                footer_template=footer.strip(),
            )
            path = tmgr.save(new_tpl)
            st.success(f"Saved to `{path.name}`")
            st.session_state["active_template"] = new_tpl

    with bc2:
        if st.button(tem("tmpl.reset"), use_container_width=True):
            tmgr.reset()
            st.toast("Config reset to defaults.")
            st.rerun()

    with bc3:
        if tmgr.exists():
            st.info(tem("tmpl.active", name=tmgr.config_path.name))
        else:
            st.info(tem("tmpl.no_config"))

    # ── Export / Import ───────────────────────────────────────────────────────
    st.divider()
    exp_col, imp_col = st.columns(2)

    with exp_col:
        st.write(tem("tmpl.export"))
        st.caption(tem("tmpl.export_caption"))
        if tmgr.exists():
            _raw_cfg = tmgr.config_path.read_text(encoding="utf-8")
            st.download_button(
                label=tem("tmpl.export"),
                data=_raw_cfg,
                file_name=".gcmg_config.json",
                mime="application/json",
                use_container_width=True,
                key="tmpl_export_dl",
            )
        else:
            st.info(tem("tmpl.no_config"))

    with imp_col:
        st.write(tem("tmpl.import"))
        st.caption(tem("tmpl.import_caption"))
        _uploaded = st.file_uploader(
            tem("tmpl.import"),
            type=["json"],
            key="tmpl_import_upload",
            label_visibility="collapsed",
        )
        if _uploaded is not None:
            try:
                _data = json.loads(_uploaded.read().decode("utf-8"))
                _valid_fields = CommitTemplate.__dataclass_fields__
                _imported = CommitTemplate(**{k: v for k, v in _data.items() if k in _valid_fields})
                tmgr.save(_imported)
                st.success(tem("tmpl.import_success"))
                st.rerun()
            except Exception as _ie:
                st.error(tem("tmpl.import_error", err=str(_ie)))

    # Preview
    if tmgr.exists():
        with st.expander(tem("tmpl.preview_prompt"), expanded=False):
            _hint = tpl.to_prompt_hint()
            st.code(_hint if _hint else tem("tmpl.no_hints"), language=None)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 9 — Smart Commit Splitter
# ══════════════════════════════════════════════════════════════════════════════
with tab_split:
    st.subheader("Smart Commit Splitter")
    st.caption("Let LLM analyse your staged diff and suggest how to split it into focused commits.")

    from mycore.splitter import CommitSplitter

    col_sl, col_sr = st.columns([1, 1], gap="large")

    with col_sl:
        st.write("**Staged Changes**")

        if st.button("Load Staged Files", use_container_width=True, key="split_load"):
            splitter = CommitSplitter(repo_path=repo_path, model=model, backend=backend)
            files  = splitter.get_staged_files()
            stats  = splitter.get_diff_stats()
            st.session_state["split_files"]   = files
            st.session_state["split_stats"]   = stats
            st.session_state["split_splitter"] = splitter
            st.session_state.pop("split_result", None)

        if "split_files" in st.session_state:
            files = st.session_state["split_files"]
            stats = st.session_state["split_stats"]

            if not files:
                st.warning("No staged files found. Run `git add` first.")
            else:
                st.success(f"{len(files)} files staged · {stats}")
                for f in files:
                    st.caption(f"📄 `{f}`")

                if len(files) < 2:
                    st.info("Only 1 file staged — splitting not necessary.")
                else:
                    if st.button("Analyse & Suggest Split", type="primary",
                                 use_container_width=True, key="split_analyse"):
                        splitter = st.session_state.get("split_splitter") or                                    CommitSplitter(repo_path=repo_path, model=model, backend=backend)
                        with st.spinner("LLM is analysing your diff..."):
                            result = splitter.analyse(files, stats)
                        st.session_state["split_result"] = result

    with col_sr:
        st.write("**Split Plan**")

        if "split_result" not in st.session_state:
            st.info("Load staged files and click Analyse to get a split plan.")
        else:
            result = st.session_state["split_result"]

            if not result.is_valid:
                st.error(f"Analysis failed: {result.error}")
            else:
                st.success(result.summary)
                st.divider()

                splitter = st.session_state.get("split_splitter") or                            CommitSplitter(repo_path=repo_path, model=model, backend=backend)

                for i, plan in enumerate(result.splits):
                    with st.container(border=True):
                        st.markdown(f"**Split {i+1} of {len(result.splits)}**")
                        # Editable commit message
                        msg = st.text_input(
                            "Commit message",
                            value=plan.commit_message,
                            key=f"split_msg_{i}",
                        )
                        st.caption(f"Rationale: {plan.rationale}")
                        st.caption("Files: " + ", ".join(f"`{f}`" for f in plan.files))

                        if st.button(f"Execute Split {i+1}", key=f"split_exec_{i}",
                                     use_container_width=True):
                            from mycore.splitter import SplitPlan as _SP
                            current_plan = _SP(
                                commit_message=msg,
                                files=plan.files,
                                rationale=plan.rationale,
                            )
                            with st.spinner(f"Committing split {i+1}..."):
                                ok, out = splitter.execute_split(current_plan)
                            if ok:
                                st.success(f"Split {i+1} committed!")
                                st.code(out)
                            else:
                                st.error(f"Failed: {out}")

                st.divider()
                st.warning(
                    "Execute splits **in order** (1 → 2 → 3). "
                    "Each button stages only that split's files and commits."
                )



with tab_cluster:
    st.subheader("Commit History Clusters")
    st.caption("Semantic clustering of commit history to identify style patterns.")

    col_opt2, col_res2 = st.columns([1, 2], gap="large")

    with col_opt2:
        history_n = st.number_input("Commits to analyse", 10, 500, 50, key="cl_n")
        n_clusters_override = st.number_input("Clusters (0=auto)", 0, 20, 0, key="cl_k")
        use_semantic = st.checkbox("Semantic clustering (requires sentence-transformers)", value=False)

        if st.button("Run clustering", type="primary", use_container_width=True, key="cl_run"):
            with st.spinner("Reading & clustering..."):
                try:
                    r = subprocess.run(
                        ["git", "log", f"--max-count={history_n}", "--pretty=format:%s"],
                        cwd=repo_path, capture_output=True, text=True,
                        encoding="utf-8", errors="replace",
                    )
                    messages = [l for l in r.stdout.splitlines() if l.strip()]
                    st.session_state["hist_msgs"] = messages

                    k = n_clusters_override if n_clusters_override > 0 else None
                    clusterer = CommitCluster(n_clusters=k)
                    if use_semantic:
                        clusterer.fit(messages)
                    else:
                        clusterer._messages = [m.strip() for m in messages if m.strip()]
                        clusterer._fit_keyword_fallback()

                    st.session_state["cl_result2"] = clusterer.get_result()
                    st.session_state["clusterer"] = clusterer
                except Exception as e:
                    st.error(str(e))

    with col_res2:
        if "cl_result2" in st.session_state:
            cr = st.session_state["cl_result2"]
            msgs = st.session_state.get("hist_msgs", [])
            c1, c2 = st.columns(2)
            c1.markdown(f"**Total commits**\n\n`{len(msgs)}`")
            c2.markdown(f"**Clusters**\n\n`{cr.n_clusters}`")
            st.text(cr.style_summary)
            st.divider()
            for label, name in cr.cluster_names.items():
                members = [m for m, l in zip(msgs, cr.labels) if l == label]
                with st.expander(f"[{name}] — {len(members)} commits"):
                    for m in members[:15]:
                        st.markdown(f"- `{m}`")
                    if len(members) > 15:
                        st.caption(f"...and {len(members)-15} more")
            st.divider()
            if st.button("Use as style examples in Generate tab"):
                clusterer = st.session_state.get("clusterer")
                if clusterer:
                    examples = clusterer.get_style_examples(5)
                    st.session_state["style_examples"] = examples
                    save_style_examples(repo_path, examples)
                    st.success(f"Saved {len(examples)} style examples — will be auto-injected on next Generate.")
                    for ex in examples:
                        st.markdown(f"- `{ex}`")
        else:
            st.info("Run clustering on the left.")
