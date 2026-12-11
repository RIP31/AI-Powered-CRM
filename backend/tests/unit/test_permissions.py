from app.core.permissions import ROLE_PERMISSIONS, Permission, Role, has_permission


def test_admin_has_every_permission() -> None:
    assert ROLE_PERMISSIONS[Role.ADMIN] == frozenset(Permission)


def test_only_admin_can_invite_manage_users_or_read_audit() -> None:
    for perm in (
        Permission.USERS_INVITE,
        Permission.USERS_MANAGE,
        Permission.AUDIT_READ,
        Permission.TEAMS_MANAGE,
    ):
        assert has_permission(Role.ADMIN, perm)
        assert not has_permission(Role.MANAGER, perm)
        assert not has_permission(Role.SALES_REP, perm)


def test_every_role_has_a_permission_set() -> None:
    assert set(ROLE_PERMISSIONS) == set(Role)
