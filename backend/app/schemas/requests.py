from typing import Literal

from pydantic import UUID4, AwareDatetime, BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Profile(Input):
    displayName: str = Field(min_length=1, max_length=64)


class Title(Input):
    title: str = Field(min_length=1, max_length=100)


class Join(Input):
    meetingCode: str = Field(pattern=r"^[a-z0-9]{3}-[a-z0-9]{4}-[a-z0-9]{3}$")


class Message(Input):
    content: str = Field(min_length=1, max_length=4000)
    clientId: str = Field(pattern="^[a-zA-Z0-9_-]{8,80}$")


class Activate(Input):
    trigger: Literal["manual", "wake_word"] = "manual"


class State(Input):
    status: Literal[
        "joining", "listening", "thinking", "searching", "speaking", "inactive", "error"
    ]


class Turn(Input):
    identity: str = Field(min_length=3, max_length=140)
    text: str = Field(min_length=1, max_length=4000)


class AudioUsage(Input):
    eventId: UUID4
    identity: str = Field(pattern=r"^u:.+$", max_length=140)
    kind: Literal["stt", "tts"]
    milliseconds: int = Field(gt=0, le=30000)
    at: AwareDatetime
    traceId: str | None = Field(None, pattern="^[0-9a-f]{32}$")
