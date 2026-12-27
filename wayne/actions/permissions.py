"""Permission policy for simulations. Risk levels never grant access."""
from enum import Enum
from types import MappingProxyType


class Permission(Enum):
    READ_ONE_FILE = "read one project file"
    OPEN_APP = "open one application"
    EDIT_ONE_FILE = "edit one project file"
    RUN_COMMAND = "run one command"
    DELETE_ONE_FILE = "delete one project file"


class Level(Enum):
    READ_ONLY = "read only"
    INTERACTIVE = "desktop interaction"
    MODIFY = "modify data"
    EXECUTE = "execute code"
    DESTRUCTIVE = "destructive"
    UNKNOWN = "unknown"


class Decision(Enum):
    """Internal events for the future user interface. Never parse from model text."""
    DENY = "deny"
    APPROVE_ONCE = "approve once"


_LEVELS = MappingProxyType({
    Permission.READ_ONE_FILE: Level.READ_ONLY,
    Permission.OPEN_APP: Level.INTERACTIVE,
    Permission.EDIT_ONE_FILE: Level.MODIFY,
    Permission.RUN_COMMAND: Level.EXECUTE,
    Permission.DELETE_ONE_FILE: Level.DESTRUCTIVE,
})


def level_for(permission):
    if type(permission) is not Permission:
        return Level.UNKNOWN
    return _LEVELS.get(permission, Level.UNKNOWN)


def can_simulate(permission):
    # Every additional capability needs an explicit policy decision.
    return (permission is Permission.READ_ONE_FILE
            and level_for(permission) is Level.READ_ONLY)
