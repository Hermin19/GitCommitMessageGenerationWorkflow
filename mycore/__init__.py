from .parser import GitDiffParser
from .generator import CommitMessageGenerator
from .validator import CommitValidator
from .cluster import CommitCluster
from .reviewer import CodeReviewer
from .changelog import ChangelogGenerator
from .pr_generator import PRDescriptionGenerator
from .qa import GitHistoryQA
from .stats import RepoStats, RepoStatsResult
from .registry import RepoRegistry, RepoEntry
from .branch_advisor import BranchAdvisor
from .reverter import CommitReverter, RevertAnalysis
from .template_manager import CommitTemplateManager, CommitTemplate
from .splitter import CommitSplitter, SplitPlan
from .schemas import (
    DiffContext, ValidationResult, ClusterResult,
    ReviewResult, ReviewIssue,
    ChangelogEntry, ChangelogResult,
    PRDescription, QAResult, QAMessage,
)

from .hook_manager  import HookManager, HookStatus
from .i18n          import t, set_lang, get_lang

__all__ = [
    "GitDiffParser", "CommitMessageGenerator", "CommitValidator",
    "CommitCluster", "CodeReviewer", "ChangelogGenerator",
    "PRDescriptionGenerator", "GitHistoryQA", "RepoStats", "RepoRegistry", "RepoEntry",
    "BranchAdvisor", "CommitReverter", "RevertAnalysis",
    "HookManager", "HookStatus",
    "t", "set_lang", "get_lang",
    "DiffContext", "ValidationResult", "ClusterResult",
    "ReviewResult", "ReviewIssue",
    "ChangelogEntry", "ChangelogResult",
    "PRDescription", "QAResult", "QAMessage", "RepoStatsResult",
]
