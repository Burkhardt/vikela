"""Recognize manual ItemTree naming without importing the inspected code."""
import ast

_IDS = {"itemid", "sourceitemid", "targetitemid"}
_SINKS = {"ItemTreePath", "ImageTreeFile", "ImageFile", "RaiFile"}
_DELIMITERS = {"split", "rsplit", "partition", "rpartition", "find", "rfind", "index", "rindex"}


def _name(node):
	return getattr(node, "id", getattr(node, "attr", ""))


def _is_id(node):
	return _name(node).replace("_", "").lower() in _IDS


def _delimiter(node):
	return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
		and node.func.attr in _DELIMITERS and node.args
		and isinstance(node.args[0], ast.Constant) and node.args[0].value in {"_", "."})


def _regex(node):
	return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
		and _name(node.func.value) in {"re", "regex"}
		and node.func.attr in {"match", "fullmatch", "search", "split", "sub"})


def _composed(node):
	if isinstance(node, ast.JoinedStr):
		return any(isinstance(v, ast.Constant) and v.value == "_" for v in node.values)
	if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
		return any(isinstance(v, ast.Constant) and v.value == "_" for v in (node.left, node.right))
	return False


class _Visitor(ast.NodeVisitor):
	def __init__(self):
		self.values = {}
		self.bindings = {}
		self.results = {}

	def visit_FunctionDef(self, node):
		outer = self.values
		self.values = {}
		for stmt in node.body:
			self.visit(stmt)
		self.values = outer

	visit_AsyncFunctionDef = visit_FunctionDef
	visit_ClassDef = visit_FunctionDef

	def visit_Name(self, node):
		if isinstance(node.ctx, ast.Load) and node.id in self.values:
			self.bindings[node] = self.values[node.id]

	def visit_Assign(self, node):
		self.visit(node.value)
		for target in node.targets:
			if isinstance(target, ast.Name):
				self.values[target.id] = node.value

	def visit_AnnAssign(self, node):
		if node.value:
			self.visit(node.value)
			if isinstance(node.target, ast.Name):
				self.values[node.target.id] = node.value

	def inspect_name(self, node, seen):
		if node in seen or len(seen) >= 64:
			return
		seen.add(node)
		if node in self.bindings:
			self.inspect_name(self.bindings[node], seen)
		elif _composed(node):
			self.results.setdefault(node, "Hand-composed ItemTree stem")
		elif _delimiter(node) or _regex(node) or isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
			self.results.setdefault(node, "Manual parsing feeds an ItemTree name")
		elif isinstance(node, ast.Subscript):
			self.inspect_name(node.value, seen)
		elif isinstance(node, ast.Attribute):
			self.inspect_name(node.value, seen)
		elif isinstance(node, ast.BinOp):
			self.inspect_name(node.left, seen)
			self.inspect_name(node.right, seen)
		elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
			self.inspect_name(node.func.value, seen)

	def visit_Call(self, node):
		self.generic_visit(node)
		kind = _name(node.func)
		if kind in _SINKS:
			index = 1 if len(node.args) > 1 else 0
			if kind == "ItemTreePath" and len(node.args) >= 4:
				index = 2
			if node.args:
				self.inspect_name(node.args[index], set())
			for kw in node.keywords:
				if kw.arg in {"name", "file", "filename", "item_id", "itemId", "item_name"}:
					self.inspect_name(kw.value, set())
		elif ((_delimiter(node) and _is_id(node.func.value)) or
			(_regex(node) and any(map(_is_id, node.args)))):
			self.results[node] = "Manual ItemId parsing"

	def visit_Subscript(self, node):
		if (_is_id(node.value) and isinstance(node.slice, ast.Slice)
			and any(isinstance(bound, ast.Constant) and bound.value in {8, 10}
				for bound in (node.slice.lower, node.slice.upper))):
			self.results[node] = "Hard-coded ItemTree prefix length"
		self.generic_visit(node)

	def visit_BinOp(self, node):
		if _composed(node) and _is_id(node.left):
			self.results[node] = "Hand-composed ItemTree stem"
		self.generic_visit(node)

	def visit_JoinedStr(self, node):
		if _composed(node) and any(isinstance(v, ast.FormattedValue) and _is_id(v.value) for v in node.values):
			self.results[node] = "Hand-composed ItemTree stem"
		self.generic_visit(node)


def item_tree_findings(tree):
	visitor = _Visitor()
	visitor.visit(tree)
	return visitor.results.items()
