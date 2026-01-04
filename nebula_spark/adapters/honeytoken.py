"""
Honeytoken Stub Adapter

This module provides a stub implementation of the Honeytoken detection layer
described in Section 5.2.1 of the NebulaResilience paper.

What are Honeytokens?
Honeytokens are digital traps (decoy data, credentials, or files) deliberately 
placed in a system. When attackers interact with them, they trigger high-fidelity
alerts indicating a breach. As cited in the NebulaResilience paper, integrating
honeytokens provides a strong proactive defense mechanism during failover and 
steady-state operations.

V3 Implementation Plan:
The planned V3 implementation will actively monitor:
1. Fake AWS credentials via CloudTrail logs.
2. "Honey-rows" in critical PostgreSQL tables via database audit logging.
3. Filesystem honeytokens using features like `inotify`.

Why returns False in V1?
In this V1 release, full ITDR (Identity Threat Detection and Response) infrastructure 
is out of scope. This module acts purely as a structural stub to satisfy the system 
interfaces. Therefore, `check_triggered()` will always return False in V1.
"""

def check_triggered() -> bool:
    """
    Checks if any honeytokens have been triggered.
    Returns False always in V1.
    """
    return False

def get_honeytoken_status() -> dict:
    """
    Gets the current monitoring status of honeytokens.
    """
    return {
        "v1_stub": True,
        "triggered": False,
        "monitored_assets": ["fake_aws_key", "honey_rows", "fs_sentinels"],
        "implementation_version": "v3_planned"
    }
