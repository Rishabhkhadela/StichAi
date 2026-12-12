# Editor state

A job link resolves its workspace, project and immutable version. A project link resolves the selected version or latest saved version. A version change remounts the editor and resets playback. The saved configuration is separate from draft edits. Unsaved changes display a warning, support discard and block export. In-app navigation checks the dirty flag. Reload and tab close use the browser beforeunload guard. Browser history behavior requires further cross-browser testing.

Saving creates a version. Generating from an unchanged saved version can reuse it. An action lock blocks overlapping clicks. The submission key survives a failed HTTP submission within the current mounted form. A full reload recovers persisted jobs through history. Unsaved drafts and pending request keys have no durable browser storage.

The active query backs off from subsecond intervals up to 4.5 seconds. The workspace list polls every three seconds while active jobs exist. Hidden tabs suspend interval polling. Terminal states and query errors stop the timer. Cancellation can be immediate for queued work or pass through CANCEL_REQUESTED. A failed storage, timeout or interruption result may retry below three attempts. Read only current successful results. Job execution, design quality, machine status and physical approval remain separate.
