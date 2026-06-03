#!/usr/bin/env python
"""Send `ticket_changed` to a GoalWorkflow to wake its dispatch loop.

Needed when a ticket has been mutated outside the Board class (raw SQL),
since the Board's after_commit Redis publish + Temporal signal didn't fire
and the workflow's `await workflow.wait_condition(self._wake.is_set)` has
no timeout — it sleeps forever until a signal arrives.
"""
import asyncio
import os
import sys

from temporalio.client import Client


async def main(goal_id: str) -> None:
    client = await Client.connect(
        os.environ["TEMPORAL_ADDRESS"], namespace=os.environ["TEMPORAL_NAMESPACE"]
    )
    handle = client.get_workflow_handle(f"thunderbolt-goal-{goal_id}")
    await handle.signal("ticket_changed")
    print(f"signaled ticket_changed -> thunderbolt-goal-{goal_id}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: temporal_wake_goal.py <goal_id>", file=sys.stderr)
        sys.exit(2)
    asyncio.run(main(sys.argv[1]))
