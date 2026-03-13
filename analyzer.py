import ast
import math
import os
import random
import shutil
import string
from urllib.parse import urlparse

from dulwich.repo import Repo
from dulwich.object_store import tree_lookup_path
from git import Repo as GitRepo
from git.exc import GitCommandError

from visitor import RecursiveVisitor


class StaticAnalyzer:
    """Clones a GitHub repository and runs static security analysis on all Python files."""

    def __init__(self, url: str, previous: bool, job) -> None:
        self.url = url
        self.job = job
        self.previous = previous
        self.complete_report: dict = {}

        if not self.validate_url():
            raise ValueError("Invalid URL: must be a github.com HTTP/HTTPS/git URL")

        os.makedirs("repos", exist_ok=True)

        try:
            GitRepo.clone_from(self.url, self.path)
        except GitCommandError as exc:
            self.job.meta["error"] = f"Could not clone repository: {exc}"
            self.job.save_meta()
            raise

    def validate_url(self) -> bool:
        """Validate the URL and set self.path. Returns True if valid."""
        parsed_url = urlparse(self.url)
        random_suffix = "".join(
            random.SystemRandom().choice(string.ascii_uppercase + string.digits)
            for _ in range(35)
        )
        self.path = f"repos/{random_suffix}"

        if parsed_url.netloc != "github.com":
            return False

        if parsed_url.scheme in ("https", "http"):
            self.url = self.url.replace("https://", "git://", 1).replace("http://", "git://", 1)
            return True

        if parsed_url.scheme == "git":
            return True

        return False

    def run_tests(
        self,
        source: str | bytes,
        filename: str,
        only_password: bool = False,
        commit: str = "HEAD",
    ) -> None:
        """Parse *source* and run all security checks via RecursiveVisitor."""
        if isinstance(source, bytes):
            try:
                source = source.decode("utf-8", errors="replace")
            except Exception:
                self.complete_report[filename] = {
                    "error": "could not decode source",
                    "commit": commit,
                }
                return

        try:
            tree = ast.parse(source)
        except SyntaxError:
            self.complete_report[filename] = {
                "error": "could not parse the source",
                "commit": commit,
            }
            return

        visitor = RecursiveVisitor()
        visitor.set_filename(filename)
        visitor.set_only_password(only_password)
        visitor.visit(tree)

        if visitor.report:
            file_entry = self.complete_report.setdefault(filename, {})
            commits = file_entry.setdefault("commits", {})
            commits[commit] = visitor.report

    def _get_blob(self, repo: Repo, tree, path: bytes) -> bytes:
        """Fetch a blob's raw bytes from a dulwich repo tree."""
        (_mode, sha) = tree_lookup_path(repo.get_object, tree, path)
        return repo[sha].data

    def analyze(self) -> None:
        """Walk the cloned repo and run security checks on every Python file."""
        # --- current HEAD ---
        for root, _dirs, files in os.walk(self.path):
            for fname in files:
                if not fname.endswith(".py"):
                    continue

                full_path = os.path.join(root, fname)
                cleaned_path = full_path.replace(self.path, "")
                self.job.meta["current_file"] = cleaned_path
                self.job.save_meta()

                with open(full_path, "r", encoding="utf-8", errors="replace") as fh:
                    self.run_tests(fh.read(), cleaned_path)

        # --- previous commits (password / credential scan only) ---
        if self.previous:
            try:
                dulwich_repo = Repo(self.path)
            except Exception:
                shutil.rmtree(self.path, ignore_errors=True)
                return

            for root, _dirs, files in os.walk(self.path):
                for fname in files:
                    if not fname.endswith(".py"):
                        continue

                    full_path = os.path.join(root, fname)
                    cleaned_path = full_path.replace(self.path, "")
                    relative_path = cleaned_path.lstrip("/").encode()

                    self.job.meta["current_file"] = cleaned_path
                    self.job.save_meta()

                    walker = dulwich_repo.get_walker(paths=[relative_path])
                    first = True
                    for walk_entry in walker:
                        if first:
                            first = False
                            continue
                        try:
                            blob = self._get_blob(
                                dulwich_repo,
                                dulwich_repo[walk_entry.commit.id].tree,
                                relative_path,
                            )
                            self.run_tests(blob, cleaned_path, only_password=True, commit=walk_entry.commit.id.decode())
                        except KeyError:
                            # Known dulwich edge case — tree entry missing
                            pass

        shutil.rmtree(self.path, ignore_errors=True)
