Adding a measured data point for this family (Windows 11, SQLite 3.53.1, Hermes home `%LOCALAPPDATA%\hermes`, 2.1 GB store today):

A **read** on the resume path held the in-process writer mutex for **56.8 s**:

```
writer mutex unavailable ... held by thread 'asyncio_15' in
  .../conversation/_store/todo.py:get_latest_todo_result (held for 56.8s)
Session DB append_message failed: database is locked
  (in-process state.db writer mutex exceeded write patience)
response ready ... time=484.4s api_calls=12
response ready ... time=523.1s api_calls=34
```

`get_latest_todo_result` measured **2,529 ms** on a 41,265-message session (155 ms of it in the removed-copies scan) and milliseconds on normal ones. Over 24 h: 390 `writer mutex` lines, 95 `database is locked`, worst hold **153 s**. The client-side result is `request timed out after 30s: session.resume` on a tab that is otherwise fine.

Two things that may hide this class in reporting:

1. `sessions.message_count` is stale by two orders of magnitude (e.g. `col=56` vs `real=14069`), so anything filtering on `--min-messages` or displaying per-session sizes understates exactly the sessions that cause the stall.
2. I reduced the declared `model.context_length` from `1048576` to the model's real window (`163840`), which moved the compaction trigger from ~681 k tokens (never reached) to ~106 k. Session growth, and therefore this stall, is a downstream symptom of that over-declaration — worth checking whether the reporting host has the same.

Full details and repro artifacts in the grouped lifecycle issue: #167717.
