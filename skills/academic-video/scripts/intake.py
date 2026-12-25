"""Build or verify a local source index without importing the supplied model."""

import argparse
import ast
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tokenize


SKIP_DIRS = {"__pycache__", "venv", "node_modules", "build", "dist", "site-packages"}
MISSING = {"", "na", "n/a", "nan", "null", "none"}
MAX_BYTES = 128 * 1024 * 1024


def code_files(root):
    """Use a stable relative name for directory inputs. Do not follow links."""
    if root.is_file():
        if root.suffix.lower() != ".py":
            raise ValueError(f"{root.name} 只支持 Python 源码 .py")
        yield root, root.name
        return
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"{root.name} 需要常规文件或本地代码目录")

    def raise_error(exc):
        raise exc

    count = 0
    for base, dirs, files in os.walk(root, onerror=raise_error):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in SKIP_DIRS
            and not d.startswith(".")
            and not (Path(base) / d).is_symlink()
            and not getattr(Path(base) / d, "is_junction", lambda: False)()
        )
        for name in sorted(files):
            path = Path(base) / name
            if (
                name.startswith(".")
                or path.suffix.lower() != ".py"
                or path.is_symlink()
            ):
                continue
            count += 1
            yield path, path.relative_to(root).as_posix()
    if not count:
        raise ValueError(f"{root.name} 未找到 Python 源码")


def segments(raw, source, encoding, full_text, warnings):
    """Retain printed page or line locations even when excerpts are clipped."""
    sid = source["id"]
    suffix = Path(source["file"]).suffix.lower()
    items = []

    def add(ref, text, **locator):
        text = text.strip()
        excerpt = text if full_text else text[:500]
        items.append(
            {
                "ref": f"{sid}:{ref}",
                **locator,
                "text": excerpt,
                "truncated": len(text) > len(excerpt),
            }
        )

    if suffix == ".pdf":
        try:
            import pypdf
        except ImportError as exc:
            raise ValueError("PDF 需要 pypdf，请先安装或提供 Markdown 正文") from exc
        source["reader"] = f"pypdf {pypdf.__version__}"
        doc = pypdf.PdfReader(io.BytesIO(raw))
        if doc.is_encrypted:
            raise ValueError("请提供可直接读取的 PDF 或导出的正文")
        for i, page in enumerate(doc.pages, start=1):
            text = page.extract_text() or ""
            if not text.strip():
                warnings.append(f"{sid}:p{i} 未提取到文字，需核对原图或 OCR")
            add(f"p{i}", text, page=i)
    elif suffix in {".txt", ".md", ".tex"}:
        source["encoding"] = encoding
        paragraph = []
        for i, line in enumerate(raw.decode(encoding).splitlines() + [""], start=1):
            if line.strip():
                paragraph.append(line)
            elif paragraph:
                add(
                    f"s{len(items) + 1}",
                    "\n".join(paragraph),
                    start=i - len(paragraph),
                    end=i - 1,
                )
                paragraph.clear()
    else:
        raise ValueError("论文须为 .pdf、.md、.txt 或 .tex")
    if not items:
        raise ValueError("论文没有可索引的页面或段落")
    source["segments"] = items


def symbols(raw, source):
    """Find nested definitions statically, respecting Python encoding declarations."""
    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    tree = ast.parse(raw.decode(encoding), filename=source["file"])
    result = []

    def walk(root, prefix=""):
        for node in ast.iter_child_nodes(root):
            scope = prefix
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = prefix + node.name
                first = min([node.lineno] + [d.lineno for d in node.decorator_list])
                result.append(
                    {
                        "ref": f"{source['id']}:L{first}-L{node.end_lineno}",
                        "name": name,
                        "kind": type(node).__name__,
                        "start": first,
                        "end": node.end_lineno,
                    }
                )
                scope = name + "."
            walk(node, scope)

    walk(tree)
    source.update(encoding=encoding, symbols=sorted(result, key=lambda v: v["start"]))


