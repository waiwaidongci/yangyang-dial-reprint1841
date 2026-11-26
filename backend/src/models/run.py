from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.config.database import Base


class Run(Base):
    __tablename__ = 'analysis_runs'

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(140))
    dataset_id: Mapped[int] = mapped_column(ForeignKey('datasets.id'), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey('accounts.id'))
    created_at: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), index=True)
    settings: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text)

    # Retraction / release guards.  ``batch_ids`` is deliberately retained as
    # audit metadata even after piece rows are scrubbed from ``result``.
    batch_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    retracted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    retracted_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    blocked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    replaces_run_id: Mapped[int | None] = mapped_column(ForeignKey('analysis_runs.id'), nullable=True)
    data_revision: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default='0')

    @property
    def revoked(self) -> bool:
        return bool(self.retracted or self.status in {'retracted', 'revoked', 'withdrawn', 'blocked'})

    @property
    def withdrawn(self) -> bool:
        return self.revoked

    @property
    def blocked(self) -> bool:
        return self.revoked
