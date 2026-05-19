# activityTree Integration for Claude Code

## Active Task Tracking (MANDATORY)

After EVERY user message, check for potential new tasks:

1. Read current HEAD: `atree head --base .`
2. Check staged candidates: `atree pending --base .`
3. If a candidate is staged, ASK THE USER before proceeding:

```
I detected a potential new task: "<staged question>"
Current active task: "<HEAD question>" (or: no active task)

Is this:
  (a) A NEW separate task
  (b) A continuation of the current task
  (c) Not a task (dismiss)
```

4. Based on user response:
   - (a) NEW task: `atree confirm --base .`
   - (b) Continuation: `atree reject --base .` (work continues under HEAD)
   - (c) Dismiss: `atree reject --base .`

## When to Log

### Tasks
When the user asks a question that requires exploration or investigation:
```
atree log task "Can X do Y?" --base .
```

### Branches
When exploring an approach or hypothesis:
```
atree log branch --task <HEAD> --reason "why trying this" "approach description" --base .
```

### Decisions
When choosing a direction based on evidence:
```
atree decide --branch <B> --task <HEAD> --reasoning "evidence supports X" --base .
```

### Outcomes
When a branch concludes (dead end, taken, partial):
```
atree outcome --decision <D> --result dead_end --evidence "what found" --learned "key takeaway" --base .
```

## Periodic Checks

- Before exploring a new approach: `atree check "approach description" --base .`
- To see current context: `atree show <HEAD> --tree --base .`
- To search past work: `atree recall "topic" --base .`

## Key Principle

**Always ask the user to confirm task boundaries.** Never assume a message is a new task or continuation without asking. The user's confirmation is the ground truth — no classifier needed.
