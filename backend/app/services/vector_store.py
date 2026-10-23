"""向量库抽象与 Chroma 实现（collection: cards）。

- VectorStore 是协议（Protocol）：上层（rag_service）只依赖它，方便换库；
- ChromaStore 负责文本向量化（内部走 app.llm.embed_texts）与 Chroma 读写；
- 所有异常统一转 VectorStoreError，向上层屏蔽 chromadb 细节。
"""

from __future__ import annotations

import os
from typing import Protocol

from app import config
from app.llm import embed_texts
from app.llm.base import LLMError

COLLECTION_NAME = "cards"


class VectorStoreError(Exception):
    """向量库统一异常。"""


class VectorStore(Protocol):
    """向量库协议：RAG 链路唯一依赖的接口。"""

    def upsert(self, ids: list[str], texts: list[str], metadatas: list[dict]) -> None: ...

    def query(self, texts: list[str], k: int) -> list[list[dict]]:
        """对每个查询文本返回 top-k 结果列表：[{id, document, metadata, distance}]。"""
        ...

    def delete(self, ids: list[str]) -> None: ...

    def count(self) -> int: ...


class ChromaStore:
    """基于 chromadb 的实现：dir_path 为 None 时用内存库（EphemeralClient）。"""

    def __init__(self, dir_path: str | None):
        import chromadb
        from chromadb.config import Settings

        try:
            settings = Settings(anonymized_telemetry=False)
            if dir_path is None:
                self._client = chromadb.EphemeralClient(settings=settings)
            else:
                self._client = chromadb.PersistentClient(path=dir_path, settings=settings)
            self._collection = self._client.get_or_create_collection(name=COLLECTION_NAME)
        except Exception as exc:  # noqa: BLE001 统一异常出口
            raise VectorStoreError(f"初始化 Chroma 失败: {exc}") from exc

    # ---------- 内部工具 ----------

    def _drop_and_recreate(self) -> None:
        """删除整个 collection 再重建（rebuild_index 用，collection 不存在时容忍）。"""
        try:
            self._client.delete_collection(name=COLLECTION_NAME)
        except Exception:  # noqa: BLE001 首次重建时 collection 可能不存在
            pass
        self._collection = self._client.get_or_create_collection(name=COLLECTION_NAME)

    # ---------- 协议实现 ----------

    def upsert(self, ids: list[str], texts: list[str], metadatas: list[dict]) -> None:
        """写入 / 覆盖一批文档（相同 id 覆盖），文本在内部完成向量化。"""
        if not ids:
            return
        try:
            embeddings = embed_texts(list(texts))
            self._collection.upsert(
                ids=list(ids),
                embeddings=embeddings,
                documents=list(texts),
                metadatas=list(metadatas),
            )
        except LLMError as exc:
            raise VectorStoreError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 统一异常出口
            raise VectorStoreError(f"Chroma upsert 失败: {exc}") from exc

    def query(self, texts: list[str], k: int) -> list[list[dict]]:
        """每个查询文本返回 top-k 命中 [{id, document, metadata, distance}]。"""
        if not texts:
            return []
        try:
            total = self._collection.count()
            if total == 0:
                return [[] for _ in texts]
            n_results = min(k, total)
            embeddings = embed_texts(list(texts))
            result = self._collection.query(
                query_embeddings=embeddings,
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
            # chroma 返回 {ids/documents/metadatas/distances: [[...] per query]}，
            # 转成协议要求的 dict 结构
            hits: list[list[dict]] = []
            for i in range(len(texts)):
                row = [
                    {
                        "id": result["ids"][i][j],
                        "document": result["documents"][i][j],
                        "metadata": result["metadatas"][i][j],
                        "distance": result["distances"][i][j],
                    }
                    for j in range(len(result["ids"][i]))
                ]
                hits.append(row)
            return hits
        except LLMError as exc:
            raise VectorStoreError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 统一异常出口
            raise VectorStoreError(f"Chroma 查询失败: {exc}") from exc

    def delete(self, ids: list[str]) -> None:
        """按 id 删除向量（卡片删除时同步清理）。"""
        if not ids:
            return
        try:
            self._collection.delete(ids=list(ids))
        except Exception as exc:  # noqa: BLE001 统一异常出口
            raise VectorStoreError(f"Chroma 删除失败: {exc}") from exc

    def count(self) -> int:
        """当前 collection 内的向量数。"""
        try:
            return self._collection.count()
        except Exception as exc:  # noqa: BLE001 统一异常出口
            raise VectorStoreError(f"Chroma count 失败: {exc}") from exc


# 按缓存键（mode/dir）缓存实例：env 变了自然换实例，同配置复用单例
_store_cache: dict[tuple, VectorStore] = {}


def get_vector_store() -> VectorStore:
    """模块级单例工厂：读 env 决定内存库或持久库。

    - CHROMA_MODE=ephemeral 强制内存库（测试用）；
    - 否则用 config.CHROMA_DIR 持久化（默认 backend/chroma_data/）。
    """
    mode = os.getenv("CHROMA_MODE", "").lower()
    if mode == "ephemeral":
        key = ("ephemeral",)
        dir_path: str | None = None
    else:
        dir_path = os.getenv("CHROMA_DIR", config.CHROMA_DIR)
        key = ("persistent", dir_path)
    if key not in _store_cache:
        _store_cache[key] = ChromaStore(dir_path)
    return _store_cache[key]
