"""Open-ended question handler — used for "tell us about yourself" style questions."""

from __future__ import annotations

import json

from src.knowledge.base import KnowledgeBase
from src.llm.cascade import LLMCascade, Tier
from src.profile.user_data import load_profile


class QuestionHandler:
    """Generates answers for free-text questions in forms."""

    def __init__(self, cascade: LLMCascade, kb: KnowledgeBase) -> None:
        self.cascade = cascade
        self.kb = kb

    async def answer(self, question: str, job: Any) -> str:
        # 0) exact-match KB
        cached = self.kb.get_exact(question.lower())
        if cached:
            return cached

        # 1) cascade (use Pro tier for open-ended text generation)
        profile = load_profile()
        prompt = f"""Answer this open-ended question in 2-4 sentences, tailored to the job.

QUESTION: {question}

USER PROFILE:
{json.dumps(profile.model_dump(mode='json'), default=str)[:1500]}

JOB:
- Title: {getattr(job, 'title', '')}
- Company: {getattr(job, 'company', '')}
- Description: {(getattr(job, 'description', '') or '')[:1000]}

Reply with ONLY the answer text (no JSON, no quotes).
"""
        r = await self.cascade.query(prompt, json_mode=False, max_tier=Tier.PRO)
        # Save for next time
        self.kb.save(question.lower(), r.text, tier=r.tier.value, confidence=0.5)
        return r.text
