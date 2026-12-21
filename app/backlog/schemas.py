from typing import Literal

from pydantic import BaseModel, Field

Points = Literal[1, 2, 3, 5, 8, 13]
Priority = Literal["must", "should", "could", "wont"]


# --- ce que produit le modèle (brouillons) ---
class Criterion(BaseModel):
    kind: Literal["positive", "negative"]
    given: str
    when: str
    then: str


class StoryDraft(BaseModel):
    title: str
    persona: str = Field(description="A specific role taken from the personas list")
    goal: str = Field(description="What the persona wants to do, starting with a verb")
    benefit: str = Field(description="The value the persona obtains")
    acceptance_criteria: list[Criterion] = Field(min_length=2)
    sub_tasks: list[str]
    story_points: Points
    priority: Priority
    justification: str = Field(description="One sentence explaining the points and the priority")
    source_requirements: list[str] = Field(min_length=1)


class TechnicalDraft(BaseModel):
    title: str
    description: str
    story_points: Points
    priority: Priority
    justification: str
    source_requirements: list[str] = Field(min_length=1)


class EpicContent(BaseModel):
    stories: list[StoryDraft] = Field(min_length=1)
    technical_items: list[TechnicalDraft] = Field(default_factory=list)


class Rewrite(BaseModel):
    stories: list[StoryDraft] = Field(min_length=1)


class EpicDraft(BaseModel):
    title: str
    description: str
    requirement_ids: list[str] = Field(min_length=1)


class EpicPlan(BaseModel):
    epics: list[EpicDraft] = Field(min_length=1)


class SpikeDraft(BaseModel):
    title: str
    question_to_answer: str
    issue_ids: list[str] = Field(min_length=1)
    story_points: Points


class SpikePlan(BaseModel):
    spikes: list[SpikeDraft]


# --- structures finales (identifiants et énoncé ajoutés par le code) ---
class Story(StoryDraft):
    id: str
    statement: str
    sections: list[str]
    status: Literal["pending", "approved", "rejected"] = "pending"
    flags: list[str] = Field(default_factory=list)


class TechItem(BaseModel):
    id: str
    kind: Literal["enabler", "spike"]
    title: str
    description: str
    story_points: Points
    priority: Priority = "should"
    justification: str = ""
    source_requirements: list[str] = Field(default_factory=list)
    sections: list[str] = Field(default_factory=list)
    issue_ids: list[str] = Field(default_factory=list)
    status: Literal["pending", "approved", "rejected"] = "pending"


class BacklogEpic(BaseModel):
    id: str
    title: str
    description: str
    source_requirements: list[str]
    sections: list[str]
    stories: list[Story]
    technical_items: list[TechItem] = Field(default_factory=list)


class Backlog(BaseModel):
    project_name: str
    language: str
    epics: list[BacklogEpic]
    spikes: list[TechItem] = Field(default_factory=list)
    guidelines_used: list[str] = Field(default_factory=list)