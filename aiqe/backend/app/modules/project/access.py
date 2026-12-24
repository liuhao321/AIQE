from types import SimpleNamespace
ROLES={'owner','admin','member','viewer'}
def admin(user): return user.get('is_admin',False) or user.get('username')=='admin'
def visible(db,user): return []
def current(db,user,project_id): return SimpleNamespace(id=project_id,name='')
def authorize(db,user,project_id,manage=False): return current(db,user,project_id)
def prefer(db,user_id,project_id): return None
