test: add task-ui fixture target and agent-loop stability harness

Add a local task-ui target app with 10 tasks, a stability runner that
repeats each task and reports consistency, and its unit tests.
Add compose overlays for the agent-loop stack and the spool volume.
Used to measure task-level stability of the agent loop (ADR-046).

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
