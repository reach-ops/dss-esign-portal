class AutomationError(Exception):
    """Base error for DSS automation."""


class ApprovalRequiredError(AutomationError):
    """Raised when an operation would send/share externally without approval."""


class UnsupportedConnectorOperation(AutomationError):
    """Raised when the active connector cannot perform a required live action."""


class SignatureRequestError(AutomationError):
    """Raised when a signature request cannot be completed safely."""
