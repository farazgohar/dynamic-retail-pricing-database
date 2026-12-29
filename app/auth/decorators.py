from functools import wraps
from flask import abort
from flask_login import current_user, login_required

def admin_required(view):
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wraps(view)(wrapper)
