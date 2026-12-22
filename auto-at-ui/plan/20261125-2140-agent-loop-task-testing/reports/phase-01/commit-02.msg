feat: add agent-loop task assessment and owned test target flag

Let a project owner mark a target as an owned test environment so the
agent-loop engine may submit forms there; origin and text rules still hold.
A finished session now stores an advisory task assessment (migration
c8d0e2f4a6b8), returned in the result; prompt agent-loop-v3 produces it.
Worker gains the owned-test-target-v1 capability. Never a test verdict (ADR-046).

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
