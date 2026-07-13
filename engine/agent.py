"""Pluggable coding-agent runner.

The engine is agent-agnostic: it hands a rendered prompt to whatever coding agent
you configure (`agent_cmd`) and lets it edit files in the isolated worktree. Any
CLI that takes a prompt and edits the working directory fits — e.g.:

    agent_cmd: ["claude", "-p", "--dangerously-skip-permissions"]   # prompt appended as argv
    agent_cmd: ["aider", "--yes", "--message"]                       # prompt appended as argv
    agent_cmd: ["python", "tools/my_agent.py"]                       # prompt on stdin

The special value `agent_cmd: ["demo"]` runs a built-in stub that makes a tiny,
verifiable change — handy for exercising the full pipeline without an LLM.
"""
import os
import subprocess


def run(agent_cmd, prompt, cwd, timeout=1800, stdin_prompt=False):
    """Run the agent in `cwd`. Returns (ok, output). The prompt is appended as the
    final argv unless `stdin_prompt` is set, in which case it's piped on stdin."""
    if agent_cmd and agent_cmd[0] == "demo":
        return _demo(cwd)
    argv = list(agent_cmd) if stdin_prompt else [*agent_cmd, prompt]
    try:
        r = subprocess.run(
            argv, cwd=cwd, timeout=timeout, capture_output=True, text=True,
            input=(prompt if stdin_prompt else None),
        )
    except subprocess.TimeoutExpired:
        return False, "agent timed out"
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


def _demo(cwd):
    """Built-in agent: append a line to CHANGELOG.md so the pipeline has a real,
    verifiable diff to propose. Lets you demo build → verify → propose → merge
    end-to-end without configuring a real LLM agent."""
    path = os.path.join(cwd, "CHANGELOG.md")
    n = 1
    if os.path.exists(path):
        with open(path) as f:
            n = sum(1 for line in f if line.startswith("- change")) + 1
    with open(path, "a") as f:
        f.write(f"- change {n}: demo agent edit\n")
    return True, f"demo agent wrote change {n} to CHANGELOG.md"
