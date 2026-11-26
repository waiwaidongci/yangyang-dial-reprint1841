from src.models.retraction import BatchBlock, BatchRetraction

BlockedBatch = BatchRetraction
Tombstone = BatchRetraction

__all__ = ['BatchBlock', 'BatchRetraction', 'BlockedBatch', 'Tombstone']
