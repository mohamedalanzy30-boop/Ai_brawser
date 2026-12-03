"""الديناميكا المستمرة والحاجاتُ الحيوية وD — المرحلة ١ من خطة النمو (`docs/plans/zubair-growth-prompt-2026-10-18.md`).

طبقةٌ موازيةٌ لـ`brain.py`: تُحدَّث منه ولا يقرؤها قرارُه بعد. انظر `field.py` و`vitals.py`، ومعاملاتُها كلُّها في `params.py`.
"""

from .field import Dynamics, Reading
from .params import PARAMS, VITALS, Params
from .vitals import Vitals, deviations, drive_of, vitals_of

__all__ = ["PARAMS", "VITALS", "Dynamics", "Params", "Reading", "Vitals", "deviations", "drive_of", "vitals_of"]
