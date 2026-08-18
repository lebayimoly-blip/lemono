from functools import wraps
from flask import redirect, session


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'admin' not in session:
            return redirect('/')
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get('role') != 'admin':
            return "⛔ Accès réservé aux administrateurs", 403
        return f(*args, **kwargs)
    return wrapper
