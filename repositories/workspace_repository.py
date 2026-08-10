"""
Knowledge Hub — Workspace Repository

纯数据库访问层，不包含任何业务逻辑、权限校验或 HTTP 异常。

职责边界：
  - ✅ 数据库 CRUD 操作
  - ✅ ObjectId ↔ str 转换
  - ✅ 分页查询（skip / limit）
  - ✅ 名称模糊搜索（$regex）
  - ✅ 返回原始 dict / None
  - ❌ 不处理权限（由 Service 层负责）
  - ❌ 不抛 HTTPException（由 Router 层负责）
  - ❌ 不调用外部服务（AI Service 等）

依赖：
  - motor (AsyncIO MongoDB driver)
  - schemas.workspace (仅类型引用，无运行时耦合)
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase


class WorkspaceRepository:
    """
    Workspace 数据访问层。

    所有方法均为 async，使用 Motor 异步操作 MongoDB。
    构造函数接受 AsyncIOMotorDatabase 实例（由 FastAPI lifespan 注入）。

    Usage:
        db = AsyncIOMotorClient(MONGO_URI).knowledge_hub
        repo = WorkspaceRepository(db)
        workspace = await repo.find_by_id("665a1b...")
    """

    COLLECTION = "workspaces"

    def __init__(self, db: AsyncIOMotorDatabase):
        """
        Args:
            db: Motor 异步数据库实例（如 client.knowledge_hub）。
        """
        self._collection = db[self.COLLECTION]

    @classmethod
    async def create_indexes(cls, db: AsyncIOMotorDatabase) -> None:
        coll = db[cls.COLLECTION]
        await coll.create_index(
            [("owner_id", 1), ("name", 1)],
            unique=True,
            name="idx_owner_name_unique",
        )
        await coll.create_index([("created_at", -1)], name="idx_created_at")

    # ── 写入 ──────────────────────────────────────────────────────────────────

    async def create(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        创建新的 Workspace。

        Args:
            data: 包含 name, owner_id, visibility 等字段的字典。
                  created_at / updated_at 由 Repository 自动填充 UTC 时间。

        Returns:
            插入后的完整文档（含 _id）。
        """
        now = datetime.now(timezone.utc)
        doc = {
            **data,
            "created_at": now,
            "updated_at": now,
        }
        result = await self._collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return self._to_output(doc)

    async def update(
        self, workspace_id: str, data: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        部分更新 Workspace（$set）。

        Args:
            workspace_id: 24 字符 hex 字符串。
            data: 仅包含需要更新的字段。updated_at 自动追加。

        Returns:
            更新后的完整文档；不存在时返回 None。

        Raises:
            ValueError: ObjectId 格式无效。
        """
        oid = self._to_oid(workspace_id)

        update_doc = {**data, "updated_at": datetime.now(timezone.utc)}
        result = await self._collection.find_one_and_update(
            {"_id": oid},
            {"$set": update_doc},
            return_document=True,
        )
        return self._to_output(result) if result else None

    async def delete(self, workspace_id: str) -> bool:
        """
        删除 Workspace。

        Args:
            workspace_id: 24 字符 hex 字符串。

        Returns:
            True 表示已删除，False 表示文档不存在。

        Raises:
            ValueError: ObjectId 格式无效。
        """
        oid = self._to_oid(workspace_id)
        result = await self._collection.delete_one({"_id": oid})
        return result.deleted_count > 0

    # ── 查询 ──────────────────────────────────────────────────────────────────

    async def find_by_id(self, workspace_id: str) -> Optional[Dict[str, Any]]:
        """
        按 ID 查询单个 Workspace。

        Args:
            workspace_id: 24 字符 hex 字符串。

        Returns:
            文档 dict；不存在时返回 None。

        Raises:
            ValueError: ObjectId 格式无效。
        """
        oid = self._to_oid(workspace_id)
        doc = await self._collection.find_one({"_id": oid})
        return self._to_output(doc) if doc else None

    async def find_by_owner(
        self,
        owner_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        按 owner_id 分页查询所属的 Workspace 列表。

        Args:
            owner_id: 用户标识（JWT subject）。
            page: 页码，从 1 开始。
            page_size: 每页条数，上限 100。

        Returns:
            (文档列表, 总数)。
        """
        query = {"owner_id": owner_id}
        return await self._paginated_query(query, page, page_size)

    async def find_all(
        self,
        page: int = 1,
        page_size: int = 20,
        keyword: Optional[str] = None,
        owner_id: Optional[str] = None,
        visibility: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        分页查询 Workspace 列表，支持模糊搜索和多条件过滤。

        Args:
            page: 页码，从 1 开始。
            page_size: 每页条数，上限 100。
            keyword: 名称关键词（$regex 模糊匹配）。
            owner_id: 按创建者筛选。
            visibility: 按可见性筛选（"private" / "public"）。

        Returns:
            (文档列表, 总数)。
        """
        query: Dict[str, Any] = {}

        if keyword:
            query["name"] = {"$regex": keyword, "$options": "i"}

        if owner_id:
            query["owner_id"] = owner_id

        if visibility:
            query["visibility"] = visibility

        return await self._paginated_query(query, page, page_size)

    async def exists_by_name(self, name: str, owner_id: str) -> bool:
        """
        检查同一 owner 下是否已存在同名 Workspace。

        Args:
            name: 空间名称。
            owner_id: 创建者 user_id。

        Returns:
            True 表示同名空间已存在。
        """
        doc = await self._collection.find_one(
            {"name": name, "owner_id": owner_id},
            projection={"_id": 1},
        )
        return doc is not None

    async def count(self, owner_id: Optional[str] = None) -> int:
        """
        统计 Workspace 总数。

        Args:
            owner_id: 可选，按创建者过滤。

        Returns:
            文档数量。
        """
        query = {"owner_id": owner_id} if owner_id else {}
        return await self._collection.count_documents(query)

    # ── 内部工具方法 ──────────────────────────────────────────────────────────

    async def _paginated_query(
        self,
        query: Dict[str, Any],
        page: int,
        page_size: int,
        sort_field: str = "created_at",
        sort_order: int = -1,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        通用分页查询。

        Args:
            query: MongoDB 查询条件。
            page: 页码（从 1 开始）。
            page_size: 每页条数。
            sort_field: 排序字段。
            sort_order: -1 降序 / 1 升序。

        Returns:
            (文档列表, 总数)。
        """
        # 安全修正分页参数
        page = max(page, 1)
        page_size = max(min(page_size, 100), 1)
        skip = (page - 1) * page_size

        # 总数 + 数据并行查询
        total = await self._collection.count_documents(query)
        cursor = (
            self._collection.find(query)
            .sort(sort_field, sort_order)
            .skip(skip)
            .limit(page_size)
        )
        items = [self._to_output(doc) async for doc in cursor]
        return items, total

    @staticmethod
    def _to_oid(workspace_id: str) -> ObjectId:
        """将 hex 字符串转为 ObjectId，格式错误时抛出 ValueError。"""
        try:
            return ObjectId(workspace_id)
        except Exception:
            raise ValueError(f"无效的 ObjectId 格式: {workspace_id}")

    @staticmethod
    def _to_output(doc: Dict[str, Any]) -> Dict[str, Any]:
        """将 MongoDB 文档转为对外输出格式：ObjectId → str。浅拷贝避免原地修改。"""
        out = dict(doc)
        if "_id" in out:
            out["id"] = str(out.pop("_id"))
        return out
