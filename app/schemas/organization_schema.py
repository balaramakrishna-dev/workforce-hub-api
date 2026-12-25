from typing import Optional, List
from pydantic import BaseModel, Field


class OrganizationSyncStats(BaseModel):
    """Statistics from organization sync operation"""
    total_from_api: int = Field(..., description="Total users fetched from Microsoft API")
    skipped_invalid: int = Field(..., description="Users skipped due to null jobTitle or missing required fields")
    created: int = Field(..., description="New users created in database")
    updated: int = Field(..., description="Existing users updated")
    reactivated: int = Field(..., description="Deleted/inactive users reactivated")
    deactivated: int = Field(..., description="Users deactivated (not in API response)")


class OrganizationSyncResponse(BaseModel):
    """Response schema for organization sync endpoint"""
    message: str = Field(..., description="Success message")
    stats: OrganizationSyncStats = Field(..., description="Sync operation statistics")


class OrganizationUserResponse(BaseModel):
    """Single organization user from Microsoft Graph API"""
    id: Optional[str] = Field(None, description="Microsoft user ID")
    mail: Optional[str] = Field(None, description="User email")
    userPrincipalName: Optional[str] = Field(None, description="User principal name")
    displayName: Optional[str] = Field(None, description="Display name")
    givenName: Optional[str] = Field(None, description="First name")
    surname: Optional[str] = Field(None, description="Last name")
    jobTitle: Optional[str] = Field(None, description="Job title")
    mobilePhone: Optional[str] = Field(None, description="Mobile phone")
    officeLocation: Optional[str] = Field(None, description="Office location")
    preferredLanguage: Optional[str] = Field(None, description="Preferred language")
    businessPhones: Optional[List[str]] = Field(None, description="Business phone numbers")
    photoUrl: Optional[str] = Field(None, description="Profile photo URL")


class OrganizationUsersResponse(BaseModel):
    """Response schema for fetching organization users"""
    users: List[OrganizationUserResponse] = Field(..., description="List of organization users")
    total_count: int = Field(..., description="Total number of users")
