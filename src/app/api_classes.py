from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class HealthGetResponse(BaseModel):
    status: str = Field(description='Server status')
    time: datetime = Field(description='Current daytime as UTC')


class AdditionalMetadataParams(BaseModel):
    format: str
    endpoint: str
    protocol: str


class HarvestParams(BaseModel):
    metadata_prefix: str
    set: Optional[list[str]] = None
    additional_metadata_params: Optional[AdditionalMetadataParams] = None


class EndpointConfig(BaseModel):
    name: str
    harvest_url: str
    harvest_params: HarvestParams
    code: str
    protocol: str


class Config(BaseModel):
    endpoints_configs: list[EndpointConfig]


class HarvestEventCreateRequest(BaseModel):
    record_identifier: str
    datestamp: datetime
    raw_metadata: str  # XML
    additional_metadata: Optional[str] = None  # XML or JSON (stringified)
    harvest_url: str
    repo_code: str
    harvest_run_id: str
    is_deleted: bool


class HarvestEventCreateResponse(BaseModel):
    id: str


class HarvestRunCreateRequest(BaseModel):
    harvest_url: str


class HarvestRun(BaseModel):
    id: Optional[str] = Field(default=None, description='ID of the harvest run')

    status: Optional[str] = Field(default=None, description='Status of the harvest run: open|closed|failed')
    harvest_url: str
    depends_on_endpoint_id: str | None = Field(
        default=None,
        description='ID of the master endpoint that must be harvested before this endpoint, if configured',
    )
    from_date: Optional[datetime]
    until_date: Optional[datetime]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    should_be_harvested: bool = Field(
        description='Whether this endpoint should be harvested now, may based on is_active and harvest_schedule'
    )


class HarvestRunGetResponse(BaseModel):
    harvest_runs: Optional[list[HarvestRun]]


class HarvestRunCreateResponse(BaseModel):
    id: str = Field(description='ID of the new harvest run')
    from_date: Optional[datetime] = Field(None, description='From date for selective harvesting')
    until_date: datetime = Field(description='Until date for selective harvesting')
    endpoint_config: EndpointConfig = Field(description='Description of the endpoint used for harvesting')
    master_set_identifiers: list[str] | None = Field(
        None, description='List of master set identifiers if this is a dependent endpoint'
    )


class HarvestRunCloseRequest(BaseModel):
    id: str = Field(description='ID of the harvest run to close')
    success: bool = Field(description='Indicates if the harvest run was successful')
    started_at: datetime = Field(description='Start date of the harvest')
    completed_at: datetime = Field(description='End date of the harvest')


class HarvestRunCloseResponse(BaseModel):
    id: str = Field(description='ID of the closed harvest run')


class RepositoryCreateRequest(BaseModel):
    code: str = Field(description='Unique short code of the repository, e.g. DANS')
    name: str = Field(description='Full name of the repository')
    description: Optional[str] = Field(default=None, description='Free-text description of the repository')
    base_url: Optional[str] = Field(
        default=None, description="URL of the repository's own website (not the OAI-PMH harvest endpoint)"
    )


class RepositoryResponse(BaseModel):
    id: UUID = Field(description='ID of the repository')
    name: str = Field(description='Full name of the repository')
    code: str = Field(description='Unique short code of the repository')
    description: Optional[str] = Field(default=None, description='Free-text description of the repository')
    base_url: Optional[str] = Field(
        default=None, description="URL of the repository's own website (not the OAI-PMH harvest endpoint)"
    )


class EndpointCreateRequest(BaseModel):
    repository_id: UUID = Field(description='ID of the repository the endpoint belongs to')
    name: str = Field(description='Unique name of the endpoint')
    harvest_url: str = Field(description='Base URL of the endpoint')
    protocol: str = Field(description='Harvest protocol, e.g. OAI-PMH')
    scientific_discipline: str = Field(description='Scientific discipline of the endpoint')
    is_active: Optional[bool] = Field(
        default=None, description='None = waiting for review, True = approved, False = failed'
    )
    harvest_params: HarvestParams = Field(description='Parameters used by the harvester')
    harvest_interval_days: int = Field(default=7, description='Harvest schedule in days')
    description: Optional[str] = Field(default=None, description='Validation result or failure reason')


class EndpointUpdateRequest(BaseModel):
    is_active: Optional[bool] = Field(
        default=None, description='None = waiting for review, True = approved, False = failed'
    )
    description: Optional[str] = Field(default=None, description='Validation result or failure reason')
    harvest_params: Optional[HarvestParams] = Field(default=None, description='Parameters used by the harvester')


class EndpointResponse(BaseModel):
    id: UUID = Field(description='ID of the endpoint')
    repository_id: UUID = Field(description='ID of the repository the endpoint belongs to')
    name: str = Field(description='Unique name of the endpoint')
    description: Optional[str] = Field(default=None, description='Validation result or failure reason')
    harvest_url: str = Field(description='Base URL of the endpoint')
    protocol: str = Field(description='Harvest protocol, e.g. OAI-PMH')
    scientific_discipline: Optional[str] = Field(default=None, description='Scientific discipline of the endpoint')
    harvest_params: HarvestParams = Field(description='Parameters used by the harvester')
    is_active: Optional[bool] = Field(
        default=None, description='None = waiting for review, True = approved, False = failed'
    )
    created_at: Optional[datetime] = Field(default=None, description='When the endpoint was created')
    updated_at: Optional[datetime] = Field(default=None, description='When the endpoint was last updated')


class DependencyNotHarvestedError(Exception):
    """Raised when an endpoint depends on a master endpoint that has no completed harvest run yet."""

    def __init__(self, message: str, dependency: str) -> None:
        self.message = message
        super().__init__(self.message)
        self.dependency = dependency
