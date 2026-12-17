from pydantic import BaseModel, Field


class SelectedPreferencesRequest(BaseModel):
    ids: list[str] = Field(max_length=100)


class PreferenceIngredientOut(BaseModel):
    id: str
    name: str
    code: str | None = None
    category: str
    description: str
    legacy_ids: list[str] = Field(default_factory=list)


class SaveAnonymousPreferencesRequest(BaseModel):
    excluded_ingredient_ids: list[str] = Field(alias="excludedIngredientIds")


class SaveAnonymousPreferencesResponse(BaseModel):
    status: str
    message: str
