"""Streamlit WebUI for git-commit-gen."""
from __future__ import annotations
import sys
import os
from pathlib import Path

# Make sure mycore is importable when running via `streamlit run`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Git Commit Generator",
    page_icon="🔀",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Imports (after path fix) ──────────────────────────────────────────────────
from mycore.parser import GitDiffParser
from mycore.generator import CommitMessageGenerator
from mycore.validator import CommitValidator
from mycore.cluster import CommitCluster

# ── Sidebar: configuration ────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Configuration")

    st.subheader("LLM Backend")
    backend = st.selectbox("Backend", ["openai", "anthropic", "ollama"], index=0)

    model_defaults = {
        "openai": "deepseek-chat",
        "anthropic": "claude-3-5-haiku-20241022",
        "ollama": "llama3",
    }
    model = st.text_input("Model", value=model_defaults[backend])

    st.subheader("API Keys")
    api_key = st.text_input(
        "API Key (or set env var)",
        value=os.getenv("OPENAI_API_KEY", ""),
        type="password",
    )
    base_url = st.text_input(
        "Base URL (for DeepSeek / custom)",
        value=os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com"),
    )

    if api_key:
        os.environ["OPENAI_API_KEY"] = api_key
    if base_url:
        os.environ["OPENAI_BASE_URL"] = base_url

    st.divider()
    st.subheader("Generation")
    top_k = st.slider("Candidates (top-k)", 1, 5, 3)

    st.divider()
    st.subheader("Repo Path")
    repo_path = st.text_input("Repository path", value=".")

# ── Main layout ───────────────────────────────────────────────────────────────
st.title("🔀 Git Commit Generator")
st.caption("diff → LLM → Conventional Commits")

tab_generate, tab_cluster = st.tabs(["Generate Commit", "History Clusters"])

# ════════════════════════════════════════════════════════
# TAB 1 — Generate
# ════════════════════════════════════════════════════════
with tab_generate:
    col_left, col_right = st.columns([1, 1], gap="large")

    # ── Left: diff input ──────────────────────────────────
    with col_left:
        st.subheader("📄 Diff Input")

        input_mode = st.radio(
            "Source", ["From repo (staged)", "Paste diff manually"],
            horizontal=True,
        )

        diff_text = ""

        if input_mode == "From repo (staged)":
            if st.button("Load diff from repo", use_container_width=True):
                try:
                    parser = GitDiffParser(repo_path)
                    ctx = parser.parse()
                    st.session_state["ctx"] = ctx
                    st.session_state["diff_text"] = ctx.raw_diff
                except Exception as e:
                    st.error(f"Failed to load diff: {e}")

            if "ctx" in st.session_state:
                ctx = st.session_state["ctx"]
                st.success(f"Branch: `{ctx.branch}` | {ctx.stats or 'no stats'}")
                st.code(ctx.raw_diff[:3000] + ("..." if len(ctx.raw_diff) > 3000 else ""),
                        language="diff")
        else:
            pasted = st.text_area(
                "Paste your diff here",
                height=300,
                placeholder="diff --git a/foo.py b/foo.py\n...",
            )
            if pasted.strip():
                parser = GitDiffParser()
                ctx = parser.parse_from_string(pasted)
                st.session_state["ctx"] = ctx

    # ── Right: generate & validate ────────────────────────
    with col_right:
        st.subheader("🤖 Generated Messages")

        if "ctx" not in st.session_state:
            st.info("Load or paste a diff on the left to get started.")
        else:
            ctx = st.session_state["ctx"]

            if ctx.is_empty:
                st.warning("Diff is empty — nothing to generate.")
            else:
                if st.button("Generate", type="primary", use_container_width=True):
                    with st.spinner(f"Calling {backend}/{model}..."):
                        try:
                            gen = CommitMessageGenerator(model=model, backend=backend)
                            candidates = gen.generate_candidates(ctx, k=top_k)
                            st.session_state["candidates"] = candidates
                        except Exception as e:
                            st.error(f"LLM error: {e}")

                if "candidates" in st.session_state:
                    validator = CommitValidator()
                    candidates = st.session_state["candidates"]

                    st.write("**Select a commit message:**")
                    for i, msg in enumerate(candidates):
                        result = validator.validate(msg)
                        with st.container(border=True):
                            c1, c2 = st.columns([6, 1])
                            with c1:
                                st.code(msg, language=None)
                            with c2:
                                if result.valid:
                                    st.success("OK")
                                else:
                                    st.error("FAIL")

                            if not result.valid:
                                st.caption(f"Issues: {'; '.join(result.errors)}")
                                if result.suggested_fix:
                                    st.caption(f"Suggested fix: `{result.suggested_fix}`")

                            if st.button(f"Use this", key=f"use_{i}"):
                                final = msg if result.valid else (result.suggested_fix or msg)
                                st.session_state["chosen"] = final

                    if "chosen" in st.session_state:
                        st.divider()
                        chosen = st.session_state["chosen"]
                        st.success(f"Selected: `{chosen}`")

                        col_a, col_b = st.columns(2)
                        with col_a:
                            if st.button("Copy to clipboard", use_container_width=True):
                                st.write(
                                    f'<script>navigator.clipboard.writeText("{chosen}")</script>',
                                    unsafe_allow_html=True,
                                )
                                st.toast("Copied!")
                        with col_b:
                            if st.button("git commit", type="primary", use_container_width=True):
                                import subprocess
                                #先git add.再commit
                                subprocess.run(["git", "add", "."], cwd=repo_path)
                                result = subprocess.run(
                                    ["git", "commit", "-m", chosen],
                                    cwd=repo_path,
                                    capture_output=True,
                                    text=True,
                                    encoding="utf-8",
                                    errors="replace",
                                )
                                if result.returncode == 0:
                                    st.success("Committed successfully!")
                                    st.code(result.stdout)
                                else:
                                    st.error(result.stderr)

