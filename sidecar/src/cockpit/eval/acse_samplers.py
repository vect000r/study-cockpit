import hashlib
from typing import Protocol

from cockpit.citations.parser import parse_answer
from cockpit.eval.answers import EvalSession
from cockpit.eval.models import GoldenItem

SHARE_CORRECT = (10, 5, 3)
ROLLS = 10


class Sampler(Protocol):
    async def sample(self, item: GoldenItem, count: int) -> list[str]: ...


def digest(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256(":".join(parts).encode("utf-8")).digest()[:8], "big")


def plain_text(draft: str) -> str:
    sentences = parse_answer(draft).sentences
    return " ".join(sentence.text for sentence in sentences) or draft.strip()


def drop_last_word(text: str) -> str:
    words = text.split()
    return " ".join(words[:-1]) if len(words) > 1 else text


class MockSampler:
    def __init__(self, items: list[GoldenItem]) -> None:
        self.pool = [item for item in items if item.answerable]

    def distractor(self, item: GoldenItem, roll: int) -> str:
        others = [other for other in self.pool if other.id != item.id]
        if not others:
            return item.reference_answer
        return others[digest(item.id, "distractor", str(roll % 2)) % len(others)].reference_answer

    def one(self, item: GoldenItem, index: int, share: int) -> str:
        roll = digest(item.id, "sample", str(index)) % ROLLS
        text = item.reference_answer if roll < share else self.distractor(item, roll)
        return drop_last_word(text) if roll % 2 else text

    async def sample(self, item: GoldenItem, count: int) -> list[str]:
        share = SHARE_CORRECT[digest(item.id, "mode") % len(SHARE_CORRECT)]
        return [self.one(item, index, share) for index in range(count)]


class BackendSampler:
    def __init__(self, session: EvalSession) -> None:
        self.session = session

    async def sample(self, item: GoldenItem, count: int) -> list[str]:
        texts = []
        for _ in range(count):
            run = await self.session.run_item(item)
            if run.draft:
                texts.append(plain_text(run.draft))
        return texts
