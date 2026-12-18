"""The settings this app reads, including the logistics site's credentials."""

from typing import Annotated

from env import BaseEnv, WorkspaceSecret


class Env(BaseEnv):
    # All three come from the workspace secrets of the same names, set in Studio.
    logi_site_url: Annotated[str | None, WorkspaceSecret()] = None
    logi_site_login: Annotated[str | None, WorkspaceSecret()] = None
    logi_site_password: Annotated[str | None, WorkspaceSecret()] = None


env = Env()