# ════════════════════════════════════════════════════════
# TAB 2 — Cluster history
# ════════════════════════════════════════════════════════
with tab_cluster:
    st.subheader("🧩 Commit History Clusters")
    st.caption("Semantic clustering of your repo's commit history to identify style patterns.")

    col_opt, col_res = st.columns([1, 2], gap="large")

    with col_opt:
        history_n = st.number_input("Commits to analyse", min_value=10, max_value=500, value=50)
        n_clusters_override = st.number_input(
            "Clusters (0 = auto)", min_value=0, max_value=20, value=0
        )

        use_semantic = st.checkbox(
            "Semantic clustering (requires sentence-transformers)",
            value=False,
        )

        if st.button("Run clustering", type="primary", use_container_width=True):
            with st.spinner("Reading history..."):
                try:
                    import subprocess
                    result = subprocess.run(
                        ["git", "log", f"--max-count={history_n}", "--pretty=format:%s"],
                        cwd=repo_path,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                    )
                    messages = [l for l in result.stdout.splitlines() if l.strip()]
                    st.session_state["history_messages"] = messages
                except Exception as e:
                    st.error(f"Failed to read history: {e}")

            if "history_messages" in st.session_state:
                messages = st.session_state["history_messages"]
                with st.spinner("Clustering..."):
                    try:
                        k = n_clusters_override if n_clusters_override > 0 else None
                        clusterer = CommitCluster(n_clusters=k)

                        if not use_semantic:
                            # Force keyword fallback
                            clusterer._fit_keyword_fallback = clusterer._fit_keyword_fallback
                            clusterer._messages = [m.strip() for m in messages if m.strip()]
                            clusterer._fit_keyword_fallback()
                        else:
                            clusterer.fit(messages)

                        cluster_result = clusterer.get_result()
                        st.session_state["cluster_result"] = cluster_result
                        st.session_state["clusterer"] = clusterer
                    except Exception as e:
                        st.error(f"Clustering error: {e}")

    with col_res:
        if "cluster_result" in st.session_state:
            cr = st.session_state["cluster_result"]
            messages_all = st.session_state.get("history_messages", [])

            st.metric("Total commits", len(messages_all))
            st.metric("Clusters found", cr.n_clusters)

            st.divider()
            st.text(cr.style_summary)

            st.divider()
            st.write("**Cluster breakdown:**")

            for label, name in cr.cluster_names.items():
                members = [m for m, l in zip(messages_all, cr.labels) if l == label]
                with st.expander(f"[{name}]  — {len(members)} commits"):
                    for m in members[:15]:
                        st.markdown(f"- `{m}`")
                    if len(members) > 15:
                        st.caption(f"... and {len(members) - 15} more")

            st.divider()
            if st.button("Use style examples in next generation"):
                clusterer = st.session_state.get("clusterer")
                if clusterer:
                    examples = clusterer.get_style_examples(n=5)
                    st.session_state["style_examples"] = examples
                    st.success("Style examples saved! They will be used in the next generation.")
                    for ex in examples:
                        st.markdown(f"- `{ex}`")
        else:
            st.info("Run clustering on the left to see results here.")
