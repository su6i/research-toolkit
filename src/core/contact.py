"""
Contact address sent to the Crossref / OpenAlex "polite pool".

Both APIs ask callers to identify themselves with a mailto so they can raise the
rate limit and reach the operator if a client misbehaves. That address is
deployment-specific, so it comes from the environment.

The default is in an RFC 2606 reserved domain: it cannot route to a real person,
which keeps a committed default from ever being someone's real address.
"""
import os

CONTACT_EMAIL: str = os.getenv("RESEARCH_TOOLKIT_CONTACT_EMAIL", "research@example.com")
