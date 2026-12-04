from pydantic import BaseModel, Field, StrictBool, field_validator


class PortalConfigModel(BaseModel):
    portal_id: str = Field(..., min_length=3, pattern=r"^[a-z0-9-]+$")
    name: str = Field(..., max_length=100)
    version: str
    debug: StrictBool = False
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("version")
    @classmethod
    def validate_version_format(cls, v: str) -> str:
        if v.count(".") < 1:
            raise ValueError("Version string must follow dot notation (e.g., 1.0)")
        return v
