"""المرحلة ١ من «من الحاجة إلى الكلام» (2026-10-25): العالمُ والجسدُ والحاجات، باختباراتها التسعة وعتباتها المثبَّتة قبل التشغيل.

العتباتُ في `zubair/world/phase1.py:THRESHOLDS` منقولةٌ من `docs/plans/needs-to-speech-plan-2026-10-25.md` §٣ ولا تُغيَّر بعد رؤية النتائج.
والتجربةُ هنا هي التجربةُ المسجَّلة نفسُها (البذور ٠–٤، ٢٠٬٠٠٠ دورة لكلّ متحكّم) — فتُعاد مع كلّ مرحلةٍ بعدها كما يطلب البرومبت.
"""

from __future__ import annotations

import ast
import sqlite3
from pathlib import Path

import pytest

from zubair.world.body import REST, Body
from zubair.world.controllers import RuleController
from zubair.world.grid import World
from zubair.world.log import CycleLog
from zubair.world.phase1 import SEEDS, STEPS, design_checks, run_phase1
from zubair.world.run import run_episode
from zubair.world.settings import NEEDS, load_settings

ROOT = Path(__file__).resolve().parent.parent / "zubair"


@pytest.fixture(scope="module")
def report(tmp_path_factory: pytest.TempPathFactory) -> dict:
    db = tmp_path_factory.mktemp("world") / "phase1.sqlite"
    result = run_phase1(seeds=SEEDS, steps=STEPS, db=db)
    result["db"] = db
    return result


def _verdicts(report: dict, test: str) -> list[dict]:
    found = [v for v in report["verdicts"] if v["test"] == test]
    assert found, f"لا حكمَ للاختبار {test}"
    return found


# ————— ١–١ و١–٧: مطابقةُ التصميم —————


def test_١_١_كلُّ_قاعدةٍ_في_التصميم_تتحقّق_إلى_جزءٍ_من_مليار() -> None:
    failed = [c.detail for c in design_checks(load_settings()) if not c.passed]
    assert not failed, failed


def test_١_٧_الرؤيةُ_تضيق_ليلاً_والراحةُ_تعود_فيه_بضعفَيها() -> None:
    night = [c for c in design_checks(load_settings()) if c.test == "1-7"]
    assert len(night) == 2 and all(c.passed for c in night), [c.detail for c in night]


# ————— التجربةُ المسجَّلة —————


def test_١_٢_لا_حاجةَ_تخرج_عن_أرضيتها_ولا_سقفها(report: dict) -> None:
    assert all(v["passed"] for v in _verdicts(report, "1-2")), _verdicts(report, "1-2")


def test_١_٣_وقتُ_النقص_الشديد_بالقواعد_دون_عتبته(report: dict) -> None:
    assert len(_verdicts(report, "1-3")) == 1 + len(NEEDS), "حكمٌ للنقص الشديد وحكمٌ لكلّ حاجة"
    severe = [v for v in _verdicts(report, "1-3") if "النقص الشديد" in v["detail"]]
    assert len(severe) == 1 and severe[0]["passed"], severe


@pytest.mark.parametrize("need", ["energy", "rest", "contact"])
def test_١_٣_الحاجةُ_تعود_إلى_نطاق_راحتها_بالقواعد(report: dict, need: str) -> None:
    found = [v for v in _verdicts(report, "1-3") if f"«{need}»" in v["detail"]]
    assert len(found) == 1 and found[0]["passed"], found


@pytest.mark.xfail(
    strict=True,
    reason="نتيجةٌ سالبة مسجَّلة (2026-10-25، العالم v1): بالقواعد لا تغادر حاجةُ الجديد نطاقَ راحتها قطّ "
    "(٠ عودة لكلّ ١٠٬٠٠٠ دورة، والعتبةُ ≥ ١٠) — الاستكشافُ فعلُه حين لا نقص. لا يُغيَّر المعيارُ بعد رؤية النتيجة؛ "
    "انظر docs/world/phase1-results-2026-10-25.md",
)
def test_١_٣_الجديدُ_يعود_إلى_نطاق_راحته_بالقواعد(report: dict) -> None:
    found = [v for v in _verdicts(report, "1-3") if "«novelty»" in v["detail"]]
    assert len(found) == 1 and found[0]["passed"], found


