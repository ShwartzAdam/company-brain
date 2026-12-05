from brain.graph.plan import TurnPlan

WRITE_TOOLS = {"create_access_request", "create_ticket", "request_approval", "release_access", "record_consent",
               "decide_approval"}
READ_TOOLS = ["search_documents", "get_employee", "list_direct_reports", "check_software_subscription",
              "get_contract", "list_onboarding_tasks", "check_asset_inventory", "list_employee_tickets",
              "read_approval", "list_access_requests", "seat_assignment_status"]

LOADOUTS: dict[str, tuple[str, list[str]]] = {
    "policy_question": ("maya", ["search_documents"]),
    "employee_lookup": ("maya", ["get_employee"]),
    "onboarding_status": ("maya", ["get_employee", "list_onboarding_tasks", "search_documents",
                                   "check_asset_inventory", "check_software_subscription", "get_contract"]),
    "equipment_request": ("maya", ["get_employee", "check_asset_inventory", "search_documents"]),
    "other": ("maya", READ_TOOLS),
    "subscription_review": ("webex", ["check_software_subscription", "get_contract", "search_documents"]),
    "access_request": ("webex", ["get_employee", "check_software_subscription", "list_employee_tickets",
                                 "read_approval", "list_access_requests", "search_documents"]),
    "ticket_status": ("webex", ["get_employee", "list_employee_tickets"]),
    "team_question": ("webex", ["get_employee", "list_direct_reports", "check_software_subscription",
                                "seat_assignment_status"]),
}


def select_tools(plan: TurnPlan, gate_open: bool = False) -> tuple[str, list[str]]:
    if plan.intent == "ambiguous":
        return "none", []
    scope, tools = LOADOUTS[plan.intent]
    if not plan.requires_tools:
        return scope, []
    tools = list(tools)
    if gate_open and scope == "webex" and plan.intent == "access_request":
        tools += sorted(WRITE_TOOLS - {"decide_approval"})  # only a human approver decides
    return scope, tools


def widen_reads(visible: list[str]) -> list[str]:
    return READ_TOOLS + [t for t in visible if t in WRITE_TOOLS]
