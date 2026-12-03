"""نظامُ الدوافع والمكافأة والعقاب المستلهَم من الدماغ — `docs/MOTIVATION_SPEC.md`.

بايثون خالص (المكتبة القياسية وحدها)، لا يستورد شيئاً من دماغ زبير (`zubair/brain/`) — والدماغُ يستعمله
إرادةً (`zubair/brain/core/will.py`). وحداتُه: `drives` و`reward` و`aversion` و`basal_ganglia` و`engine`.
"""

from .engine import MotivationEngine, Outcome, Report

__all__ = ["MotivationEngine", "Outcome", "Report"]
