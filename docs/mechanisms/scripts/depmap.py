"""خريطةُ الاعتماديات الفعلية في brain.py بالشجرة النحوية (AST) لا بالبحث النصّي.

لكل دالّةٍ في Zubair: أيُّ فصٍّ تُنادي، وأيُّ فصٍّ تقرأ حالَه، ومن يُغذّي من (قيمةٌ خرجت من فصٍّ ودخلت نداءَ فصٍّ آخر
في الدالّة نفسها، بتتبّع المتغيّرات المحلية طبقةً بعد طبقة). ثم استيرادُ الوحدات بعضِها بعضاً داخل brain/.
"""
import ast
import json
import sys
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
out = open(sys.argv[2], "w", encoding="utf-8")
brain = root / "zubair" / "brain" / "brain.py"
tree = ast.parse(brain.read_text(encoding="utf-8"))

zubair = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Zubair")
init = next(n for n in zubair.body if isinstance(n, ast.FunctionDef) and n.name == "__init__")
LOBES = []
for node in ast.walk(init):
    if isinstance(node, ast.Assign) and len(node.targets) == 1:
        t = node.targets[0]
        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and not t.attr.startswith("_"):
            if isinstance(node.value, ast.Call):
                LOBES.append(t.attr)
    if isinstance(node, ast.AnnAssign):
        t = node.target
        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self" and not t.attr.startswith("_"):
            if isinstance(node.value, ast.Call):
                LOBES.append(t.attr)
LOBES = sorted(set(LOBES))
print("lobes:", LOBES, file=out)


def lobe_of(node):
    """إن كان التعبيرُ self.<فص>… أعاد اسمَ الفص."""
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        if isinstance(node, ast.Call):
            node = node.func
            continue
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self" and node.attr in LOBES:
            return node.attr
        node = node.value
    return None


def lobes_in(node, tags):
    found = set()
    for sub in ast.walk(node):
        lb = lobe_of(sub) if isinstance(sub, (ast.Attribute, ast.Call, ast.Subscript)) else None
        if lb:
            found.add(lb)
        if isinstance(sub, ast.Name) and sub.id in tags:
            found |= tags[sub.id]
    return found


