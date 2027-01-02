#!/usr/bin/env python3
"""Compare README.md and docs/ with the source of ovoscope. Reads files only.

Checks:
  * each ``python`` block parses, each name it imports from ovoscope exists,
    and each keyword argument of a call to such a name is accepted;
  * each table that follows ``<!-- check: KIND TARGET -->`` mirrors the source;
  * each link with an anchor points at a heading.

Exits 1 on a difference.
"""
import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ovoscope"

# a callable that passes its **kwargs on to another one
FORWARDS = {
    "get_minicroft": "MiniCroft",
    "get_m2v_minicroft": "get_minicroft",
    "get_prototype_minicroft": "get_m2v_minicroft",
    "End2EndTest.from_message": "get_minicroft",
}
# defaults that the source writes as a private sentinel
ALIASES = {"DEFAULT_PIPELINE_UNSET": "LEAN_DEFAULT_PIPELINE"}
# attributes that a base class outside this package sets (SkillManager of ovos-core)
INHERITED = {"ovoscope:MiniCroft": {"bus"}}

errors = []
counts = {"blocks": 0, "imports": 0, "calls": 0, "rows": 0, "links": 0}


def module_path(module):
    parts = module.split(".")[1:]
    return PACKAGE.joinpath(*parts).with_suffix(".py") if parts else PACKAGE / "__init__.py"


_trees = {}


def tree(module):
    if module not in _trees:
        path = module_path(module)
        _trees[module] = ast.parse(path.read_text()) if path.is_file() else None
    return _trees[module]


def top_level(node):
    """Statements of a module, with the bodies of its try and if blocks."""
    for child in node.body:
        yield child
        if isinstance(child, (ast.Try, ast.If)):
            yield from top_level(child)


def lookup(module, name):
    """(module, node) that defines ``name``, or None."""
    mod_tree = tree(module)
    if mod_tree is None:
        return None
    for node in top_level(mod_tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name:
            return module, node
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return module, node
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == name:
            return module, node
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if (alias.asname or alias.name) == name:
                    if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("ovoscope"):
                        return lookup(node.module, alias.name)
                    return module, node
    return None


def is_dataclass(node):
    return any("dataclass" in ast.unparse(d) for d in node.decorator_list)


def bases(module, cls):
    for base in cls.bases:
        found = lookup(module, ast.unparse(base))
        if found and isinstance(found[1], ast.ClassDef):
            yield found


def field_default(value):
    if value is None:
        return "required"
    if isinstance(value, ast.Call) and ast.unparse(value.func).endswith("field"):
        kw = {k.arg: k.value for k in value.keywords}
        if "default" in kw:
            return ast.unparse(kw["default"])
        if "default_factory" in kw:
            factory = kw["default_factory"]
            if isinstance(factory, ast.Lambda):
                return ast.unparse(factory.body)
            return {"list": "[]", "dict": "{}"}.get(ast.unparse(factory), "*computed*")
        return "required"
    return ast.unparse(value)


def signature(module, node):
    """({parameter: default}, accepts any keyword) of a function or class."""
    if isinstance(node, ast.FunctionDef):
        args = node.args
        positional = args.posonlyargs + args.args
        defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults
        pairs = list(zip(positional, defaults)) + list(zip(args.kwonlyargs, args.kw_defaults))
        params = {a.arg: "required" if d is None else ast.unparse(d)
                  for a, d in pairs if a.arg not in ("self", "cls")}
        return params, args.kwarg is not None
    if is_dataclass(node):
        params = {}
        for stmt in node.body:
            if not isinstance(stmt, ast.AnnAssign) or stmt.target.id.startswith("_"):
                continue
            if stmt.value is not None and "init=False" in ast.unparse(stmt.value):
                continue
            params[stmt.target.id] = field_default(stmt.value)
        return params, False
    for stmt in node.body:
        if isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__":
            return signature(module, stmt)
    for base_module, base in bases(module, node):
        return signature(base_module, base)
    return {}, bool(node.bases)


def members(module, cls):
    found = {}
    for base_module, base in bases(module, cls):
        found.update(members(base_module, base))
    for stmt in cls.body:
        if isinstance(stmt, ast.FunctionDef):
            found[stmt.name] = stmt
            for sub in ast.walk(stmt):
                if isinstance(sub, ast.Attribute) and ast.unparse(sub.value) == "self" \
                        and isinstance(sub.ctx, ast.Store):
                    found.setdefault(sub.attr, sub)
        elif isinstance(stmt, ast.AnnAssign):
            found[stmt.target.id] = stmt.value
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                found[target.id] = stmt.value
    return found


def target(spec):
    module, _, name = spec.partition(":")
    module = module if module == "ovoscope" else f"ovoscope.{module}"
    found = lookup(module, name)
    if not found:
        errors.append(f"check target {spec} does not exist")
    return found


def argparse_flags():
    """{subcommand: {flag or positional: default}} of the two console scripts."""
    out = {"setup": {}}
    for path in (PACKAGE / "cli.py", PACKAGE / "setup_skill.py"):
        names = {"parser": "setup"} if path.name == "setup_skill.py" else {}
        calls = sorted((n for n in ast.walk(ast.parse(path.read_text()))
                        if isinstance(n, (ast.Assign, ast.Call))), key=lambda n: n.lineno)
        for node in calls:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) \
                    and ast.unparse(node.value.func).endswith(".add_parser"):
                names[node.targets[0].id] = node.value.args[0].value
                out[node.value.args[0].value] = {}
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr == "add_argument":
                command = names.get(ast.unparse(node.func.value))
                if not command:
                    continue
                flag = node.args[0].value
                kw = {k.arg: k.value for k in node.keywords}
                action = kw["action"].value if "action" in kw else None
                nargs = kw["nargs"].value if "nargs" in kw else None
                required = "required" in kw and kw["required"].value
                if required or (not flag.startswith("-") and nargs != "*"):
                    default = "required"
                elif action == "store_true":
                    default = "False"
                else:
                    default = ast.unparse(kw["default"]) if "default" in kw else "None"
                out[command][flag] = default
    return out


