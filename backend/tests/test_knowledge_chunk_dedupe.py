"""知识检索去重回归测试。

背景：导入器会把同一段落同时写入「全文桶」和「专题桶」，形成 chunk.id 不同、
正文相同的两条记录。检索若只按 id 去重，同一段话会占掉两个返回名额，
并让模型误以为"两处都这么说"。
"""

from types import SimpleNamespace

from app.knowledge.service import _select_diverse_chunk_hits


def _chunk(chunk_id: str, bucket_id: str, content: str):
    return SimpleNamespace(id=chunk_id, bucket_id=bucket_id, content=content)


def _bucket(bucket_id: str):
    return SimpleNamespace(id=bucket_id)


RANKED = [
    _chunk("c1", "full", "第 1 段：电放必须先结清费用"),
    _chunk("c2", "topicA", "第 1 段：电放必须先结清费用"),
    _chunk("c3", "full", "第 2 段：目的国为古巴不得电放"),
    _chunk("c4", "topicA", "第 2 段：目的国为古巴不得电放"),
    _chunk("c5", "topicB", "第 3 段：保函需盖章并写明抬头"),
    _chunk("c6", "full", "第 4 段：提单 COPY 需客户书面确认"),
    _chunk("c7", "topicB", "第 5 段：换单需先到港通知"),
]
BUCKETS = [_bucket("full"), _bucket("topicA"), _bucket("topicB")]


def test_duplicate_content_does_not_take_two_slots() -> None:
    hits = _select_diverse_chunk_hits(RANKED, BUCKETS, 4)

    texts = [hit.content for hit in hits]
    assert len(hits) == 4, "互不重复的段落足够时应当填满名额"
    assert len(texts) == len(set(texts)), "不允许同一段正文占两个名额"


def test_bucket_diversity_survives_dedup() -> None:
    hits = _select_diverse_chunk_hits(RANKED, BUCKETS, 4)

    buckets = {hit.bucket_id for hit in hits}
    assert {"full", "topicA", "topicB"} <= buckets


def test_all_duplicate_returns_single_hit() -> None:
    ranked = [_chunk("d1", "full", "同一段"), _chunk("d2", "topicA", "同一段")]

    hits = _select_diverse_chunk_hits(ranked, [_bucket("full"), _bucket("topicA")], 4)

    assert len(hits) == 1, "全重复时宁可少给，也不拿重复内容凑数"


def test_blank_content_is_not_collapsed() -> None:
    ranked = [_chunk("e1", "b", ""), _chunk("e2", "b", "   ")]

    hits = _select_diverse_chunk_hits(ranked, [_bucket("b")], 4)

    assert len(hits) == 2, "正文为空的片段退回按 id 计，不应被折叠成一条"