def test_١_٤_الحاجاتُ_تتبع_ما_يُفعَل_والمحذوفُ_أسوأ(report: dict) -> None:
    failed = [v["detail"] for v in _verdicts(report, "1-4") if not v["passed"]]
    assert not failed, failed


def test_١_٥_الكائنُ_يقترب_حين_يسمع_الإشارة(report: dict) -> None:
    assert all(v["passed"] for v in _verdicts(report, "1-5")), _verdicts(report, "1-5")


def test_١_٦_شاشةُ_التشويش_لا_تُتعلَّم(report: dict) -> None:
    assert all(v["passed"] for v in _verdicts(report, "1-6")), _verdicts(report, "1-6")


def test_١_٨_كلُّ_دورةٍ_صفٌّ_في_السجلّ_بلا_قيمةٍ_معطوبة(report: dict) -> None:
    assert all(v["passed"] for v in _verdicts(report, "1-8")), _verdicts(report, "1-8")
    with sqlite3.connect(report["db"]) as db:
        runs = db.execute("SELECT COUNT(*) FROM runs WHERE experiment = 'phase1'").fetchone()[0]
        empty = db.execute("SELECT COUNT(*) FROM cycles WHERE workspace IS NOT NULL OR prediction IS NOT NULL").fetchone()[0]
    assert runs == 3 * len(SEEDS), "ثلاثةُ متحكّماتٍ لكلّ بذرة"
    assert empty == 0, "أعمدةُ المسرح والتوقّع فارغةٌ حتى المرحلتين ٢ و٤"


def test_١_٩_الدورةُ_أرخصُ_من_نصف_جزءٍ_من_الألف_من_الثانية(report: dict) -> None:
    assert all(v["passed"] for v in _verdicts(report, "1-9")), _verdicts(report, "1-9")


# ————— ما يحرس البناءَ نفسَه —————


def test_البذرةُ_نفسُها_تعيد_الدوراتِ_نفسَها(tmp_path: Path) -> None:
    settings = load_settings()
    rows = []
    for name in ("a", "b"):
        log = CycleLog(tmp_path / f"{name}.sqlite")
        run_episode(RuleController(settings, 5), seed=5, steps=500, settings=settings, log=log)
        rows.append(log.query("SELECT t, energy, rest, novelty, contact, action, x, y FROM cycles ORDER BY t"))
        log.close()
    assert rows[0] == rows[1]


def test_الجسدُ_يولد_على_اتّزانه_بلا_دافع() -> None:
    body = Body(load_settings())
    assert body.drive() == 0.0 and not body.severe()
    assert all(body.comfortable(name) for name in NEEDS)


def test_الرؤيةُ_لا_ترى_ما_خارج_مداها_ليلاً() -> None:
    world = World(load_settings(), seed=3)
    while not world.night:
        world.step(REST)
    obs = world.observe()
    r = obs.vision.shape[0] // 2
    outside = obs.known.copy()
    outside[r - 1 : r + 2, r - 1 : r + 2] = 0
    assert outside.sum() == 0 and (obs.vision * (1 - obs.known)[:, :, None]).sum() == 0


def test_العالمُ_لا_يستورد_الدماغَ_ولا_الواجهةَ_ولا_هما_يستوردانه() -> None:
    def imports(folder: Path) -> set[str]:
        found: set[str] = set()
        for path in folder.rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module:
                    found.add(("." * node.level) + node.module)
                elif isinstance(node, ast.Import):
                    found.update(alias.name for alias in node.names)
        return found

    world = imports(ROOT / "world")
    assert not {m for m in world if "brain" in m or "web" in m}, world
    others = imports(ROOT / "brain") | imports(ROOT / "web")
    assert not {m for m in others if m.endswith("world") or ".world." in m or m.startswith("zubair.world")}
