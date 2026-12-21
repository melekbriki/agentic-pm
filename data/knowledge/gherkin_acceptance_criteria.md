# Acceptance criteria in Gherkin

## Structure
Each scenario has a Given step (the starting context), a When step (the action) and a Then step (the observable result). And or But can chain several steps of the same kind.

## Rules
- One behaviour per scenario.
- Describe what the user can observe, not how the system works inside.
- Use concrete values instead of vague words.
- Write at least two scenarios per story.
- Include a negative or edge scenario when relevant: invalid input, missing permission, empty state, limit reached.

## Example
Scenario: Cancel a booking before it starts
  Given I have a confirmed booking for tomorrow at 10:00
  When I cancel the booking
  Then the booking status is "Cancelled"
  And the room becomes available for other users

Scenario: Cancel a booking that has already started
  Given my booking started 10 minutes ago
  When I try to cancel it
  Then I see the message "A started booking cannot be cancelled"