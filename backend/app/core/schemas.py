"""Base class for request schemas (D03 B01: all schemas reject unknown fields)."""

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
