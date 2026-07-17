"""
亮点：端到端查询分析

三路融合策略：
  1. LLM 语义理解（权重 70%）—— 主力，理解复杂语义和上下文
  2. Embedding 向量相似度（权重 20%）—— 快速匹配常见表达
  3. 关键词模式匹配（权重 10%）—— 零延迟兜底

三路结果通过加权投票合并，置信度低于阈值时降级为 OTHER。
LLM 和 Embedding 并行调用，不串行等待。
"""
import asyncio
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


class QueryCategory(Enum):
    SEARCH    = "search"      # 搜索知识库
    QUESTION  = "question"    # 提问求解答
    GREETING  = "greeting"    # 问候
    MANAGE    = "manage"      # 管理知识/团队
    CONTRIBUTE = "contribute" # 贡献知识
    SUMMARIZE = "summarize"   # 请求摘要
    COMPARE   = "compare"     # 对比分析
    TRANSLATE = "translate"   # 翻译请求
    OTHER     = "other"


@dataclass
class QueryAnalysis:
    category:    QueryCategory
    confidence:  float
    entities:    Dict[str, List[str]]   # 从消息中提取的实体
    reasoning:   str
    latency_ms:  float


# ── Few-shot 模板（同时用于 LLM 示例和 Embedding 匹配）────────────────────────
_TEMPLATES: Dict[QueryCategory, List[str]] = {
    QueryCategory.SEARCH:     ["如何在项目中配置 Redis？", "找一下部署文档", "搜索 API 设计规范"],
    QueryCategory.QUESTION:   ["为什么选择 ChromaDB 而不是 Pinecone？", "FastAPI 的依赖注入怎么用？", "微服务拆分的原则是什么？"],
    QueryCategory.GREETING:   ["你好", "嗨，大家好啊", "早上好"],
    QueryCategory.MANAGE:     ["更新团队权限设置", "邀请新成员加入工作空间", "修改知识库访问策略"],
    QueryCategory.CONTRIBUTE: ["我想补充一下关于 Docker 部署的文档", "这段代码文档需要更新", "提交一个最佳实践"],
    QueryCategory.SUMMARIZE:  ["帮我总结一下这篇技术文档", "概括会议讨论的要点", "提取这个 RFC 的核心内容"],
    QueryCategory.COMPARE:    ["ChromaDB 和 Milvus 的区别是什么？", "对比 gRPC 和 REST 的优劣", "FastAPI vs Django 选型"],
    QueryCategory.TRANSLATE:  ["把这份文档翻译成英文", "translate this to Chinese", "这段日文技术文档翻一下"],
}

# 关键词模式（同步触发，零延迟）
_PATTERNS: Dict[QueryCategory, List[str]] = {
    QueryCategory.SEARCH:     ["搜索", "查找", "找一下", "search", "find", "在哪里", "怎么配"],
    QueryCategory.QUESTION:   ["?", "？", "怎么", "什么", "为什么", "how", "what", "why"],
    QueryCategory.GREETING:   ["你好", "嗨", "hello", "hi", "早上好", "晚上好"],
    QueryCategory.MANAGE:     ["更新", "修改", "删除", "邀请", "权限", "设置", "update", "delete"],
    QueryCategory.CONTRIBUTE: ["补充", "添加", "提交", "贡献", "contribute", "add", "submit"],
    QueryCategory.SUMMARIZE:  ["总结", "概括", "摘要", "summarize", "summary", "提取"],
    QueryCategory.COMPARE:    ["对比", "区别", "比较", "compare", "vs", "versus", "哪个更好"],
    QueryCategory.TRANSLATE:  ["翻译", "translate", "翻一下", "translation"],
}


