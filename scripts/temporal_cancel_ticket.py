#!/usr/bin/env python
"""Cancel any RUNNING AgentWorkflow for a Thunderbolt ticket.

Workflow ID format is `tb-agent-{ticket_id}-{role}`. Probes each role and
sends Temporal cancel to whichever workflow is currently RUNNING.
"""
import asyncio
import os
import sys

from temporalio.api.common.v1 import WorkflowExecution
from temporalio.api.workflowservice.v1 import DescribeWorkflowExecutionRequest
from temporalio.client import Client

# Temporal WorkflowExecutionStatus enum: 1 = RUNNING.
RUNNING = 1


async def main(ticket_id: str) -> None:
    namespace = os.environ["TEMPORAL_NAMESPACE"]
    address = os.environ["TEMPORAL_ADDRESS"]
    client = await Client.connect(address, namespace=namespace)
    cancelled = 0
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
        if r.workflow_execution_info.status != RUNNING:
            print(f"skip {wf_id} (status={r.workflow_execution_info.status})")
            continue
        await client.get_workflow_handle(wf_id).cancel()
        print(f"cancelled {wf_id}")
        cancelled += 1
    if cancelled == 0:
        print(f"no RUNNING AgentWorkflow found for ticket {ticket_id}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: temporal_cancel_ticket.py <ticket_id>", file=sys.stderr)
        sys.exit(2)
    asyncio.run(main(sys.argv[1]))
