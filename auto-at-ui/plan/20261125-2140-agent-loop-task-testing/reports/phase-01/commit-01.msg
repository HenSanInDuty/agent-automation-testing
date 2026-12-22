fix: harden the Codex bridge spool, doctor and worker open for Kiri

Make the spool reader tolerate a rename in progress on a bind mount (ENODATA,
a transient link count) and retry reading a replaced file twice.
Accept an overlay root filesystem as container evidence when /.dockerenv
is missing, and retry opening a visual session while the worker restarts.
Found in live agent-loop runs (ADR-046); each fix has a regression test.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