def _cosine(a: List[float], b: List[float]) -> float:
    """纯 Python 余弦相似度，不依赖 numpy。"""
    dot = sum(x * y for x, y in zip(a, b))
    na  = sum(x * x for x in a) ** 0.5
    nb  = sum(x * x for x in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


class QueryAnalyzer:
    """
    端到端查询分析器。

    初始化时不加载任何本地模型，所有 AI 能力通过 Anthropic API 调用。
    模板 Embedding 在首次请求时懒加载并缓存，后续复用。
    """

    def __init__(
        self,
        api_key: str,
        base_url: Optional[str] = None,
        model: str = "claude-3-5-sonnet-20241022",
        confidence_threshold: float = 0.5,
    ):
        kwargs: Dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self.client    = AsyncAnthropic(**kwargs)
        self.model     = model
        self.threshold = confidence_threshold
        # 第三方兼容 API（如 DeepSeek）通常不支持 Embedding，禁用该策略。
        self._embedding_enabled = not bool(base_url)

        self._tpl_embeddings: Dict[QueryCategory, List[List[float]]] = {}
        self._cache: Dict[str, QueryAnalysis] = {}
        self.cache_hits   = 0
        self.cache_misses = 0

    # ── 公开接口 ──────────────────────────────────────────────────────────────

    async def analyze(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> QueryAnalysis:
        """
        分析用户查询。

        history 格式：[{"role": "user"/"assistant", "content": "..."}]
        """
        key = self._cache_key(message)
        if key in self._cache:
            self.cache_hits += 1
            return self._cache[key]
        self.cache_misses += 1

        t0 = time.monotonic()

        # LLM 和 Embedding 并行（Embedding 不可用时跳过）
        llm_task = asyncio.create_task(self._llm_analyze(message, history))
        emb_task = asyncio.create_task(self._embedding_analyze(message)) if self._embedding_enabled else None
        pat      = self._pattern_analyze(message)

        if emb_task:
            llm, emb = await asyncio.gather(llm_task, emb_task)
        else:
            llm = await llm_task
            emb = {"category": QueryCategory.OTHER, "confidence": 0.0}

        category = self._vote(llm, emb, pat)
        entities = await self._extract_entities(message)

        result = QueryAnalysis(
            category=category,
            confidence=llm["confidence"],
            entities=entities,
            reasoning=llm.get("reasoning", ""),
            latency_ms=(time.monotonic() - t0) * 1000,
        )

        # LRU 缓存
        if len(self._cache) >= 1000:
            for k in list(self._cache)[:500]:
                del self._cache[k]
        self._cache[key] = result
        return result

    def learn(self, message: str, correct: QueryCategory) -> None:
        """在线学习：将纠正样本加入模板，清除对应 Embedding 缓存。"""
        tpls = _TEMPLATES.setdefault(correct, [])
        if message not in tpls:
            tpls.append(message)
            self._tpl_embeddings.pop(correct, None)  # 下次重新计算
            logger.info(f"学习新样本 → {correct.value}: {message[:40]}")

    # ── 三路分析策略 ──────────────────────────────────────────────────────────

    async def _llm_analyze(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]],
    ) -> Dict[str, Any]:
        """策略 1：LLM 语义理解（Few-shot + 上下文）。"""
        message = self._clean_text(message)
        # 构建 Few-shot 示例
        examples = "\n".join(
            f'  消息: "{t}" → 类别: {cat.value}'
            for cat, tpls in _TEMPLATES.items()
            for t in tpls[:1]  # 每类取 1 条，控制 prompt 长度
        )
        # 最近 3 轮对话上下文
        ctx = ""
        if history:
            ctx = "\n最近对话:\n" + "\n".join(
                f"  {self._clean_text(m.get('role', 'user'))}: {self._clean_text(m.get('content', ''))}"
                for m in history[-3:]
            )

        prompt = f"""你是知识查询分析专家。根据示例判断用户查询类型，返回 JSON。

示例:
{examples}

{ctx}
用户消息: "{message}"

返回格式（仅 JSON，不要其他文字）:
{{"category": "<类型值>", "confidence": <0-1>, "reasoning": "<一句话说明>"}}

可选类型: {", ".join(c.value for c in QueryCategory)}"""
        prompt = self._clean_text(prompt)

        try:
            resp = await self.client.messages.create(
                model=self.model,
                max_tokens=256,
                temperature=0.1,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = resp.content[0].text
            s, e = raw.find("{"), raw.rfind("}") + 1
            data = json.loads(raw[s:e])
            try:
                data["category"] = QueryCategory(data["category"])
            except (ValueError, KeyError):
                data["category"] = QueryCategory.OTHER
            return data
        except Exception as ex:
            logger.warning(f"LLM 分析失败: {ex}")
            return {"category": QueryCategory.OTHER, "confidence": 0.0, "reasoning": "LLM 失败", "failed": True}

    async def _embedding_analyze(self, message: str) -> Dict[str, Any]:
        """策略 2：Embedding 向量相似度匹配。"""
        try:
            await self._load_template_embeddings()
            msg_vec = await self._embed_text(message)

            best_cat, best_score = QueryCategory.OTHER, 0.0
            for cat, vecs in self._tpl_embeddings.items():
                score = max(_cosine(msg_vec, v) for v in vecs)
                if score > best_score:
                    best_score, best_cat = score, cat

            return {"category": best_cat, "confidence": best_score}
        except Exception as ex:
            logger.warning(f"Embedding 分析失败: {ex}")
            return {"category": QueryCategory.OTHER, "confidence": 0.0}

    def _pattern_analyze(self, message: str) -> Dict[str, Any]:
        """策略 3：关键词模式匹配（同步，零延迟兜底）。"""
        msg = message.lower()
        best_cat, best_score = QueryCategory.OTHER, 0.0
        for cat, kws in _PATTERNS.items():
            hits = sum(1 for kw in kws if kw in msg)
            if hits:
                score = hits / len(kws)
                if score > best_score:
                    best_score, best_cat = score, cat
        return {"category": best_cat, "confidence": best_score}

    # ── 投票合并 ──────────────────────────────────────────────────────────────

    def _vote(self, llm: Dict, emb: Dict, pat: Dict) -> QueryCategory:
        """加权投票。embedding 不可用时权重自动转移到 LLM 和 Pattern。"""
        if llm.get("failed"):
            if emb.get("category") != QueryCategory.OTHER and emb.get("confidence", 0.0) > 0:
                return emb["category"]
            if pat.get("category") != QueryCategory.OTHER and pat.get("confidence", 0.0) > 0:
                return pat["category"]
            return QueryCategory.OTHER

        if self._embedding_enabled:
            weights = [(llm, 0.7), (emb, 0.2), (pat, 0.1)]
        else:
            weights = [(llm, 0.85), (pat, 0.15)]
        scores: Dict[QueryCategory, float] = {}
        for result, w in weights:
            cat  = result.get("category", QueryCategory.OTHER)
            conf = result.get("confidence", 0.0)
            scores[cat] = scores.get(cat, 0.0) + w * conf

        best = max(scores, key=scores.get)  # type: ignore
        return best if scores[best] >= self.threshold else QueryCategory.OTHER

    # ── 实体提取 ──────────────────────────────────────────────────────────────

    async def _extract_entities(self, message: str) -> Dict[str, List[str]]:
        """用 LLM 从消息中提取结构化实体。"""
        message = self._clean_text(message)
        prompt = f"""从知识查询消息中提取实体，返回 JSON（字段值为列表，没有则为空列表）:
消息: "{message}"
格式: {{"project":[],"technology":[],"topic":[],"person":[],"date":[]}}"""
        prompt = self._clean_text(prompt)
        try:
            resp = await self.client.messages.create(
                model=self.model, max_tokens=256, temperature=0.0,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = resp.content[0].text
            s, e = raw.find("{"), raw.rfind("}") + 1
            return json.loads(raw[s:e])
        except Exception:
            return {"project": [], "technology": [], "topic": [], "person": [], "date": []}

    # ── 辅助 ──────────────────────────────────────────────────────────────────

    async def _load_template_embeddings(self) -> None:
        """懒加载所有模板的 Embedding（只在首次调用时执行）。"""
        missing = [cat for cat in _TEMPLATES if cat not in self._tpl_embeddings]
        if not missing:
            return

        all_texts = [t for cat in missing for t in _TEMPLATES[cat]]
        vecs = [await self._embed_text(text) for text in all_texts]
        idx = 0
        for cat in missing:
            n = len(_TEMPLATES[cat])
            self._tpl_embeddings[cat] = vecs[idx: idx + n]
            idx += n

    async def _embed_text(self, text: str) -> List[float]:
        """
        生成文本向量。

        如果未来接入的官方/兼容客户端提供 embeddings.create，会优先使用远端向量；
        当前 Anthropic SDK 没有该资源时，退化为字符 n-gram 哈希向量。这样不会因为
        Embedding 服务缺失导致三路融合中断。
        """
        embeddings = getattr(self.client, "embeddings", None)
        if embeddings is not None:
            try:
                resp = await embeddings.create(model="voyage-3-lite", input=[text])
                return list(resp.data[0].embedding)
            except Exception as ex:
                logger.warning(f"远端 Embedding 失败，使用本地向量兜底: {ex}")

        return self._local_embedding(text)

    @staticmethod
    def _local_embedding(text: str, dims: int = 256) -> List[float]:
        """稳定的字符 n-gram 哈希向量，用于无远端 Embedding 时的语义近似匹配。"""
        normalized = text.lower().strip()
        vec = [0.0] * dims
        tokens = set()
        for n in (1, 2, 3):
            if len(normalized) >= n:
                tokens.update(normalized[i:i + n] for i in range(len(normalized) - n + 1))
        if not tokens:
            tokens.add(normalized)

        for token in tokens:
            digest = hashlib.md5(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % dims
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        return vec

    def _cache_key(self, message: str) -> str:
        return self._clean_text(message)[:200]

    @staticmethod
    def _clean_text(value: Any) -> str:
        """移除 Unicode 代理字符，避免 HTTP 客户端编码 prompt 时崩溃。"""
        if value is None:
            return ""
        if not isinstance(value, str):
            value = str(value)
        return value.encode("utf-8", errors="ignore").decode("utf-8")

    @property
    def cache_stats(self) -> Dict[str, Any]:
        total = self.cache_hits + self.cache_misses
        return {
            "size": len(self._cache),
            "hits": self.cache_hits,
            "misses": self.cache_misses,
            "hit_rate": self.cache_hits / total if total else 0.0,
        }
