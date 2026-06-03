#!/usr/bin/env python
"""Describe the running AgentWorkflow for a Thunderbolt ticket.

Workflow ID format is `tb-agent-{ticket_id}-{role}`. We probe each role since
the ticket only has one live agent dispatch at a time.

Requires reachability to TEMPORAL_ADDRESS (works from a DMA pod or any pod
in the same cluster).
"""
import asyncio
import os
import sys

from temporalio.api.common.v1 import WorkflowExecution
from temporalio.api.workflowservice.v1 import DescribeWorkflowExecutionRequest
from temporalio.client import Client


async def main(ticket_id: str) -> None:
    namespace = os.environ["TEMPORAL_NAMESPACE"]
    address = os.environ["TEMPORAL_ADDRESS"]
    client = await Client.connect(address, namespace=namespace)
    found = False
    for role in ("developer", "reviewer", "lead", "pm"):
        wf_id = f"tb-agent-{ticket_id}-{role}"
        try:
            r = await client.workflow_service.describe_workflow_execution(
                DescribeWorkflowExecutionRequest(
                    namespace=namespace,
                    execution=WorkflowExecution(workflow_id=wf_id),
                )
            )
        except Exception:
            continue
        found = True
        info = r.workflow_execution_info
        print(
            f"wf={wf_id} status={info.status} "
            f"start={info.start_time.ToDatetime()} "
            f"history={info.history_length}"
        )
        for a in r.pending_activities:
            hb = (
                a.last_heartbeat_time.ToDatetime()
                if a.last_heartbeat_time and a.last_heartbeat_time.seconds
                else None
            )
            print(
                f"  activity={a.activity_type.name} state={a.state} "
                f"attempt={a.attempt} last_heartbeat={hb} "
                f"worker={a.last_worker_identity}"
            )
    if not found:
        print(f"No AgentWorkflow found for ticket {ticket_id} (probed roles: developer/reviewer/lead/pm)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: temporal_describe_ticket.py <ticket_id>", file=sys.stderr)
        sys.exit(2)
    asyncio.run(main(sys.argv[1]))
