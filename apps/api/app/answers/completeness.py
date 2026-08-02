from dataclasses import dataclass

from app.answers.models import GroundedAnswerOutput, GroundedAnswerStatus
from app.answers.question_analysis import QuestionPlan, extract_attributes, extract_entities


@dataclass(frozen=True, slots=True)
class CompletenessResult:
    valid: bool
    covered_part_ids: tuple[str, ...]
    missing_part_ids: tuple[str, ...]
    errors: tuple[str, ...]


class AnswerCompletenessValidator:
    def validate(
        self,
        output: GroundedAnswerOutput,
        plan: QuestionPlan,
    ) -> CompletenessResult:
        if output.status is not GroundedAnswerStatus.ANSWERED:
            return CompletenessResult(True, (), (), ())
        covered: set[str] = set()
        for claim in output.claims:
            if claim.answer_part_id in plan.required_answer_parts:
                covered.add(claim.answer_part_id)
                continue
            claim_attributes = extract_attributes(claim.text)
            claim_entities = extract_entities(claim.text)
            for part in plan.parts:
                attribute_match = not part.attributes or bool(part.attributes & claim_attributes)
                entity_match = not part.entities or bool(part.entities & claim_entities)
                if attribute_match and entity_match:
                    covered.add(part.part_id)
        missing = tuple(part for part in plan.required_answer_parts if part not in covered)
        errors = tuple(f"missing_answer_part:{part}" for part in missing)
        return CompletenessResult(not missing, tuple(sorted(covered)), missing, errors)
