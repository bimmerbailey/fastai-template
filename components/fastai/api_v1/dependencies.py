from typing import Annotated

from fastapi import Depends, Request
from pydantic_ai import Agent

from fastai.agents.dependencies import AgentDeps
from fastai.agents.settings import AgentSettings
from fastai.auth.settings import AuthSettings
from fastai.embeddings.core import KnowledgeBase


def get_agent(request: Request) -> Agent[AgentDeps, str]:
    """Retrieve the agent instance from application state."""
    agent: Agent[AgentDeps, str] = request.app.state.agent
    return agent


def get_agent_settings(request: Request) -> AgentSettings:
    """Retrieve agent settings from application state."""
    settings: AgentSettings = request.app.state.agent_settings
    return settings


def get_knowledge_base(request: Request) -> KnowledgeBase:
    """Retrieve the KnowledgeBase from application state."""
    kb: KnowledgeBase = request.app.state.knowledge_base
    return kb


def get_auth_settings(request: Request) -> AuthSettings:
    """Retrieve auth settings from application state."""
    settings: AuthSettings = request.app.state.auth_settings
    return settings


AgentDep = Annotated[Agent[AgentDeps, str], Depends(get_agent)]
AgentSettingsDep = Annotated[AgentSettings, Depends(get_agent_settings)]
KnowledgeBaseDep = Annotated[KnowledgeBase, Depends(get_knowledge_base)]
AuthSettingsDep = Annotated[AuthSettings, Depends(get_auth_settings)]
