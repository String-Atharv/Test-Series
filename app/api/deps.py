# dependency to take access token from every request , extract user from it and allow user to access the api-endpoint if user is authorized

from app.core.config import setting
import jwt
from starlette.status import HTTP_401_UNAUTHORIZED
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.user_repo import UserRepository
from app.models import User
from fastapi.security.oauth2 import OAuth2PasswordBearer
from fastapi import Depends
from app.database.session import get_db
from app.core.logging import user_id_ctx
from app.core.exceptions import AuthenticationError,PermissionDeniedError
from app.models import UserRole


oauth2_scheme=OAuth2PasswordBearer(tokenUrl="/users/authenticate")
#tokenUrl : this api-endpoint is called to get the jwt token 
#OAuth2PasswordBearer:that extracts a Bearer token from the request's Authorization header.
async def get_current_user_from_jwt(token:str=Depends(oauth2_scheme),db:AsyncSession=Depends(get_db))-> User:
    try:
        #decode the jwt token to payload
        payload=jwt.decode(token,setting.JWT_SECRET_KEY,algorithms=[setting.JWT_ALGORITHM])

        #extract the user_id from paylod
        id=payload.get("sub")
        if id is None:
            raise AuthenticationError("Could not validate credentials")
    except jwt.PyJWTError:
        raise AuthenticationError("Could not validate credentials")

    #fetch the user from db
    user=await UserRepository.get_user_by_id(db,id)
    if user is None:
        raise AuthenticationError("Could not validate credentials")
    if user.is_active==False:
        raise AuthenticationError("User is not active")
    user_id_ctx.set(str(user.id))
    return user


def require_roles(*roles: UserRole):
    """
    Role-based access control dependency.
    Raises 403 Forbidden if the current user does not have one of the required roles.
    """
    # require_roles() dependency returns the _check_roles()(it checks if the current user has provided roles or not)
    async def _check_roles(current_user: User = Depends(get_current_user_from_jwt)):
        if current_user.role not in roles:
            role_names = [r.value for r in roles]
            raise PermissionDeniedError(f"Insufficient permissions. Required roles: {', '.join(role_names)}")
        return current_user
    return _check_roles

# Convenience dependencies for common roles

get_current_teacher = require_roles(UserRole.TEACHER,UserRole.ADMIN) # teacher and admin can have teacher level authority
get_current_admin=require_roles(UserRole.ADMIN) # only admin can have admin level authority






    

