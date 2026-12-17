"""The learning half of corrective RAG. The store learns; the model does not.

There is no fine-tune step hiding in here. A teacher writes what the answer should have
said, the correction is approved, and the text goes into the same collection as a chunk
with kind=correction. The next question in that subject retrieves it first. That is the
whole of the learning, and it is why it takes effect on the next ask instead of on the
next training run.
"""
from .corrections import correction_chunk, publish_correction

__all__ = ["correction_chunk", "publish_correction"]
