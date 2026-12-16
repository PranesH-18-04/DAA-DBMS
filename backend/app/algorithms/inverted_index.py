"""
Inverted Index for O(1) skill-to-role lookup (DAA module).

Maps normalized skill IDs and skill names to the posting list of company roles
requiring each skill along with the required minimum proficiency level and weight.

Time Complexity:
- Index construction: O(E), where E is the total number of role_required_skills rows.
- Single-skill lookup: O(1) average hash lookup + O(P) to iterate P matching roles.
- Multi-skill weighted scoring: O(sum_{s in S} |postings(s)|), avoiding an O(R * S)
  full scan over all roles when only a subset of skills matches.

Space Complexity: O(V + E), where V is the number of distinct skills and E is edges.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class SkillPosting:
    role_id: int
    skill_id: int
    skill_name: str
    min_level: int
    weight: float


class SkillInvertedIndex:
    """In-memory inverted index mapping skills -> role requirement postings."""

    def __init__(self) -> None:
        self._by_skill_id: dict[int, list[SkillPosting]] = defaultdict(list)
        self._name_to_id: dict[str, int] = {}

    def add_posting(
        self,
        *,
        role_id: int,
        skill_id: int,
        skill_name: str,
        min_level: int,
        weight: float,
    ) -> None:
        posting = SkillPosting(
            role_id=role_id,
            skill_id=skill_id,
            skill_name=skill_name,
            min_level=min_level,
            weight=weight,
        )
        self._by_skill_id[skill_id].append(posting)
        self._name_to_id[skill_name.strip().lower()] = skill_id

    @classmethod
    def from_requirements(
        cls,
        requirements: list[tuple[int, int, str, int, float]],
    ) -> SkillInvertedIndex:
        """Build index from tuples of (role_id, skill_id, skill_name, min_level, weight)."""
        idx = cls()
        for role_id, skill_id, skill_name, min_level, weight in requirements:
            idx.add_posting(
                role_id=role_id,
                skill_id=skill_id,
                skill_name=skill_name,
                min_level=min_level,
                weight=weight,
            )
        return idx

    def lookup_by_skill_id(self, skill_id: int) -> list[SkillPosting]:
        """O(1) hash lookup returning all role postings for a skill ID."""
        return list(self._by_skill_id.get(skill_id, ()))

    def lookup_by_skill_name(self, skill_name: str) -> list[SkillPosting]:
        """O(1) hash lookup returning all role postings for a skill name."""
        skill_id = self._name_to_id.get(skill_name.strip().lower())
        if skill_id is None:
            return []
        return self.lookup_by_skill_id(skill_id)

    def score_roles_for_student_skills(
        self,
        student_skill_levels: dict[int, int],
    ) -> dict[int, float]:
        """
        Traverse only postings for skills the student possesses (`O(sum |postings(s)|)`),
        accumulating partial-credit weighted match scores per role_id.
        """
        role_scores: dict[int, float] = defaultdict(float)
        for skill_id, student_level in student_skill_levels.items():
            if student_level <= 0:
                continue
            for posting in self._by_skill_id.get(skill_id, ()):
                ratio = min(1.0, student_level / max(1, posting.min_level))
                role_scores[posting.role_id] += posting.weight * ratio
        return dict(role_scores)
