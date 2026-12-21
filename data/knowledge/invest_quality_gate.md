# INVEST checklist and quality gate

## The six criteria
- Independent: the story can be delivered in any order, with few dependencies.
- Negotiable: the details can be discussed; it is not a fixed contract.
- Valuable: it brings value to a user or to the business.
- Estimable: the team can size it. If not, a spike is needed.
- Small: it fits in one sprint, ideally a few days of work.
- Testable: clear acceptance criteria allow someone to verify it.

## Using INVEST as a quality gate
For each story, answer yes or no for every letter and write a reason for each failure. Then fix the story. If it is not Small, split it. If it is not Estimable, add a spike. If it is not Testable, add acceptance criteria. If it is not Valuable, add the missing benefit, merge it into another story, or mark it as a technical enabler. A story that still fails after one rewrite is flagged for human review.