calls = defaultdict(lambda: defaultdict(int))      # method -> lobe -> n
feeds = defaultdict(lambda: defaultdict(set))       # src lobe -> dst lobe -> {methods}
aggregate = {}
methods = [n for n in zubair.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
method_names = {m.name for m in methods}
self_calls = defaultdict(set)

for m in methods:
    tags: dict[str, set] = {}
    # ترتيبُ المصدر: نمشي العبارات بالترتيب فتُعرَف المتغيّراتُ قبل استعمالها (تقريبٌ بطبقةٍ واحدة لكل مرور)
    for _ in range(2):
        for node in ast.walk(m):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                value = node.value
                if value is None:
                    continue
                src = lobes_in(value, tags)
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    for name in ast.walk(t):
                        if isinstance(name, ast.Name) and src:
                            tags.setdefault(name.id, set()).update(src)
            if isinstance(node, (ast.For, ast.comprehension)):
                src = lobes_in(node.iter, tags)
                for name in ast.walk(node.target):
                    if isinstance(name, ast.Name) and src:
                        tags.setdefault(name.id, set()).update(src)
    for node in ast.walk(m):
        if isinstance(node, ast.Call):
            dst = None
            f = node.func
            if isinstance(f, ast.Attribute):
                dst = lobe_of(f.value) if not (isinstance(f.value, ast.Name) and f.value.id == "self") else None
                if isinstance(f.value, ast.Name) and f.value.id == "self" and f.attr in method_names:
                    self_calls[m.name].add(f.attr)
            if dst:
                calls[m.name][dst] += 1
                srcs = set()
                for a in list(node.args) + [k.value for k in node.keywords]:
                    srcs |= lobes_in(a, tags)
                if len(srcs) > 6:
                    aggregate[(m.name, dst, ast.unparse(f)[:60])] = len(srcs)
                    continue
                for s in srcs - {dst}:
                    feeds[s][dst].add(m.name)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            lb = lobe_of(node)
            if lb and not (isinstance(node.value, ast.Name)):
                calls[m.name][lb] += 0  # تسجيلُ القراءة ولو بلا نداء

print("\n# الفصُّ ← الدوالُّ في Zubair التي تمسّه (عددُ المواضع)", file=out)
by_lobe = defaultdict(dict)
for meth, d in calls.items():
    for lb, n in d.items():
        by_lobe[lb][meth] = n
for lb in LOBES:
    ms = by_lobe.get(lb, {})
    print(f"{lb:18s} {len(ms):3d} دالّة: " + ", ".join(sorted(ms)), file=out)

print("\n# من يُغذّي من (خرجُ فصٍّ دخل نداءَ فصٍّ آخر عبر brain.py)", file=out)
edges = []
for s, d in feeds.items():
    for t, ms in d.items():
        edges.append((len(ms), s, t, sorted(ms)))
for n, s, t, ms in sorted(edges, reverse=True):
    print(f"{s:18s} -> {t:18s} {n:2d}  [{', '.join(ms[:8])}{' …' if len(ms) > 8 else ''}]", file=out)

print("\n# نداءاتٌ تجمع خرجَ أكثر من ستة فصوص (أثرٌ أو ناتجٌ مجمَّع)", file=out)
for (meth, dst, fn), n in sorted(aggregate.items()):
    print(f"{meth}: {fn}  ({n} فصّاً)", file=out)
# مسارُ الرسالة: الدوالُّ التي تبلغها hear/judge/judge_from_reply/sleep تعدّياً
PERSIST = {"save", "_snapshot", "serialize", "_apply", "_restore", "adopt", "flush", "_load", "clone_of"}
def reach(start):
    seen, stack = set(), [start]
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        stack.extend(c for c in self_calls.get(x, ()) if c not in PERSIST)
    return seen

for entry in ("hear", "judge_from_reply", "judge", "sleep", "will_act", "review_self", "feel", "listen"):
    if entry not in method_names:
        continue
    r = reach(entry)
    touched = set()
    for meth in r:
        touched |= set(calls.get(meth, {}))
    print(f"\n# {entry}: يبلغ {len(r)} دالّة و{len(touched)} فصّاً: " + ", ".join(sorted(touched)), file=out)
    print("   لا يمسّ: " + ", ".join(sorted(set(LOBES) - touched)), file=out)

# الاستيرادُ بين وحدات brain/ (هل يستورد فصٌّ فصّاً؟)
print("\n# الاستيراد بين وحدات brain/lobes و brain/core و brain/nervous", file=out)
for sub in ("lobes", "core", "nervous"):
    for py in sorted((root / "zubair" / "brain" / sub).glob("*.py")):
        t = ast.parse(py.read_text(encoding="utf-8"))
        deps = set()
        for n in ast.walk(t):
            if isinstance(n, ast.ImportFrom) and n.module:
                mod = n.module
                if n.level:  # نسبيّ
                    mod = ("." * n.level) + mod
                if "lobes" in mod or "nervous" in mod or (sub == "lobes" and "core" in mod) or mod.startswith("."):
                    deps.add(mod + ":" + ",".join(a.name for a in n.names))
        lobe_deps = sorted(d for d in deps if "lobes" in d or (sub == "lobes" and d.startswith(".") and "core" not in d))
        if sub == "lobes" and lobe_deps:
            print(f"lobes/{py.name}: يستورد من الفصوص {lobe_deps}", file=out)
        if sub == "core":
            ld = sorted(d for d in deps if "lobes" in d)
            if ld:
                print(f"core/{py.name}: يستورد من الفصوص {ld}", file=out)
out.close()