def table(raw, source, encoding, warnings):
    """Summarize columns without exporting individual records or guessing units."""
    sid = source["id"]
    if Path(source["file"]).suffix.lower() != ".csv":
        raise ValueError("实验表请提供逗号分隔的 CSV")
    rows = csv.reader(
        io.TextIOWrapper(io.BytesIO(raw), encoding=encoding, newline=""), strict=True
    )
    headers = [h.strip() for h in next(rows, [])]
    if not headers or not all(headers) or len(headers) != len(set(headers)):
        raise ValueError("表头为空、字段名缺失或重复")
    columns = [
        {"name": name, "numeric": 0, "missing": 0, "text": 0, "nonfinite": 0}
        for name in headers
    ]
    n = 0
    for n, row in enumerate(rows, start=1):
        if len(row) != len(headers):
            raise ValueError(f"r{n} 有 {len(row)} 列，表头有 {len(headers)} 列")
        for cell, col in zip(row, columns):
            if cell.strip().lower() in MISSING:
                col["missing"] += 1
                continue
            try:
                value = float(cell)
            except ValueError:
                col["text"] += 1
                continue
            if not math.isfinite(value):
                col["nonfinite"] += 1
                continue
            col["numeric"] += 1
            if "min" not in col or value < col["min"]:
                col.update(min=value, min_record=n)
            if "max" not in col or value > col["max"]:
                col.update(max=value, max_record=n)
    if not n:
        raise ValueError("CSV 只有表头，没有数据记录")
    for col in columns:
        name = col["name"]
        if col["missing"] or col["nonfinite"] or (col["text"] and col["numeric"]):
            warnings.append(f"{sid}/{name} 有缺失、非有限值或混合类型，需核对再使用")
    source.update(encoding=encoding, records=n, columns=columns)


def inputs(args):
    for path in args.paper:
        yield "paper", path, path.name
    for root in args.code:
        for path, name in code_files(root):
            yield "code", path, name
    for path in args.data:
        yield "data", path, path.name


def build_index(args):
    sources, warnings = [], []
    counts = {"paper": 0, "code": 0, "data": 0}
    seen = set()
    for kind, path, name in inputs(args):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{name} 需要常规文件")
        key = (kind, path.resolve())
        if key in seen:
            continue
        seen.add(key)
        counts[kind] += 1
        sid = kind[0].upper() + str(counts[kind])
        if path.stat().st_size > MAX_BYTES:
            raise ValueError(f"{name} 超过 128 MiB，请先分片或提供节选")
        raw = path.read_bytes()
        source = {
            "id": sid,
            "kind": kind,
            "file": name,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        try:
            if kind == "paper":
                segments(raw, source, args.encoding, args.full_text, warnings)
            elif kind == "code":
                symbols(raw, source)
            else:
                table(raw, source, args.encoding, warnings)
        except Exception as exc:
            raise ValueError(f"{sid} {name} — {exc}") from exc
        sources.append(source)
    if not sources:
        raise ValueError("请提供 --paper、--code 或 --data 中至少一种")
    return {"schema_version": 1, "sources": sources, "warnings": warnings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for kind in ("paper", "code", "data"):
        parser.add_argument(f"--{kind}", type=Path, action="append", default=[])
    parser.add_argument("--encoding", default="utf-8-sig", help="CSV 和文本论文编码")
    parser.add_argument(
        "--full-text", action="store_true", help="保留论文每段或每页全文"
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="写入此目录下的 sources.json")
    target.add_argument(
        "--verify", type=Path, help="重建索引并与已有 sources.json 比较"
    )
    args = parser.parse_args(argv)
    try:
        index = build_index(args)
        if args.verify:
            original = json.loads(args.verify.read_text(encoding="utf-8"))
            if original != index:
                raise ValueError("索引不一致，请复查原件、顺序、提取选项和解析器版本")
            print("OK: source index matches")
        else:
            path = args.out / "sources.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(index, ensure_ascii=False, indent=2, allow_nan=False)
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(text + "\n")
            print(
                f"{path} ({len(index['sources'])} sources, {len(index['warnings'])} warnings)"
            )
        return 0
    except (ValueError, OSError, LookupError) as exc:
        print(f"intake: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
