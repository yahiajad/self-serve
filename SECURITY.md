# Security

self-serve runs on your computer as a Claude Code hook. It reads the final reply of each turn from the hook input, makes no network request and calls no model. It stores a small counter for each session and a log of rule ids and times, in the plugin's data folder or in `~/.claude/self-serve/`. The log never holds reply text.

If you find a way the hook could leak or change a user's files, run something it should not, or push an agent toward a destructive, paid, public or binding action, open a private report under Security, then Report a vulnerability on this repository.

Never paste a real key or a private transcript into an issue, a pull request or a report.
