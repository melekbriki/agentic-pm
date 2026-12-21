# Splitting, estimation and prioritisation

## Splitting large stories
Signs that a story is too big: an estimate above 8 points, words such as "and", "or", "manage" or "all", several personas, or scenarios that describe different behaviours. Useful splitting patterns: by workflow step, by persona, by business rule, by data type or channel, by operation (create, read, update, delete), happy path first and exceptions later. Each part must still deliver value as a thin vertical slice, not "front end first, then back end". Every child story keeps the traceability link to the source requirement. If the size comes from a missing answer, create a spike first.

## Estimation with story points
Story points measure relative effort, complexity and uncertainty, not hours. Use the Fibonacci scale: 1, 2, 3, 5, 8, 13. Pick a reference story and compare the others to it. A story above 8 should be split, and a 13 almost always needs splitting. Unknowns raise the estimate or call for a spike. Give a one-sentence justification naming the main drivers: complexity, uncertainty, dependencies.

## Prioritisation with MoSCoW
Must: without it the product is unusable or breaks a rule. Should: important, but a workaround exists. Could: nice to have if time allows. Won't (this time): explicitly out of scope for now. Keep Must items to roughly 60 percent of the work at most, make sure they form a coherent minimum product, and let technical enablers rise in priority when Must stories depend on them. Justify every priority in one sentence tied to a goal or requirement.