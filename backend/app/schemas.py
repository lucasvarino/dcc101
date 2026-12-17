from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

DescriptionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Priority = Literal["high", "medium", "low"]


class ProjectCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class DescriptionEdit(BaseModel):
    description: DescriptionText
    priority: Priority | None = None


class Candidate(BaseModel):
    start_ms: int = Field(ge=0, strict=True)
    end_ms: int = Field(gt=0, strict=True)
    description: DescriptionText
    priority: Priority

    @model_validator(mode="after")
    def ordered(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("O término do acontecimento deve suceder o início.")
        return self


class VisualResponse(BaseModel):
    descriptions: list[Candidate] = Field(max_length=12)


class ShortResponse(BaseModel):
    description: DescriptionText
