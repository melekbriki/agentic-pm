from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Persona(BaseModel):
    name: str
    description: str


class Requirement(BaseModel):
    id: str = Field(description="Unique id such as REQ-001")
    kind: Literal["functional", "non_functional"]
    text: str = Field(description="One atomic, testable statement")
    section: str = Field(description="Section path of the specification it comes from")


class Issue(BaseModel):
    id: str = Field(description="Unique id such as ISS-001")
    kind: Literal["ambiguity", "contradiction", "missing_information"]
    description: str
    related_requirements: list[str] = Field(default_factory=list)


class ClarificationQuestion(BaseModel):
    id: str = Field(description="Unique id such as Q-001")
    question: str
    why_it_matters: str
    related_issue: str | None = None


class ProjectProfile(BaseModel):
    project_name: str
    goals: list[str]
    personas: list[Persona]
    requirements: list[Requirement]
    constraints: list[str]
    out_of_scope: list[str]
    issues: list[Issue]
    questions: list[ClarificationQuestion]

    @model_validator(mode="after")
    def check_references(self):
        req_ids = [r.id for r in self.requirements]
        if len(req_ids) != len(set(req_ids)):
            raise ValueError("Requirement ids must be unique")
        issue_ids = [i.id for i in self.issues]
        if len(issue_ids) != len(set(issue_ids)):
            raise ValueError("Issue ids must be unique")
        for issue in self.issues:
            for ref in issue.related_requirements:
                if ref not in req_ids:
                    raise ValueError(f"Issue {issue.id} refers to unknown requirement {ref}")
        for q in self.questions:
            if q.related_issue and q.related_issue not in issue_ids:
                raise ValueError(f"Question {q.id} refers to unknown issue {q.related_issue}")
        return self


class CheckResult(BaseModel):
    item: int = Field(description="Number of the checklist item, starting at 1")
    comment: str = Field(description="Short, concrete justification, written BEFORE the verdict")
    passed: bool = Field(description="True only if the comment confirms the item is fully satisfied")


class Review(BaseModel):
    checks: list[CheckResult]