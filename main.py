from unittest import result

from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from app.security import verify_password, create_access_token
from app.database import engine, get_db
from app.models import Base, User, Comment, Post, Tag
from app.schemas import UserCreate, UserOut, Token, PostCreate, PostOut, CommentCreate, CommentOut
from app.security import hash_password, verify_password, create_access_token
from app.database import settings
from jose import JWTError, jwt
from typing import List

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="Platform Blog API", lifespan=lifespan)



@app.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register_user(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    query = select(User).where((User.email == user_data.email) | (User.username == user_data.username))
    result = await db.execute(query)
    existing_user = result.scalar_one_or_none()

    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="пользователь с таким именем или email уже существует")

    hashed_pwd = hash_password(user_data.password)

    new_user = User(
        email=user_data.email,
        username=user_data.username,
        hashed_password=hashed_pwd
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user

@app.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    query = select(User).where((User.username == form_data.username) | (User.email == form_data.username))
    result = await db.execute(query)
    user = result.scalar_one_or_none()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="неверный логин или пароль", headers={"WWW-Authenticate": "Bearer"})

    access_token = create_access_token(data={"sub": str(user.id)})
    return {"access_token": access_token, "token_type": "bearer"}

async def get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)) -> User:
    credentials_exception = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="не удалось проверить учетные данные", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    query = select(User).where((User.id == int(user_id)))
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if user is None:
        raise credentials_exception
    return user

@app.get("/users/me", response_model=UserOut)
def read_users_me(current_user: User = Depends(get_current_user)):
    return current_user

@app.post("/posts", response_model=PostOut, status_code=status.HTTP_201_CREATED)
async def create_post(post_data: PostCreate, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    new_post = Post(
        title=post_data.title,
        content=post_data.content,
        author_id=current_user.id
    )
    if post_data.tags:
        for tag_name in post_data.tags:
            clean_name = tag_name.strip().lower()
            tag_query = select(Tag).where((Tag.name == clean_name))
            tag_result = await db.execute(tag_query)
            existing_tag = tag_result.scalar_one_or_none()
            if existing_tag:
                new_post.tags.append(existing_tag)
            else:
                new_tag = Tag(name=clean_name)
                new_post.tags.append(new_tag)
    db.add(new_post)
    await db.commit()
    await db.refresh(new_post)
    return new_post

@app.get("/posts", response_model=List[PostOut])
async def get_posts(db: AsyncSession = Depends(get_db), limit: int = 10, skip: int = 0, search: str = ""):
    query = select(Post)
    if search:
        query = query.filter(Post.title.ilike(f"%{search}%"))

    query = query.order_by(Post.created_at.desc()).limit(limit).offset(skip)
    result = await db.execute(query)
    posts = result.scalars().all()
    return posts

@app.put("/posts/{post_id}", response_model=PostOut)
async def update_post(
        post_id: int,
        post_data: PostCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user)):
    query = select(Post).where((Post.id == post_id))
    result = await db.execute(query)
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=403, detail="пост не найден")
    if post.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="ты не автор этого поста")
    post.title = post_data.title
    post.content = post_data.content

    if post_data.tags is not None:
        post.tags.clear()
        for tag_name in post_data.tags:
            clean_name = tag_name.strip().lower()
            tag_query = select(Tag).where((Tag.name == clean_name))
            tag_result = await db.execute(tag_query)
            existing_tag = tag_result.scalar_one_or_none()
            if existing_tag:
                post.tags.append(existing_tag)
            else:
                new_tag = Tag(name=clean_name)
                post.tags.append(new_tag)
    await db.commit()
    await db.refresh(post)
    return post

@app.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    query = select(Post).where((Post.id == post_id))
    result = await db.execute(query)
    post = result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="пост не найден")
    if post.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="это не твой пост")

    await db.delete(post)
    await db.commit()
    return None


@app.post("/posts/{post_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def create_comment(
        post_id: int,
        comment_data: CommentCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    post_query = select(Post).where((Post.id == post_id))
    post_result = await db.execute(post_query)
    post = post_result.scalar_one_or_none()

    if not post:
        raise HTTPException(status_code=404, detail="пост не найден")

    new_comment = Comment(
        text=comment_data.text,
        post_id=post.id,
        author_id=current_user.id
    )
    db.add(new_comment)
    await db.commit()
    await db.refresh(new_comment)
    return new_comment

@app.get("/posts/{post_id}/comments", response_model=List[CommentOut])
async def get_comments(
        post_id: int,
        db: AsyncSession = Depends(get_db),
        limit: int = 10,
        skip: int = 0,
):
    post_query = select(Post).where((Post.id == post_id))
    post_result = await db.execute(post_query)
    post = post_result.scalar_one_or_none()
    if not post:
        raise HTTPException(status_code=404, detail="пост не найден")

    query = (
        select(Comment)
        .where(Comment.post_id == post.id)
        .order_by(Comment.created_at.desc())
        .limit(limit)
        .offset(skip)
    )
    result = await db.execute(query)
    comments = result.scalars().all()
    return comments