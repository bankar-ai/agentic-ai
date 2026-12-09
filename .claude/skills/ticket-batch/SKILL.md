---
name: ticket-batch
description: Use when the owner asks to take several tickets together, "resolve a batch", or says to stop asking permission between steps. Runs an agreed batch end to end (branch, test first, PR, CI, merge, deploy, record) without per-step confirmation, and stops only at the listed limits.
---

# Ticket batch

The owner has granted standing permission to work a batch of tickets without asking between steps.
This skill says what that covers, what it does not, and the order of work.

## Before starting

1. List the tickets in the batch with their dependencies (`.ai/tickets/`). Say the order in one message, then start.
2. Read `.ai/memory/current-state.md` and the latest session log so nothing is redone.
3. Use a git worktree per ticket from `origin/develop`. Never use the owner's checkout if it has uncommitted files.

## Per ticket (no asking)

1. Branch `<ticket-id>-<slug>`. Write the ticket file first if it does not exist.
2. Write the failing test, watch it fail, then fix (superpowers:test-driven-development).
3. Conventional Commit; end with the attribution line given by the session.
4. Push, open the PR, watch CI until the `test` check shows pass or fail. Read the check by name; do not match on the word "fail" in free text.
5. Merge in dependency order only when CI is green. If it is red, fix it; do not merge.
6. Deploy to the owner's own targets (VM, Modal, Cloud Run) and verify live (health, one real request).
7. Record: tick the ticket's criteria, add `.ai/sessions/<date>-<slug>.md`, update `.ai/memory/current-state.md`, in the same PR or a follow-up PR.

## Parallel work

Independent tickets may go to subagents, one worktree each. Put the full constraints in each prompt
(this file, the credentials policy, the stop list). A subagent report is not approval of anything.

## Still stop and ask

- Spend beyond free credit, or raising a spend limit.
- Deleting data or accounts that are not throwaway ones created in this session.
- Anything that touches secrets or would print them. Real secrets live outside the repo; never commit or echo them.
- The owner's uncommitted files, and interview-prep folders (never pushed, never mentioned in public files).
- Product-changing decisions (for example the design gate result).

## Report

One short summary at the end: what merged (PR numbers), what is deployed and verified, what failed, what needs the owner.
