import ast
import functools
from typing import Any


def _recursive(func):
    """Decorator: after calling *func*, recursively visit all child nodes
    unless *func* explicitly returns ``False``."""
    @functools.wraps(func)
    def wrapper(self, node):
        result = func(self, node)
        if result is not False:
            for child in ast.iter_child_nodes(node):
                self.visit(child)
    return wrapper


class RecursiveVisitor(ast.NodeVisitor):
    """Visits every AST node and performs a collection of security checks."""

    # --- constant data shared by all instances (read-only) ---

    usual_suspects: frozenset[str] = frozenset([
        "password", "pass", "secret", "token", "passwd", "pwd",
        "oauth", "s3connection", "aws_secret_access_key",
        "auth_header", "cred",
    ])

    bad_imports: dict[str, dict] = {
        "telnetlib": {"severity": "high", "text": "Use SSH or some other encrypted protocol."},
        "ftplib": {"severity": "high", "text": "Use SSH/SFTP/SCP or some other encrypted protocol."},
        "pickle": {"severity": "low", "text": "Possible security issues with pickle."},
        "cPickle": {"severity": "low", "text": "Possible security issues with cPickle."},
        "subprocess": {"severity": "low", "text": "Possible security issues with subprocess."},
        "xmlrpclib": {
            "severity": "high",
            "text": "Use defused.xmlrpc.monkey_patch() to mitigate remote XML attacks.",
        },
        "wsgiref.handlers.CGIHandler": {"severity": "high", "text": "Avoid use of cgi."},
        "twisted.web.twcgi.CGIScript": {"severity": "high", "text": "Avoid use of cgi."},
        "lxml": {"severity": "low", "text": "Use defusedxml instead."},
        "xml.dom.pulldom": {"severity": "low", "text": "Use defusedxml instead."},
        "xml.dom.minidom": {"severity": "low", "text": "Use defusedxml instead."},
        "xml.dom.expatbuilder": {"severity": "low", "text": "Use defusedxml instead."},
        "xml.sax": {"severity": "low", "text": "Use defusedxml instead."},
        "xml.etree.ElementTree": {"severity": "low", "text": "Use defusedxml instead."},
        "xml.etree.cElementTree": {"severity": "low", "text": "Use defusedxml instead."},
        "mako": {
            "severity": "medium",
            "text": "Mako has no autoescape feature; use proper tags in HTML.",
            "heading": "XSS",
        },
        "mako.template": {
            "severity": "medium",
            "text": "Mako has no autoescape feature; use proper tags in HTML.",
            "heading": "XSS",
        },
    }

    bad_calls: dict[str, dict] = {
        "pickle": {
            "functions": ["loads", "load", "Unpickler"],
            "severity": "medium",
            "text": "Possible security issue with pickle.",
        },
        "cPickle": {
            "functions": ["loads", "load", "Unpickler"],
            "severity": "medium",
            "text": "Possible security issue with pickle.",
        },
        "hashlib": {
            "functions": ["md5"],
            "severity": "medium",
            "text": "MD5 can be cracked; use a stronger hash.",
        },
        "Crypto.Hash": {
            "functions": ["MD2.new", "MD4.new", "MD5.new"],
            "severity": "medium",
            "text": "MD5 can be cracked; use a stronger hash.",
        },
        "cryptography.hazmat.primitives.hashes": {
            "functions": ["MD5"],
            "severity": "medium",
            "text": "MD5 can be cracked; use a stronger hash.",
        },
        "marshal": {
            "functions": ["loads", "load"],
            "severity": "medium",
            "text": "Deserialization with marshal is dangerous.",
        },
        "Crypto.Cipher": {
            "functions": ["ARC2.new", "ARC4.new", "Blowfish.new", "DES.new", "XOR.new"],
            "severity": "high",
            "text": "Use AES instead.",
        },
        "cryptography.hazmat.primitives.ciphers": {
            "functions": ["algorithms.ARC4", "algorithms.BlowFish", "algorithms.IDEA"],
            "severity": "high",
            "text": "Use AES instead.",
        },
        "cryptography.hazmat.primitives.ciphers.modes": {
            "functions": ["ECB"],
            "severity": "medium",
            "text": "ECB has patterns; use CBC instead.",
        },
        "tempfile": {
            "functions": ["mktemp_q"],
            "severity": "medium",
            "text": "mktemp is insecure and deprecated.",
        },
        "django.utils.safestring": {
            "functions": ["mark_safe"],
            "severity": "medium",
            "text": "Possible XSS; avoid mark_safe.",
        },
        "httplib": {
            "functions": ["HTTPSConnection"],
            "severity": "medium",
            "text": "HTTPSConnection does not verify certificates by default.",
        },
        "http.client": {
            "functions": ["HTTPSConnection"],
            "severity": "medium",
            "text": "HTTPSConnection does not verify certificates by default.",
        },
        "six.moves.http_client": {
            "functions": ["HTTPSConnection"],
            "severity": "medium",
            "text": "HTTPSConnection does not verify certificates by default.",
        },
        "random": {
            "functions": ["random", "randrange", "choice", "uniform", "triangular"],
            "severity": "low",
            "text": "Not suitable for cryptographic purposes.",
        },
        "paramiko": {
            "functions": ["exec_command"],
            "severity": "medium",
            "text": "Possible shell injection via Paramiko; sanitize inputs.",
            "heading": "shell-injection",
        },
        "SSHClient": {
            "functions": ["invoke_shell"],
            "severity": "medium",
            "text": "Possible shell injection; sanitize inputs.",
            "heading": "shell-injection",
        },
        "os": {
            "functions": ["system", "popen", "popen2", "popen3", "popen4"],
            "severity": "low",
            "text": "Possible shell injection.",
            "heading": "shell-injection",
        },
        "popen2": {
            "functions": ["popen2", "popen3", "popen4", "Popen3", "Popen4"],
            "severity": "low",
            "text": "Possible shell injection.",
            "heading": "shell-injection",
        },
        "commands": {
            "functions": ["getoutput", "getstatusoutput"],
            "severity": "low",
            "text": "Possible shell injection.",
            "heading": "shell-injection",
        },
        "subprocess": {
            "functions": ["Popen", "call", "check_call", "check_output"],
            "severity": "low",
            "text": "Possible shell injection.",
            "heading": "shell-injection",
        },
        "JSONDecoder": {
            "functions": ["raw_decode"],
            "severity": "medium",
            "text": "JSONDecoder.raw_decode can leak process memory.",
            "heading": "process-memory-read",
        },
    }

    # Flat set of all dangerous function names for quick pre-filtering
    _bad_function_names: frozenset[str] = frozenset(
        fn for entry in bad_calls.values() for fn in entry["functions"]
    )

    # --- per-instance mutable state ---

    def __init__(self) -> None:
        super().__init__()
        self.report: list[dict] = []
        self.filename: str = ""
        self.only_password: bool = False
        # maps local name → {module, name}
        self.fun_module: dict[str, dict] = {}
        # tracks lines already reported for SQL injection (avoid duplicates)
        self.done_line: set[int] = set()

    def set_filename(self, filename: str) -> None:
        self.filename = filename

    def set_only_password(self, only_password: bool) -> None:
        self.only_password = only_password

    def add_to_report(
        self,
        issue: str,
        location: int,
        severity: str,
        confidence: str,
        text: str,
    ) -> None:
        self.report.append({
            "issue": issue,
            "location": f"{self.filename}: {location}",
            "severity": severity,
            "confidence": confidence,
            "text": text,
        })

    # ------------------------------------------------------------------
    # Visitor methods
    # ------------------------------------------------------------------

    @_recursive
    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            if isinstance(target, ast.Name):
                if target.id.lower() in self.usual_suspects:
                    self.add_to_report(
                        "exposed-credentials",
                        target.lineno,
                        "medium",
                        "low",
                        f"Value assigned to {target.id!r}.",
                    )
                if (
                    not self.only_password
                    and target.id == "DEBUG"
                    and isinstance(node.value, ast.Constant)
                    and node.value.value is True
                ):
                    self.add_to_report(
                        "debug-enabled",
                        node.lineno,
                        "medium",
                        "high",
                        "Running with DEBUG=True can be dangerous.",
                    )

        # dict-key assignment: d['password'] = '...'
        if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.Subscript):
                    slice_node = child.slice
                    # Python 3.9+ removes ast.Index wrapper
                    if isinstance(slice_node, ast.Index):
                        slice_node = slice_node.value  # type: ignore[attr-defined]
                    if (
                        isinstance(slice_node, ast.Constant)
                        and isinstance(slice_node.value, str)
                        and slice_node.value.lower() in self.usual_suspects
                    ):
                        self.add_to_report(
                            "exposed-credentials",
                            slice_node.lineno,
                            "medium",
                            "low",
                            f"Value assigned to dict key {slice_node.value!r}.",
                        )

    @_recursive
    def visit_Compare(self, node: ast.Compare) -> None:
        if (
            isinstance(node.left, ast.Name)
            and node.left.id.lower() in self.usual_suspects
            and node.comparators
            and isinstance(node.comparators[0], ast.Constant)
            and isinstance(node.comparators[0].value, str)
        ):
            self.add_to_report(
                "exposed-credentials",
                node.lineno,
                "medium",
                "low",
                f"{node.left.id!r} compared with plain text.",
            )

    @_recursive
    def visit_arguments(self, node: ast.arguments) -> None:
        """Flag function defaults like def login(password='secret')."""
        interesting_name: bool = False
        argument: str = ""

        for child in ast.iter_child_nodes(node):
            if interesting_name and isinstance(child, ast.Constant) and isinstance(child.value, str):
                self.add_to_report(
                    "exposed-credentials",
                    child.lineno,
                    "medium",
                    "low",
                    f"Argument {argument!r} given a hard-coded default.",
                )

            if isinstance(child, ast.Name) and child.id.lower() in self.usual_suspects:
                interesting_name = True
                argument = child.id
            else:
                interesting_name = False

    def visit_keyword(self, node: ast.keyword) -> None:
        if node.arg and node.arg.lower() in self.usual_suspects:
            lineno = getattr(node.value, "lineno", 0)
            self.add_to_report(
                "exposed-credentials",
                lineno,
                "medium",
                "low",
                f"Keyword argument {node.arg!r} given a value.",
            )

    @_recursive
    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            local_name = alias.asname if alias.asname else alias.name
            self.fun_module[local_name] = {"module": alias.name, "name": alias.name}

            if not self.only_password and alias.name in self.bad_imports:
                entry = self.bad_imports[alias.name]
                heading = entry.get("heading") or "bad-import"
                self.add_to_report(
                    heading, node.lineno, entry["severity"], "high", entry["text"]
                )

    @_recursive
    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""

        if not self.only_password and module in self.bad_imports:
            entry = self.bad_imports[module]
            self.add_to_report(
                "bad-import", node.lineno, entry["severity"], "high", entry["text"]
            )

        for alias in node.names:
            local_name = alias.asname if alias.asname else alias.name
            self.fun_module[local_name] = {"module": module, "name": alias.name}

            if not self.only_password and alias.name in self.bad_imports:
                entry = self.bad_imports[alias.name]
                heading = entry.get("heading") or "bad-import"
                self.add_to_report(
                    heading, node.lineno, entry["severity"], "high", entry["text"]
                )

    @_recursive
    def visit_Call(self, node: ast.Call) -> None | bool:
        if self.only_password:
            return None

        if isinstance(node.func, ast.Name):
            func_id = node.func.id

            # Check bad_calls for directly called names
            module_info = self.fun_module.get(func_id, {})
            module = module_info.get("module") or func_id
            if module in self.bad_calls and module_info.get("name") in self._bad_function_names:
                entry = self.bad_calls[module]
                heading = entry.get("heading") or "bad-calls"
                self.add_to_report(
                    heading, node.lineno, entry["severity"], "high", entry["text"]
                )

            # Dynamic import: __import__('bad_module')
            if func_id == "__import__" and node.args:
                first_arg = node.args[0]
                if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                    mod_name = first_arg.value
                    if mod_name in self.bad_imports:
                        entry = self.bad_imports[mod_name]
                        heading = entry.get("heading") or "bad-import"
                        self.add_to_report(
                            heading, node.lineno, entry["severity"], "high", entry["text"]
                        )

            # Jinja2 Environment without autoescape
            if (
                self.fun_module.get(func_id, {}).get("module") == "jinja2"
                and self.fun_module[func_id]["name"] == "Environment"
            ):
                self._check_jinja2_autoescape(node)

        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            value_id = getattr(node.func.value, "id", None)

            # bad_calls via attribute access (e.g. hashlib.md5())
            module = self.fun_module.get(value_id or "", {}).get("module") or value_id or ""
            if module in self.bad_calls:
                entry = self.bad_calls[module]
                qualified = f"{self.fun_module.get(value_id or '', {}).get('name', '')}.{attr}"
                if attr in self._bad_function_names or qualified in self._bad_function_names:
                    heading = entry.get("heading") or "bad-calls"
                    self.add_to_report(
                        heading, node.lineno, entry["severity"], "high", entry["text"]
                    )

            # Flask app.run(debug=True)
            if value_id == "app" and attr == "run":
                for kw in node.keywords:
                    if kw.arg == "debug" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        self.add_to_report(
                            "debug-enabled",
                            node.lineno,
                            "medium",
                            "high",
                            "Running Flask with debug=True is dangerous.",
                        )

            # Jinja2 env.Environment(autoescape=False)
            if (
                self.fun_module.get(value_id or "", {}).get("module") == "jinja2"
                and attr == "Environment"
            ):
                self._check_jinja2_autoescape(node)

            # SQL execute / executemany with multiple args → potential injection
            if attr in ("execute", "executemany") and len(node.args) > 1:
                return False

            # run_as_root
            openstack_modules = ("ceilometer", "cinder", "neutron.agent.linux", "nova")
            if (
                self.fun_module.get(value_id or "", {}).get("module") in openstack_modules
                and self.fun_module.get(value_id or "", {}).get("name") == "utils"
            ):
                for kw in node.keywords:
                    if kw.arg == "run_as_root" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        self.add_to_report(
                            "exec-as-root",
                            node.lineno,
                            "low",
                            "high",
                            "run_as_root=True can be dangerous.",
                        )

        return None

    def _check_jinja2_autoescape(self, node: ast.Call) -> None:
        autoescape_found = False
        for kw in node.keywords:
            if kw.arg == "autoescape":
                autoescape_found = True
                val = kw.value
                # autoescape=False or autoescape=0
                if isinstance(val, ast.Constant) and not val.value:
                    self.add_to_report(
                        "XSS",
                        node.lineno,
                        "high",
                        "high",
                        "autoescape is set to False; this will cause XSS.",
                    )

        if not autoescape_found:
            self.add_to_report(
                "XSS",
                node.lineno,
                "high",
                "high",
                "autoescape defaults to False in Jinja2; set autoescape=True.",
            )

    @_recursive
    def visit_BinOp(self, node: ast.BinOp) -> None:
        """Detect SQL injection via string concatenation."""
        if self.only_password:
            return

        if node.lineno in self.done_line:
            return

        parts: list[str] = []
        left: ast.expr = node
        while isinstance(left, ast.BinOp):
            right = left.right
            if isinstance(right, ast.Constant) and isinstance(right.value, str):
                parts.append(right.value)
            left = left.left
        if isinstance(left, ast.Constant) and isinstance(left.value, str):
            parts.append(left.value)

        query = " ".join(reversed(parts)).replace("  ", "").lower()
        if query and self._looks_like_sql(query):
            self.add_to_report(
                "sql-injection",
                node.lineno,
                "medium",
                "low",
                "Potential SQL injection via string concatenation.",
            )
        self.done_line.add(node.lineno)

    @_recursive
    def visit_Constant(self, node: ast.Constant) -> None:
        """Detect SQL injection in literal strings."""
        if self.only_password:
            return

        if isinstance(node.value, str) and self._looks_like_sql(node.value.lower()):
            self.add_to_report(
                "sql-injection",
                node.lineno,
                "medium",
                "low",
                "Potential SQL injection via string literal.",
            )

    @staticmethod
    def _looks_like_sql(query: str) -> bool:
        return (
            (query.startswith("select ") and " from " in query)
            or query.startswith("insert into")
            or (query.startswith("update ") and " set " in query)
            or query.startswith("delete from ")
        )

    @_recursive
    def visit_Module(self, node: ast.Module) -> None:
        pass

    @_recursive
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if self.only_password:
            return
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Name) and decorator.id == "csrf_exempt":
                self.add_to_report(
                    "csrf",
                    node.lineno,
                    "medium",
                    "high",
                    "csrf_exempt disables CSRF protection.",
                )

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    @_recursive
    def generic_visit(self, node: ast.AST) -> None:
        pass
