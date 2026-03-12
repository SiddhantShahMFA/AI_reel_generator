# Release Log

Use one line per shipped change.

| Date | Branch | Commit | Type | Summary | AI Tool | AI Usage | Human Check | Validation | Client Impact | Rollback | Defect Found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-03-10 | feat/player-tagging-v1 | b6eee87 | feat | Add player-specific highlight search, JSON tag storage, and manual tagging/export flows | codex | code | self-verified | py_compile + unittest; Snyk blocked because folder is not trusted | Review and export player-focused highlight reels with manual jersey tagging | Revert this feature commit | no |
| 2026-03-10 | feat/player-tagging-v1 | 25dcdf1 | feat | Harden FFmpeg pipeline against corrupt AAC audio with repair-first and approved silent fallback | codex | code | self-verified | venv py_compile + unittest | Continue processing malformed source videos instead of failing on broken audio | Revert this feature commit | no |
| 2026-03-12 | feat/player-tagging-v1 | uncommitted | fix | Treat blank tag sidecar files as empty payloads instead of crashing on startup | codex | debug | self-verified | targeted unittest + manual reproduction; Snyk scan unavailable in session | Existing videos with zero-byte tag files now open in the app | Revert this fix | no |
