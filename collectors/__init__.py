"""Pluggable live evidence collectors for ProductOrchestra.

Collectors inspect a real repository, live HTTP endpoint, or browser app and
write structured artifacts into `<dossier_dir>/evidence/` so the multi-agent
pipeline evaluates real runtime facts rather than text descriptions alone.
"""

from collectors.browser_collector import collect_browser_evidence
from collectors.http_prober import probe_http_target
from collectors.repo_scanner import scan_codebase_repo

__all__ = ["scan_codebase_repo", "probe_http_target", "collect_browser_evidence"]