def pytest_options():
    """{option or ini name: default} that the pytest plugin adds."""
    out = {}
    for node in ast.walk(tree("ovoscope.pytest_plugin")):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in ("addoption", "addini"):
            kw = {k.arg: k.value for k in node.keywords}
            default = ast.unparse(kw["default"]) if "default" in kw else "None"
            out[node.args[0].value] = default
    return out


def same_default(cell, source):
    source = ALIASES.get(source, source)
    cell = cell.strip().strip("`*").strip()
    if cell == source:
        return True
    try:
        value = ast.literal_eval(source)
        if isinstance(value, str) and cell == value:
            return True
        return ast.literal_eval(cell) == value
    except (ValueError, SyntaxError):
        pass
    try:  # an expression such as b"0" * 8
        return ast.dump(ast.parse(cell, mode="eval")) == ast.dump(ast.parse(source, mode="eval"))
    except SyntaxError:
        return False


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def marked_tables(text):
    """Yield (kind, target, rows) for each marked table."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        mark = re.fullmatch(r"<!-- check: (\S+)(?: (\S+))? -->", line.strip())
        if not mark:
            continue
        rows, j = [], i + 1
        while j < len(lines) and not lines[j].startswith("|"):
            j += 1
        j += 2  # header and rule
        while j < len(lines) and lines[j].startswith("|"):
            rows.append(cells(lines[j]))
            j += 1
        yield mark.group(1), mark.group(2), rows


def code_name(cell):
    """The name in the first cell: `name`, `name(a, b)`."""
    found = re.match(r"`([^`(]+)", cell)
    return found.group(1).strip() if found else cell


def check_tables(pages):
    wanted = {}  # (page, kind, target) -> [rows]
    for page, text in pages.items():
        for kind, spec, rows in marked_tables(text):
            if not rows:
                errors.append(f"{page}: empty table for check: {kind} {spec}")
            wanted.setdefault((page, kind, spec), []).extend(rows)

    options_seen = set()
    for (page, kind, spec), rows in wanted.items():
        counts["rows"] += len(rows)
        where = f"{page}: {kind} {spec or ''}".strip()
        names = [code_name(r[0]) for r in rows]
        if kind in ("params", "attrs"):
            found = target(spec)
            if not found:
                continue
            if kind == "params":
                source = signature(*found)[0]
                for missing in sorted(set(source) - set(names)):
                    errors.append(f"{where}: parameter {missing} is not in the table")
            else:
                source = {k: ast.unparse(v) for k, v in members(*found).items()
                          if isinstance(v, ast.expr)}
            compare(where, rows, names, source)
        elif kind == "flags":
            source = argparse_flags().get(spec, {})
            for missing in sorted(set(source) - set(names)):
                errors.append(f"{where}: flag {missing} is not in the table")
            compare(where, rows, names, source)
        elif kind == "pytest-options":
            options_seen.update(names)
            compare(where, rows, names, pytest_options())
        elif kind == "members":
            found = target(spec)
            if not found:
                continue
            known = set(members(*found)) | INHERITED.get(spec, set())
            for name in names:
                if name not in known:
                    errors.append(f"{where}: {name} is not a member")
        elif kind == "constants":
            for name, row in zip(names, rows):
                found = lookup("ovoscope", name)
                if not found:
                    errors.append(f"{where}: {name} does not exist")
                    continue
                listed = re.findall(r"`([^`]+)`", row[1])
                value = constant(name)
                if listed != value:
                    errors.append(f"{where}: {name} is {value}, the page has {listed}")
        elif kind in ("extras", "scripts"):
            project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
            source = project["optional-dependencies" if kind == "extras" else "scripts"]
            for name, row in zip(names, rows):
                listed = re.findall(r"`([^`]+)`", row[1])
                expect = source.get(name)
                expect = [expect] if isinstance(expect, str) else expect
                if listed != expect:
                    errors.append(f"{where}: {name} is {expect}, the page has {listed}")
        else:
            errors.append(f"{where}: unknown check")
    if options_seen:
        for missing in sorted(set(pytest_options()) - options_seen):
            errors.append(f"pytest option {missing} is in no table")


def compare(where, rows, names, source):
    for name, row in zip(names, rows):
        if name not in source:
            errors.append(f"{where}: {name} is not in the source")
        elif not same_default(row[1], source[name]):
            errors.append(f"{where}: default of {name} is {source[name]}, the page has {row[1]}")


def constant(name):
    """The value of a list or str constant of ovoscope/__init__.py."""
    module, node = lookup("ovoscope", name)

    def evaluate(expr):
        if isinstance(expr, ast.Name):
            return constant(expr.id)
        if isinstance(expr, ast.BinOp):
            return evaluate(expr.left) + evaluate(expr.right)
        if isinstance(expr, ast.List):
            return [evaluate(e) for e in expr.elts]
        if isinstance(expr, ast.Call):  # both_spellings([...]), list(...)
            return evaluate(expr.args[0])
        return ast.literal_eval(expr)

    value = evaluate(node.value)
    return value if isinstance(value, list) else [value]


def check_call(where, call, imported):
    func = call.func
    if isinstance(func, ast.Name) and func.id in imported:
        label, (module, node) = func.id, imported[func.id]
    elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in imported:
        module, cls = imported[func.value.id]
        if not isinstance(cls, ast.ClassDef):
            return
        node = members(module, cls).get(func.attr)
        label = f"{func.value.id}.{func.attr}"
        if not isinstance(node, ast.FunctionDef):
            errors.append(f"{where}: {label} is not a method")
            return
    else:
        return
    if not isinstance(node, (ast.ClassDef, ast.FunctionDef)):
        return
    counts["calls"] += 1
    params, open_ended = signature(module, node)
    allowed, next_name = set(params), label
    while open_ended and next_name in FORWARDS:
        next_name = FORWARDS[next_name]
        more, open_ended = signature(*lookup("ovoscope", next_name))
        allowed |= set(more)
        open_ended = next_name in FORWARDS
    if open_ended:
        return
    for keyword in call.keywords:
        if keyword.arg and keyword.arg not in allowed:
            errors.append(f"{where}: {label}() has no argument {keyword.arg}")


def check_python(pages):
    for page, text in pages.items():
        imported = {}
        for match in re.finditer(r"^```python\n(.*?)^```", text, re.S | re.M):
            counts["blocks"] += 1
            where = f"{page}:{text.count(chr(10), 0, match.start()) + 1}"
            try:
                block = ast.parse(match.group(1))
            except SyntaxError as exc:
                errors.append(f"{where}: block does not parse: {exc.msg}")
                continue
            for node in ast.walk(block):
                if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "ovoscope":
                    for alias in node.names:
                        counts["imports"] += 1
                        found = lookup(node.module, alias.name)
                        if found:
                            imported[alias.asname or alias.name] = found
                        else:
                            errors.append(f"{where}: {node.module} has no {alias.name}")
            for node in ast.walk(block):
                if isinstance(node, ast.Call):
                    check_call(where, node, imported)


def anchors(text):
    text = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-")
            for h in re.findall(r"^#{1,6} (.+?)\s*$", text, re.M)}


def check_anchors(pages):
    for page, text in pages.items():
        for link in re.findall(r"\]\(([^)\s]*#[^)\s]+)\)", text):
            if "://" in link:
                continue
            counts["links"] += 1
            file, _, anchor = link.partition("#")
            path = (ROOT / page).parent / file if file else ROOT / page
            if not path.is_file() or anchor not in anchors(path.read_text()):
                errors.append(f"{page}: no heading for {link}")


def main():
    files = [ROOT / "README.md", ROOT / "AGENTS.md", *sorted((ROOT / "docs").glob("*.md"))]
    pages = {str(f.relative_to(ROOT)): f.read_text() for f in files if f.is_file()}
    check_python(pages)
    check_tables(pages)
    check_anchors(pages)
    for error in errors:
        print(error)
    print(f"pages: {len(pages)}, python blocks: {counts['blocks']}, imports: {counts['imports']}, "
          f"calls: {counts['calls']}, table rows: {counts['rows']}, anchors: {counts['links']}, "
          f"differences: {len(errors)}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