# """Streamlit WebUI for git-commit-gen."""
# from __future__ import annotations
# import sys
# import os
# from pathlib import Path
#
# # 确保 mycore 在 streamlit run 时可被导入
# sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
#
# import streamlit as st
#
# # ── 页面配置 ───────────────────────────────────────────────────────────────
# st.set_page_config(
#     page_title="Git 提交信息生成器",
#     page_icon="🔀",
#     layout="wide",
#     initial_sidebar_state="expanded",
# )
#
# # ── 导入（路径修复后） ──────────────────────────────────────────────────
# from mycore.parser import GitDiffParser
# from mycore.generator import CommitMessageGenerator
# from mycore.validator import CommitValidator
# from mycore.cluster import CommitCluster
#
# # ── 侧边栏：配置 ──────────────────────────────────────────────────────────
# with st.sidebar:
#     st.title("⚙️ 配置")
#
#     st.subheader("大模型后端")
#     backend = st.selectbox("后端", ["openai", "anthropic", "ollama"], index=0)
#
#     model_defaults = {
#         "openai": "deepseek-chat",
#         "anthropic": "claude-3-5-haiku-20241022",
#         "ollama": "llama3",
#     }
#     model = st.text_input("模型名称", value=model_defaults[backend])
#
#     st.subheader("API 密钥")
#     api_key = st.text_input(
#         "API Key（或通过环境变量设置）",
#         value=os.getenv("OPENAI_API_KEY", ""),
#         type="password",
#     )
#     base_url = st.text_input(
#         "Base URL（DeepSeek 或自定义地址）",
#         value=os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com"),
#     )
#
#     if api_key:
#         os.environ["OPENAI_API_KEY"] = api_key
#     if base_url:
#         os.environ["OPENAI_BASE_URL"] = base_url
#
#     st.divider()
#     st.subheader("生成参数")
#     top_k = st.slider("候选数量（top-k）", 1, 5, 3)
#
#     st.divider()
#     st.subheader("仓库路径")
#     repo_path = st.text_input("仓库路径", value=".")
#
# # ── 主界面 ────────────────────────────────────────────────────────────────
# st.title("🔀 Git 提交信息生成器")
# st.caption("diff → 大模型 → Conventional Commits 规范")
#
# tab_generate, tab_cluster = st.tabs(["生成提交信息", "历史提交聚类"])
#
# # ════════════════════════════════════════════════════════
# # TAB 1 — 生成提交信息
# # ════════════════════════════════════════════════════════
# with tab_generate:
#     col_left, col_right = st.columns([1, 1], gap="large")
#
#     # ── 左侧：diff 输入 ──────────────────────────────────
#     with col_left:
#         st.subheader("📄 Diff 输入")
#
#         input_mode = st.radio(
#             "来源",
#             ["从仓库读取（已暂存更改）", "手动粘贴 diff"],
#             horizontal=True,
#         )
#
#         diff_text = ""
#
#         if input_mode == "从仓库读取（已暂存更改）":
#             if st.button("从仓库加载 diff", use_container_width=True):
#                 try:
#                     parser = GitDiffParser(repo_path)
#                     ctx = parser.parse()
#                     st.session_state["ctx"] = ctx
#                     st.session_state["diff_text"] = ctx.raw_diff
#                 except Exception as e:
#                     st.error(f"读取 diff 失败：{e}")
#
#             if "ctx" in st.session_state:
#                 ctx = st.session_state["ctx"]
#                 st.success(f"当前分支：`{ctx.branch}` | {ctx.stats or '无统计信息'}")
#                 st.code(ctx.raw_diff[:3000] + ("..." if len(ctx.raw_diff) > 3000 else ""),
#                         language="diff")
#         else:
#             pasted = st.text_area(
#                 "在此粘贴你的 diff",
#                 height=300,
#                 placeholder="diff --git a/foo.py b/foo.py\n...",
#             )
#             if pasted.strip():
#                 parser = GitDiffParser()
#                 ctx = parser.parse_from_string(pasted)
#                 st.session_state["ctx"] = ctx
#
#     # ── 右侧：生成 & 校验 ─────────────────────────────────
#     with col_right:
#         st.subheader("🤖 生成的提交信息")
#
#         if "ctx" not in st.session_state:
#             st.info("请在左侧加载或粘贴 diff 后开始操作。")
#         else:
#             ctx = st.session_state["ctx"]
#
#             if ctx.is_empty:
#                 st.warning("Diff 内容为空 — 没有可生成的信息。")
#             else:
#                 if st.button("开始生成", type="primary", use_container_width=True):
#                     with st.spinner(f"正在调用 {backend}/{model} ..."):
#                         try:
#                             gen = CommitMessageGenerator(model=model, backend=backend)
#                             candidates = gen.generate_candidates(ctx, k=top_k)
#                             st.session_state["candidates"] = candidates
#                         except Exception as e:
#                             st.error(f"大模型调用失败：{e}")
#
#                 if "candidates" in st.session_state:
#                     validator = CommitValidator()
#                     candidates = st.session_state["candidates"]
#
#                     st.write("**请选择一条提交信息：**")
#                     for i, msg in enumerate(candidates):
#                         result = validator.validate(msg)
#                         with st.container(border=True):
#                             c1, c2 = st.columns([6, 1])
#                             with c1:
#                                 st.code(msg, language=None)
#                             with c2:
#                                 if result.valid:
#                                     st.success("通过")
#                                 else:
#                                     st.error("不通过")
#
#                             if not result.valid:
#                                 st.caption(f"问题：{'；'.join(result.errors)}")
#                                 if result.suggested_fix:
#                                     st.caption(f"建议修正：`{result.suggested_fix}`")
#
#                             if st.button(f"选用这条", key=f"use_{i}"):
#                                 final = msg if result.valid else (result.suggested_fix or msg)
#                                 st.session_state["chosen"] = final
#
#                     if "chosen" in st.session_state:
#                         st.divider()
#                         chosen = st.session_state["chosen"]
#                         st.success(f"已选择：`{chosen}`")
#
#                         col_a, col_b = st.columns(2)
#                         with col_a:
#                             if st.button("复制到剪贴板", use_container_width=True):
#                                 st.write(
#                                     f'<script>navigator.clipboard.writeText("{chosen}")</script>',
#                                     unsafe_allow_html=True,
#                                 )
#                                 st.toast("已复制！")
#                         with col_b:
#                             if st.button("直接 git commit", type="primary", use_container_width=True):
#                                 import subprocess
#                                 result = subprocess.run(
#                                     ["git", "commit", "-m", chosen],
#                                     cwd=repo_path,
#                                     capture_output=True,
#                                     text=True,
#                                     encoding="utf-8",
#                                     errors="replace",
#                                 )
#                                 if result.returncode == 0:
#                                     st.success("提交成功！")
#                                     st.code(result.stdout)
#                                 else:
#                                     st.error(result.stderr)
#
# # ════════════════════════════════════════════════════════
# # TAB 2 — 历史提交聚类
# # ════════════════════════════════════════════════════════
# with tab_cluster:
#     st.subheader("🧩 提交历史聚类分析")
#     st.caption("对仓库历史提交信息进行语义/关键词聚类，识别你的提交风格模式。")
#
#     col_opt, col_res = st.columns([1, 2], gap="large")
#
#     with col_opt:
#         history_n = st.number_input("分析最近的提交数量", min_value=10, max_value=500, value=50)
#         n_clusters_override = st.number_input(
#             "指定聚类数（0 = 自动）", min_value=0, max_value=20, value=0
#         )
#
#         use_semantic = st.checkbox(
#             "使用语义聚类（需要安装 sentence-transformers）",
#             value=False,
#         )
#
#         if st.button("开始聚类分析", type="primary", use_container_width=True):
#             with st.spinner("正在读取提交历史..."):
#                 try:
#                     import subprocess
#                     result = subprocess.run(
#                         ["git", "log", f"--max-count={history_n}", "--pretty=format:%s"],
#                         cwd=repo_path,
#                         capture_output=True,
#                         text=True,
#                         encoding="utf-8",
#                         errors="replace",
#                     )
#                     messages = [l for l in result.stdout.splitlines() if l.strip()]
#                     st.session_state["history_messages"] = messages
#                 except Exception as e:
#                     st.error(f"读取历史失败：{e}")
#
#             if "history_messages" in st.session_state:
#                 messages = st.session_state["history_messages"]
#                 with st.spinner("正在进行聚类..."):
#                     try:
#                         k = n_clusters_override if n_clusters_override > 0 else None
#                         clusterer = CommitCluster(n_clusters=k)
#
#                         if not use_semantic:
#                             # 强制使用关键词 fallback 模式
#                             clusterer._fit_keyword_fallback = clusterer._fit_keyword_fallback
#                             clusterer._messages = [m.strip() for m in messages if m.strip()]
#                             clusterer._fit_keyword_fallback()
#                         else:
#                             clusterer.fit(messages)
#
#                         cluster_result = clusterer.get_result()
#                         st.session_state["cluster_result"] = cluster_result
#                         st.session_state["clusterer"] = clusterer
#                     except Exception as e:
#                         st.error(f"聚类过程出错：{e}")
#
#     with col_res:
#         if "cluster_result" in st.session_state:
#             cr = st.session_state["cluster_result"]
#             messages_all = st.session_state.get("history_messages", [])
#
#             st.metric("总提交数", len(messages_all))
#             st.metric("发现的聚类数", cr.n_clusters)
#
#             st.divider()
#             st.text(cr.style_summary)
#
#             st.divider()
#             st.write("**各聚类详情：**")
#
#             for label, name in cr.cluster_names.items():
#                 members = [m for m, l in zip(messages_all, cr.labels) if l == label]
#                 with st.expander(f"[{name}]  — {len(members)} 条提交"):
#                     for m in members[:15]:
#                         st.markdown(f"- `{m}`")
#                     if len(members) > 15:
#                         st.caption(f"... 还有 {len(members) - 15} 条")
#
#             st.divider()
#             if st.button("将风格示例用于下次生成"):
#                 clusterer = st.session_state.get("clusterer")
#                 if clusterer:
#                     examples = clusterer.get_style_examples(n=5)
#                     st.session_state["style_examples"] = examples
#                     st.success("风格示例已保存！下次生成时会参考这些示例。")
#                     for ex in examples:
#                         st.markdown(f"- `{ex}`")
#         else:
#             st.info("在左侧运行聚类分析后即可查看结果。")