"""يقرأ `phase2.toml` ويبني مواصفات العامل (`AgentSpec`) — كإعدادات العالم: ملفٌّ لا ثوابتُ في الشيفرة، وتُنسَخ إلى صفّ التشغيل في السجلّ."""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from zubair.brain.agent.spec import AgentSpec, MemorySpec, ModelSpec, PlannerSpec, ProgressSpec, ValueSpec

PHASE2_PATH = Path(__file__).with_name("phase2.toml")


@dataclass(frozen=True, slots=True)
class Phase2Settings:
    version: int
    agent: AgentSpec
    raw: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"phase2": self.raw, "agent": asdict(self.agent)}


def load_phase2(path: Path | None = None) -> Phase2Settings:
    raw = tomllib.loads((path or PHASE2_PATH).read_text(encoding="utf-8"))
    model = dict(raw["model"])
    model["hidden"] = tuple(model["hidden"])
    value = dict(raw["value"])
    value["hidden"] = tuple(value["hidden"])
    agent = AgentSpec(
        model=ModelSpec(**model),
        value=ValueSpec(**value),
        planner=PlannerSpec(**raw["planner"]),
        progress=ProgressSpec(**raw["progress"]),
        policy=raw["agent"]["policy"],
        replay=int(raw["agent"]["replay"]),
        batch=int(raw["agent"]["batch"]),
        priority=float(raw["agent"].get("priority", 0.0)),
        burst=int(raw["agent"].get("burst", 0)),
        burst_factor=float(raw["agent"].get("burst_factor", 4.0)),
        memory=MemorySpec(**raw.get("memory", {})),
    )
    return Phase2Settings(version=int(raw["version"]), agent=agent, raw=raw)
