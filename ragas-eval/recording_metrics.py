"""RAGAS Faithfulness and FactualCorrectness that also keep their claim-by-claim verdicts.

Nothing in RAGAS is changed. Each subclass overrides only the internal helper steps of the
library metric, calls the original step unchanged, and saves what it returned. The score
still comes from the library's own `ascore()`, so it is exactly the stock RAGAS score.

    m = RecordingFaithfulness(llm=llm)
    value, claims = await m.ascore_recorded(user_input=..., response=..., retrieved_contexts=[...])
    # claims: [{"claim": ..., "supported": True/False, "reason": ...}, ...]

FactualCorrectness runs two directions (answer claims checked against the reference, and
reference claims checked against the answer); each record carries its `direction`.
"""
import contextvars

from ragas.metrics.collections import FactualCorrectness, Faithfulness

_record = contextvars.ContextVar("ragas_claim_record", default=None)


def _verdicts(output) -> list:
    return [{"claim": s.statement, "supported": bool(s.verdict), "reason": s.reason} for s in output.statements]


class RecordingFaithfulness(Faithfulness):
    async def _create_verdicts(self, statements, context):
        output = await super()._create_verdicts(statements, context)
        rec = _record.get()
        if rec is not None:
            rec.extend(_verdicts(output))
        return output

    async def ascore_recorded(self, **inputs):
        rec = []
        token = _record.set(rec)
        try:
            result = await self.ascore(**inputs)
        finally:
            _record.reset(token)
        return result.value, rec


class RecordingFactualCorrectness(FactualCorrectness):
    async def _verify_claims(self, claims, reference):
        output = await super()._verify_claims(claims, reference)
        rec = _record.get()
        if rec is not None:
            direction = ("answer_claim_vs_reference" if reference == rec_reference.get()
                         else "reference_claim_vs_answer")
            rec.extend({**v, "direction": direction} for v in _verdicts(output))
        return output

    async def ascore_recorded(self, response: str, reference: str):
        rec = []
        tokens = (_record.set(rec), rec_reference.set(reference))
        try:
            result = await self.ascore(response=response, reference=reference)
        finally:
            _record.reset(tokens[0])
            rec_reference.reset(tokens[1])
        return result.value, rec


rec_reference = contextvars.ContextVar("ragas_fc_reference", default=None)
