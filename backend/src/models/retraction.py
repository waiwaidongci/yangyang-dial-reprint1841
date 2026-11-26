from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.config.database import Base


class BatchRetraction(Base):
    """Global tombstone for a QC-retracted trial-print batch."""

    __tablename__ = 'batch_retractions'

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default='retracted', index=True)
    impact: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey('accounts.id'), nullable=True)
    created_at: Mapped[str] = mapped_column(String(32), index=True)
    retracted_at: Mapped[str] = mapped_column(String(32))

    # Convenience aliases used by parts of the API that prefer withdrawal /
    # recall vocabulary.  They are ordinary Python aliases, not extra columns.
    @property
    def withdrawn_at(self) -> str:
        return self.retracted_at

    @property
    def revoked_at(self) -> str:
        return self.retracted_at


# Common implementation/vocabulary aliases.
Retraction = BatchRetraction
RetractedBatch = BatchRetraction
WithdrawnBatch = BatchRetraction
BatchWithdrawal = BatchRetraction
BatchRecall = BatchRetraction
BatchBlock = BatchRetraction
