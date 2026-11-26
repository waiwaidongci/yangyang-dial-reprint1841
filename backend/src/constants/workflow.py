from enum import StrEnum


class Role(StrEnum):
    ADMIN = 'admin'
    ANALYST = 'analyst'
    VIEWER = 'viewer'


class RunStatus(StrEnum):
    COMPLETED = 'completed'
    FAILED = 'failed'
    RETRACTED = 'retracted'
    REVOKED = 'revoked'
    WITHDRAWN = 'withdrawn'
    BLOCKED = 'blocked'
    STALE = 'stale'


class Decision(StrEnum):
    APPROVED = 'approved'
    REJECTED = 'rejected'
