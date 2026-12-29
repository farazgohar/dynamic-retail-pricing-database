from flask_login import UserMixin
from psycopg.rows import dict_row
from ..db import get_db

class User(UserMixin):
    def __init__(self, user_id, full_name, email, role):
        self.id = user_id
        self.full_name = full_name
        self.email = email
        self.role = role

    @staticmethod
    def get(user_id):
        with get_db().cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT user_id, full_name, email, role FROM users WHERE user_id = %s",
                (user_id,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return User(row["user_id"], row["full_name"], row["email"], row["role"])

    @staticmethod
    def find_by_email(email):
        with get_db().cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT user_id, full_name, email, role, password_hash "
                "FROM users WHERE email = %s",
                (email,),
            )
            return cur.fetchone()
