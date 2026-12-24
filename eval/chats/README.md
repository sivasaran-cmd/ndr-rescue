# Test chats

- `reworded.jsonl`: 74 chats we wrote and then tuned the rules on. Use it to catch things that break.
- `unseen.jsonl`: 65 chats written before the second version's language rules existed. **Never tune on it.** It is the
  fairest guess we have for new wording, but we wrote it ourselves, so it is not the same as real customers.

The pilot pack's 300 chats are not in this repository. Put them in `data/sample_conversations.jsonl`.
