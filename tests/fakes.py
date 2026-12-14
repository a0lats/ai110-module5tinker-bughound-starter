"""Fake AI clients for tests. They return canned JSON so tests run offline and deterministically."""
import json

from llm_client import LLMError


class ScriptedClient:
    """Answers each prompt type with a scripted reply, chosen by a phrase in the system prompt."""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []

    def complete(self, system_prompt, user_prompt):
        self.calls.append(system_prompt[:60])
        for phrase, reply in self.replies.items():
            if phrase in system_prompt:
                return reply if isinstance(reply, str) else json.dumps(reply)
        return "not json"


class BrokenClient:
    def complete(self, system_prompt, user_prompt):
        raise LLMError("service unavailable")
