"""Run configuration: command-line option > environment variable > default.

The demo accounts never come from the command line or a file in the repository (shell history,
CI logs, GitHub): usernames and password are read from the environment only, with ``.env``
(git-ignored; ``.env.example`` lists the names) loaded first for local runs.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from dotenv import load_dotenv

from swaglabs.personas import Persona

BASE_URL_ENV = "SWAGLABS_BASE_URL"
PASSWORD_ENV = "SWAG_PASSWORD"  # noqa: S105 - the NAME of the variable, not a password
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def add_options(parser: pytest.Parser) -> None:
    group = parser.getgroup("swaglabs", "Swag Labs mock project")
    group.addoption(
        "--persona",
        default=os.getenv("SWAGLABS_PERSONA", Persona.STANDARD.value),
        choices=[p.value for p in Persona.runnable()],
        help="demo account the suite runs as (env SWAGLABS_PERSONA)",
    )
    group.addoption(
        "--ui-timeout",
        type=int,
        default=int(os.getenv("SWAGLABS_UI_TIMEOUT_MS", "10000")),
        help="Playwright action/assertion timeout in milliseconds (env SWAGLABS_UI_TIMEOUT_MS)",
    )
    group.addoption(
        "--fail-on-uncovered",
        action="store_true",
        default=False,
        help="fail when a requirement has no scenario or a finding has no scenario that can detect it",
    )
    parser.addini("requirements_registry", "path to requirements.toml", default="requirements.toml")
    parser.addini("findings_register", "path to findings.toml", default="findings.toml")
    parser.addini("perf_budgets", "path to perf-budgets.toml", default="perf-budgets.toml")


def _ini(config: pytest.Config, name: str) -> str:
    """An ini value, or '' when no installed plugin declares that ini key."""
    try:
        return str(config.getini(name) or "")
    except ValueError:
        return ""


@dataclass(frozen=True)
class Settings:
    base_url: str
    persona: Persona
    ui_timeout_ms: int
    browser: str = "chromium"
    device: str = ""
    password: str = field(default="", repr=False)  # repr=False: never printed
    usernames: Mapping[Persona, str] = field(default_factory=dict, repr=False)

    @classmethod
    def from_pytest(cls, config: pytest.Config, environ: Mapping[str, str] | None = None) -> Settings:
        if environ is None:
            load_dotenv(ENV_FILE)  # local runs; never overrides a variable that is already set
            environ = os.environ
        base_url = (
            config.getoption("base_url", default=None)
            or environ.get(BASE_URL_ENV)
            or _ini(config, "base_url")
        )
        if not base_url:
            raise pytest.UsageError(f"base_url is not set (--base-url, {BASE_URL_ENV} or pyproject.toml)")
        timeout = int(config.getoption("ui_timeout"))
        if timeout < 1000:
            raise pytest.UsageError(f"--ui-timeout is in milliseconds; {timeout} is too small to be meant")
        browsers = config.getoption("browser", default=None) or ["chromium"]
        return cls(
            base_url=str(base_url).rstrip("/"),
            persona=Persona.parse(str(config.getoption("persona"))),
            ui_timeout_ms=timeout,
            browser=str(browsers[0]),
            device=str(config.getoption("device", default=None) or ""),
            password=environ.get(PASSWORD_ENV, ""),
            usernames={p: environ[p.username_variable] for p in Persona if environ.get(p.username_variable)},
        )

    def username(self, persona: Persona | None = None) -> str:
        """The username of ``persona`` (default: the persona under test), from the environment."""
        return self.usernames.get(persona or self.persona, "")

    def missing_variables(self) -> list[str]:
        """Environment variables a browser run still needs (empty list = ready)."""
        needed = {self.persona, Persona.STANDARD, Persona.LOCKED_OUT}  # the login rules use both
        missing = [p.username_variable for p in Persona if p in needed and p not in self.usernames]
        return missing + ([] if self.password else [PASSWORD_ENV])

    @property
    def label(self) -> str:
        """Short run name for reports and artifacts: ``problem-user-chromium``."""
        target = self.device.replace(" ", "-") if self.device else self.browser
        return f"{self.persona.value}-{target}"

    def public(self) -> dict[str, Any]:
        """Everything safe to write into a report (no password)."""
        return {
            "base_url": self.base_url,
            "persona": self.persona.value,
            "browser": self.browser,
            "device": self.device or None,
            "ui_timeout_ms": self.ui_timeout_ms,
        }
