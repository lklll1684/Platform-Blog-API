from pydantic import BaseModel, EmailStr, Field
from datetime import datetime
from typing import Optional, List

class TagOut(BaseModel):
    id: int
    name: str

    model_config = {f"from_attributes":True}

class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)


class UserOut(UserBase):
    id: int


    model_config = {"from_attributes": True}

class PostBase(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    content: str = Field(..., description="Markdown content")


class PostCreate(PostBase):
    tags: Optional[List[str]] = []

class PostOut(PostBase):
    id: int
    created_at: datetime
    author_id: int
    tags: List[TagOut] = []

    model_config = {"from_attributes": True}

class Token(BaseModel):
    access_token: str
    token_type: str

class CommentBase(BaseModel):
    text: str = Field(..., min_length=3, max_length=150)

class CommentCreate(CommentBase):
    pass

class CommentOut(CommentBase):
    id: int
    created_at: datetime
    author_id: int
    post_id: int

    model_config = {"from_attributes": True}