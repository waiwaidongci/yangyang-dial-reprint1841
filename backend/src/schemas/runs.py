from pydantic import BaseModel, ConfigDict, Field

from src.constants.workflow import RunStatus


class RunCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    label: str = Field(min_length=2, max_length=140)
    dataset_id: int = Field(gt=0)
    settings: dict[str, float] = Field(default_factory=dict, max_length=20)
    recompute: bool = False
    reissue: bool = False
    source_run_id: int | None = None
    replaces_run_id: int | None = None
    data_version: int | None = None
    idempotency_key: str | None = None


class RunInfo(BaseModel):
    model_config = ConfigDict(extra='allow')
    id: int
    label: str
    dataset_id: int
    created_at: str
    status: RunStatus
    settings: dict
    decision: str | None
    batch_ids: list[str] = Field(default_factory=list)
    retracted: bool = False
    withdrawn: bool = False
    revoked: bool = False
    blocked: bool = False
    export_allowed: bool = False
    delivery_status: str | None = None
