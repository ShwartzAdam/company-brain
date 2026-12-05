from server import db


def is_manager(employee_id: str, path=None) -> bool:
    return bool(db.rows("SELECT 1 FROM employees WHERE manager_id = ? LIMIT 1", (employee_id,), path))
