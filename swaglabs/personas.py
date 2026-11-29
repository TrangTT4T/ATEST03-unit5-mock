"""The demo accounts ("personas") of Swag Labs, by the name the suite uses for them.

The real usernames and the password are not in the repository: they come from the environment
(``.env`` locally, repository secrets in CI), see ``swaglabs.config``.

Each persona is the same shop with different built-in behaviour, which makes them a ready-made
fault-injection matrix: the suite runs once per persona (``--persona``) and the findings register
says which scenarios each persona is expected to break.
"""

from __future__ import annotations

from enum import StrEnum


class Persona(StrEnum):
    STANDARD = "standard-user"
    LOCKED_OUT = "locked-out-user"
    PROBLEM = "problem-user"
    PERFORMANCE_GLITCH = "performance-glitch-user"
    ERROR = "error-user"
    VISUAL = "visual-user"

    @property
    def username_variable(self) -> str:
        """The environment variable (.env) that holds this account's username, e.g. SWAG_PROBLEM_USERNAME.

        The same names as in the other course repositories, so one .env serves them all.
        """
        return "SWAG_USERNAME" if self is Persona.STANDARD else f"SWAG_{self.name}_USERNAME"

    @property
    def can_log_in(self) -> bool:
        return self is not Persona.LOCKED_OUT

    @classmethod
    def runnable(cls) -> list[Persona]:
        """Personas the whole suite can run as (a locked-out user cannot get past the login page)."""
        return [p for p in cls if p.can_log_in]

    @classmethod
    def parse(cls, name: str) -> Persona:
        try:
            return cls(name)
        except ValueError:
            raise ValueError(f"unknown persona {name!r}; one of {[p.value for p in cls]}") from None
