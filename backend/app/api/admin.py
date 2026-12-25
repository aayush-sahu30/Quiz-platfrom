"""Admin REST routes: login, create quizzes, create rooms."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from .. import db
from ..auth.admin import check_password, issue_admin_token, require_admin
from ..rooms.manager import manager

router = APIRouter(prefix="/api/admin")


class LoginIn(BaseModel):
    password: str


class QuestionIn(BaseModel):
    body: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_option: int
    points: int = Field(default=10, ge=1, le=1000)
    time_limit_sec: int = Field(default=30, ge=5, le=300)

    @model_validator(mode="after")
    def _check_correct(self):
        if not 0 <= self.correct_option < len(self.options):
            raise ValueError("correct_option must be an index into options")
        return self


class QuizIn(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    questions: list[QuestionIn] = Field(min_length=1, max_length=100)


class RoomIn(BaseModel):
    quiz_id: int


@router.post("/login")
async def login(body: LoginIn):
    if not check_password(body.password):
        await asyncio.sleep(0.7)   # slows down password guessing
        raise HTTPException(401, "Wrong password")
    return {"token": issue_admin_token()}


@router.post("/quiz", dependencies=[Depends(require_admin)])
async def create_quiz(body: QuizIn):
    async with db.pool.acquire() as conn:
        async with conn.transaction():
            quiz_id = await conn.fetchval("INSERT INTO quiz (title) VALUES ($1) RETURNING id", body.title)
            await conn.executemany(
                """INSERT INTO question (quiz_id, position, body, options, correct_option, points, time_limit_sec)
                   VALUES ($1,$2,$3,$4,$5,$6,$7)""",
                [(quiz_id, i + 1, q.body, q.options, q.correct_option, q.points, q.time_limit_sec)
                 for i, q in enumerate(body.questions)],
            )
    return {"quiz_id": quiz_id}


@router.get("/quizzes", dependencies=[Depends(require_admin)])
async def list_quizzes():
    rows = await db.pool.fetch(
        """SELECT q.id, q.title, count(x.id) AS questions
           FROM quiz q LEFT JOIN question x ON x.quiz_id = q.id
           GROUP BY q.id ORDER BY q.id DESC"""
    )
    return [dict(r) for r in rows]


@router.post("/rooms", dependencies=[Depends(require_admin)])
async def create_room(body: RoomIn):
    try:
        room = await manager.create_room(db.pool, body.quiz_id)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"code": room.code}


@router.get("/rooms", dependencies=[Depends(require_admin)])
async def list_rooms():
    return [{"code": r.code, "status": r.status, "players": len(r.players)}
            for r in sorted(manager.by_id.values(), key=lambda r: -r.id)]
