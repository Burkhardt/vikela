"""RAI026 checks the storage provider too. Only analyze source, never import it."""
import ast
from collections import ChainMap

_SUFFIXES = (".pit", "master.flag", ".pit.lock", ".flag.lock", ".cava-claim")
_TARGETS = {"pit_path", "pit_file", "canonical_file", "master_flag", "master_flag_file"}
_LOCKS = {"FileLock", "SoftFileLock", "InterProcessLock", "flock", "lockf", "locking", "lock", "Lock"}


class _Coordination(ast.NodeVisitor):
	def __init__(self):
		self.bindings = ChainMap()
		self.claim = False
		self.hits = []

	def target(self, node):
		if isinstance(node, ast.Name):
			return self.bindings.get(node.id, node.id.lower() in _TARGETS)
		if isinstance(node, ast.Attribute):
			return node.attr.lower() in _TARGETS or self.target(node.value)
		if isinstance(node, ast.Constant) and isinstance(node.value, str):
			return node.value.lower().endswith(_SUFFIXES)
		if isinstance(node, ast.JoinedStr):
			return bool(node.values) and self.target(node.values[-1])
		if isinstance(node, ast.BinOp):
			return self.target(node.right)
		if isinstance(node, ast.Call):
			return self.target(node.func) or any(self.target(arg) for arg in node.args)
		return False

	def visit_FunctionDef(self, node):
		parent = self.claim
		self.claim = node.name in {"try_acquire_master", "_claim_available_ticket", "_return_claim"}
		self.bindings = self.bindings.new_child()
		for arg in [*node.args.args, *node.args.posonlyargs, *node.args.kwonlyargs]:
			self.bindings[arg.arg] = arg.arg.lower() in _TARGETS
		self.generic_visit(node)
		self.bindings = self.bindings.parents
		self.claim = parent

	visit_AsyncFunctionDef = visit_FunctionDef

	def visit_Assign(self, node):
		self.generic_visit(node)
		for target in node.targets:
			if isinstance(target, ast.Name):
				self.bindings[target.id] = self.target(node.value)

	def visit_AnnAssign(self, node):
		self.generic_visit(node)
		if isinstance(node.target, ast.Name) and node.value:
			self.bindings[node.target.id] = self.target(node.value)

	def visit_With(self, node):
		for item in node.items:
			self.visit(item.context_expr)
			if isinstance(item.optional_vars, ast.Name):
				self.bindings[item.optional_vars.id] = self.target(item.context_expr)
		for statement in node.body:
			self.visit(statement)

	visit_AsyncWith = visit_With

	def visit_Call(self, node):
		fn = getattr(node.func, "attr", getattr(node.func, "id", ""))
		receiver = getattr(node.func, "value", None)
		args = [*node.args, *(kw.value for kw in node.keywords)]
		target = self.target(receiver) or any(self.target(arg) for arg in args)
		exclusive = any(isinstance(a, ast.Constant) and a.value in ("x", "xb", "xt", "x+", "x+b", "xb+")
			for a in args) or any(isinstance(n, ast.Attribute) and n.attr == "O_EXCL" for n in ast.walk(node))
		if ((fn in _LOCKS and (target or self.claim and fn != "Lock"))
				or (fn == "open" and exclusive and (target or self.claim))
				or (fn in {"replace", "rename", "move", "safe_write_sibling_tmp", "write_new_durable"} and target)):
			self.hits.append((node, "JsonPit files must not be locked, guarded by a claim file or swapped"))
		self.generic_visit(node)


def coordination_findings(tree):
	check = _Coordination()
	check.visit(tree)
	return check.hits
