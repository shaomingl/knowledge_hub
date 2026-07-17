"""
Knowledge Hub — Shared Permission Helpers

被 WorkspaceService / CollectionService / DocumentService 共享使用。
消除三个 Service 中的 _get_role / _require_member / _require_role 重复。
"""

from api.exceptions import PermissionDeniedError
from repositories.member_repository import MemberRepository
from schemas.workspace import MemberRole


class PermissionChecker:
    """权限检查基类（Mixin 风格，通过组合而非继承使用）。"""

    def __init__(self, member_repo: MemberRepository):
        self._permission_members = member_repo

    async def get_role(self, workspace_id: str, user_id: str) -> MemberRole | None:
        """查询用户在某空间的角色，非成员返回 None。"""
        role_str = await self._permission_members.find_role(workspace_id, user_id)
        if role_str:
            try:
                return MemberRole(role_str)
            except ValueError:
                return None
        return None

    async def require_member(self, workspace_id: str, user_id: str) -> MemberRole:
        """要求 user_id 必须是空间成员，否则抛 PermissionDeniedError。"""
        role = await self.get_role(workspace_id, user_id)
        if role is None:
            raise PermissionDeniedError(user_id, "member")
        return role

    async def require_role(
        self, workspace_id: str, user_id: str, allowed: list[MemberRole],
    ) -> MemberRole:
        """要求 user_id 必须是指定角色之一，否则抛 PermissionDeniedError。"""
        role = await self.require_member(workspace_id, user_id)
        if role not in allowed:
            raise PermissionDeniedError(user_id, " / ".join(r.value for r in allowed))
        return role
