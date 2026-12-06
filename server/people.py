from server import db


def is_manager(employee_id: str, path=None) -> bool:
    return bool(db.rows("SELECT 1 FROM employees WHERE manager_id = ? LIMIT 1", (employee_id,), path))


def directory(path=None) -> list[dict]:
    return db.rows("SELECT employee_id, full_name, user_group_id FROM employees ORDER BY employee_id", (), path)
