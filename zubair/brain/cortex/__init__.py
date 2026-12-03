"""الأعمدةُ القشرية (2026-12-03): وحدةٌ واحدة تتكرّر — تمثيلٌ متناثر، وتوقّعٌ ومفاجأة، وتعلّمٌ هيبيّ محلّيّ ينبت ويُقلَّم، وتصويت.

مستقلّةٌ عن الدماغ (لا تستورده ولا يستوردها) حتى يُقاس أثرُها ويُقرَّر مكانُها — `docs/plans/cortex-columns-2026-12-03.md`.
"""

from .column import Column, ColumnOutput, ObjectLayer, SequenceMemory, SequenceStep, SpatialPooler
from .encoder import DenseEncoder, TokenEncoder
from .params import PARAMS, Params
from .region import Cortex, CortexStep
from .segments import Growth, Segments

__all__ = [
    "PARAMS",
    "Column",
    "ColumnOutput",
    "Cortex",
    "CortexStep",
    "DenseEncoder",
    "Growth",
    "ObjectLayer",
    "Params",
    "Segments",
    "SequenceMemory",
    "SequenceStep",
    "SpatialPooler",
    "TokenEncoder",
]
