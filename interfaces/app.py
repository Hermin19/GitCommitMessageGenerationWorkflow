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

from mycore.parser import GitDiffParser
from mycore.generator import CommitMessageGenerator
from mycore.validator import CommitValidator
from mycore.cluster import CommitCluster
from mycore.reviewer import CodeReviewer
from mycore.changelog import ChangelogGenerator, SECTION_LABELS

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Configuration")

    st.subheader("LLM Backend")
    backend = st.selectbox("Backend", ["openai", "anthropic", "ollama"], index=0)
    model_defaults = {"openai": "deepseek-chat", "anthropic": "claude-3-5-haiku-20241022", "ollama": "llama3"}
    model = st.text_input("Model", value=model_defaults[backend])

    st.subheader("API Keys")
    api_key = st.text_input("API Key", value=os.getenv("OPENAI_API_KEY", ""), type="password")
    base_url = st.text_input("Base URL", value=os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com"))
    if api_key:
        os.environ["OPENAI_API_KEY"] = api_key
    if base_url:
        os.environ["OPENAI_BASE_URL"] = base_url

    st.divider()
    st.subheader("Repository")
    repo_path = st.text_input("Repo path", value=".")
    if st.button("git add .", use_container_width=True):
        subprocess.run(["git", "add", "."], cwd=repo_path,
                       capture_output=True)
        st.toast("Staged all changes.")

    st.divider()
    top_k = st.slider("Candidates (top-k)", 1, 5, 3)

# ── Title ─────────────────────────────────────────────────────────────────────
st.title("🔀 Git Workflow Assistant")
st.caption("Commit generation · Code review · Changelog — powered by LLM")

tab_gen, tab_review, tab_changelog, tab_pr, tab_qa, tab_cluster = st.tabs([
    "Generate Commit", "Code Review", "Changelog", "PR Description", "History Q&A", "History Clusters"
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Generate Commit
# ══════════════════════════════════════════════════════════════════════════════
with tab_gen:
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.subheader("Diff Input")
        input_mode = st.radio("Source", ["From repo (staged)", "Paste diff manually"], horizontal=True)

        if input_mode == "From repo (staged)":
            if st.button("Load diff from repo", use_container_width=True, key="load_gen"):
                try:
                    ctx = GitDiffParser(repo_path).parse()
                    st.session_state["gen_ctx"] = ctx
                except Exception as e:
                    st.error(str(e))
            if "gen_ctx" in st.session_state:
                ctx = st.session_state["gen_ctx"]
                st.success(f"Branch: `{ctx.branch}` · {ctx.stats or 'no stats'}")
                st.code(ctx.raw_diff[:3000] + ("..." if len(ctx.raw_diff) > 3000 else ""), language="diff")
        else:
            pasted = st.text_area("Paste diff", height=280, placeholder="diff --git a/foo.py ...")
            if pasted.strip():
                st.session_state["gen_ctx"] = GitDiffParser().parse_from_string(pasted)

    with col_right:
        st.subheader("Generated Messages")
        if "gen_ctx" not in st.session_state:
            st.info("Load or paste a diff on the left.")
        else:
            ctx = st.session_state["gen_ctx"]
            if ctx.is_empty:
                st.warning("Empty diff.")
            else:
                if st.button("Generate", type="primary", use_container_width=True, key="btn_gen"):
                    with st.spinner(f"Calling {backend}/{model}..."):
                        try:
                            gen = CommitMessageGenerator(model=model, backend=backend)
                            st.session_state["candidates"] = gen.generate_candidates(ctx, k=top_k)
                        except Exception as e:
                            st.error(str(e))

                if "candidates" in st.session_state:
                    validator = CommitValidator()
                    for i, msg in enumerate(st.session_state["candidates"]):
                        res = validator.validate(msg)
                        badge = "✅" if res.valid else "❌"
                        fix_hint = f"  \n⚠️ `{res.suggested_fix}`" if not res.valid and res.suggested_fix else ""
                        with st.container(border=True):
                            st.markdown(f"{badge} `{msg}`{fix_hint}")
                            if st.button("Use this", key=f"use_{i}"):
                                st.session_state["chosen"] = msg if res.valid else (res.suggested_fix or msg)

                if "chosen" in st.session_state:
                    st.divider()
                    chosen = st.session_state["chosen"]
                    st.success(f"Selected: `{chosen}`")

                    col_a, col_b, col_c = st.columns(3)

                    # ── git commit ────────────────────────────────────────────
                    with col_b:
                        if st.button("git commit", type="primary", use_container_width=True):
                            subprocess.run(["git", "add", "."], cwd=repo_path, capture_output=True)
                            r = subprocess.run(
                                ["git", "commit", "-m", chosen], cwd=repo_path,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                            )
                            if r.returncode == 0:
                                st.session_state["committed"] = True
                                st.success("Committed!")
                                st.code(r.stdout)
                            else:
                                st.session_state["committed"] = False
                                st.error(r.stderr)

                    # ── git commit + push ─────────────────────────────────────
                    with col_c:
                        if st.button("commit + push", type="primary", use_container_width=True):
                            subprocess.run(["git", "add", "."], cwd=repo_path, capture_output=True)
                            r_commit = subprocess.run(
                                ["git", "commit", "-m", chosen], cwd=repo_path,
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                            )
                            if r_commit.returncode != 0:
                                st.error(f"Commit failed: {r_commit.stderr}")
                            else:
                                st.success("Committed!")
                                with st.spinner("Pushing..."):
                                    r_push = subprocess.run(
                                        ["git", "push"], cwd=repo_path,
                                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    )
                                if r_push.returncode == 0:
                                    st.session_state["committed"] = True
                                    st.success("Pushed successfully!")
                                    st.code(r_push.stdout or r_push.stderr)
                                else:
                                    # push 失败常见原因提示
                                    err = r_push.stderr
                                    st.error(f"Push failed: {err}")
                                    if "no upstream" in err or "no tracking" in err.lower():
                                        branch = subprocess.run(
                                            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                                            cwd=repo_path, capture_output=True, text=True,
                                        ).stdout.strip()
                                        st.info(f"Tip: run `git push --set-upstream origin {branch}` once to set the upstream.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Code Review
# ══════════════════════════════════════════════════════════════════════════════
with tab_review:
    st.subheader("LLM Code Review")
    st.caption("Get quality feedback on your staged changes before committing.")

    col_l, col_r = st.columns([1, 1], gap="large")

    with col_l:
        st.write("**Diff Input**")
        rev_mode = st.radio("Source", ["From repo (staged)", "Paste diff manually"],
                            horizontal=True, key="rev_mode")
        if rev_mode == "From repo (staged)":
            if st.button("Load diff", use_container_width=True, key="load_rev"):
                try:
                    st.session_state["rev_ctx"] = GitDiffParser(repo_path).parse()
                except Exception as e:
                    st.error(str(e))
            if "rev_ctx" in st.session_state:
                ctx = st.session_state["rev_ctx"]
                st.success(f"Branch: `{ctx.branch}` · {ctx.stats or 'no stats'}")
                st.code(ctx.raw_diff[:2000] + ("..." if len(ctx.raw_diff) > 2000 else ""), language="diff")
        else:
            pasted_rev = st.text_area("Paste diff", height=260, key="rev_paste")
            if pasted_rev.strip():
                st.session_state["rev_ctx"] = GitDiffParser().parse_from_string(pasted_rev)

    with col_r:
        st.write("**Review Result**")
        if "rev_ctx" not in st.session_state:
            st.info("Load or paste a diff on the left.")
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

                # Score gauge
                score_color = "green" if res.score >= 75 else ("orange" if res.score >= 50 else "red")
                col_s1, col_s2, col_s3 = st.columns(3)
                col_s1.metric("Score", f"{res.score}/100")
                col_s2.metric("Status", "APPROVED" if res.approved else "NEEDS WORK")
                col_s3.metric("Issues", len(res.issues))

                st.progress(res.score / 100)
                st.info(res.summary)

                if res.issues:
                    st.divider()
                    st.write("**Issues Found**")
                    # Group by severity
                    for sev, label, icon in [
                        ("error",   "Errors",   "🔴"),
                        ("warning", "Warnings", "🟡"),
                        ("info",    "Info",     "🔵"),
                    ]:
                        group = [i for i in res.issues if i.severity == sev]
                        if not group:
                            continue
                        st.write(f"{icon} **{label}** ({len(group)})")
                        for issue in group:
                            with st.expander(f"[{issue.category}] {issue.file} — {issue.description[:60]}..."):
                                st.write(f"**Description:** {issue.description}")
                                if issue.suggestion:
                                    st.write(f"**Suggestion:** {issue.suggestion}")
                else:
                    st.success("No issues found. Code looks good!")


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
                except Exception as e:
                    st.error(str(e))

    with col_out:
        if "cl_result" in st.session_state:
            res = st.session_state["cl_result"]
            total = sum(len(v) for v in res.sections.values())

            # Stats row
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Version", res.version)
            c2.metric("Date", res.date)
            c3.metric("Commits", total)
            c4.metric("Breaking", len(res.breaking_changes))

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
            c1.metric("Commits", res.commit_count)
            c2.metric("Breaking", "YES ⚠️" if res.breaking else "No")
            c3.metric("Areas", len(res.affected_areas))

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
# TAB 5 — History Q&A
# ══════════════════════════════════════════════════════════════════════════════
with tab_qa:
    st.subheader("Git History Q&A")
    st.caption("Ask natural language questions about this repository's commit history.")

    # Load corpus once per repo_path
    qa_key = f"qa_engine_{repo_path}"
    if qa_key not in st.session_state:
        st.session_state[qa_key] = None

    col_ctrl, col_chat = st.columns([1, 2], gap="large")

    with col_ctrl:
        qa_max = st.number_input("Max commits to load", 50, 1000, 300, key="qa_max")

        if st.button("Load / Reload History", type="primary", use_container_width=True):
            with st.spinner("Loading commit history..."):
                try:
                    from mycore import GitHistoryQA
                    engine = GitHistoryQA(
                        repo_path=repo_path, model=model, backend=backend,
                        max_history=int(qa_max),
                    )
                    engine.load()
                    st.session_state[qa_key] = engine
                    st.session_state["qa_history"] = []
                    semantic = engine._vectors is not None
                    st.success(
                        f"Loaded {engine.corpus_size} commits.  "
                        f"Retrieval: **{'semantic' if semantic else 'keyword'}**"
                    )
                except Exception as e:
                    st.error(str(e))

        if st.session_state[qa_key]:
            engine = st.session_state[qa_key]
            st.metric("Commits loaded", engine.corpus_size)
            if st.button("Clear conversation", use_container_width=True):
                engine.reset_conversation()
                st.session_state["qa_history"] = []
                st.rerun()

        st.divider()
        st.write("**Example questions:**")
        examples = [
            "What features were added recently?",
            "Which files were changed most often?",
            "Were there any breaking changes?",
            "What bug fixes were made last week?",
            "Who made the most commits?",
        ]
        for ex in examples:
            if st.button(ex, key=f"ex_{ex[:20]}", use_container_width=True):
                st.session_state["qa_prefill"] = ex

    with col_chat:
        # Render conversation history
        if "qa_history" not in st.session_state:
            st.session_state["qa_history"] = []

        for msg in st.session_state["qa_history"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg.get("sources"):
                    with st.expander("Sources", expanded=False):
                        for s in msg["sources"]:
                            st.caption(s)

        # Input
        prefill = st.session_state.pop("qa_prefill", "")
        question = st.chat_input("Ask about this repository...", key="qa_input")
        if not question and prefill:
            question = prefill

        if question:
            if not st.session_state[qa_key]:
                st.warning("Please load the history first.")
            else:
                # Show user message
                with st.chat_message("user"):
                    st.markdown(question)
                st.session_state["qa_history"].append({"role": "user", "content": question})

                # Get answer
                with st.chat_message("assistant"):
                    with st.spinner("Thinking..."):
                        try:
                            result = st.session_state[qa_key].ask(question)
                            st.markdown(result.answer)
                            if result.sources:
                                with st.expander("Sources", expanded=False):
                                    for s in result.sources[:6]:
                                        st.caption(s)
                            st.session_state["qa_history"].append({
                                "role": "assistant",
                                "content": result.answer,
                                "sources": result.sources[:6],
                            })
                        except Exception as e:
                            st.error(str(e))


# ══════════════════════════════════════════════════════════════════════════════
# TAB 6 — History Clusters
# ══════════════════════════════════════════════════════════════════════════════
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
            c1.metric("Total commits", len(msgs))
            c2.metric("Clusters", cr.n_clusters)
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
                    st.session_state["style_examples"] = clusterer.get_style_examples(5)
                    st.success("Style examples saved.")
        else:
            st.info("Run clustering on the left.")
