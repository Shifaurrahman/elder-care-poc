from datetime import date
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResidentIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    date_of_birth: date
    room: Optional[str] = Field(default=None, max_length=20)
    medical_notes: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("full_name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Full name is required")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def dob_not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return v


class ResidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    date_of_birth: date
    room: Optional[str]
    medical_notes: Optional[str]
    created_by: int