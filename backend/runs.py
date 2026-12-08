"""Runs of the queue and their to-do lists."""

import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.db import Db, now

TodoStatus = Literal["pending", "in_progress", "done", "left_for_handler"]

RUN = "SELECT run_id, cap, status, summary, todos, started_at, finished_at FROM runs"


class NewRun(BaseModel):
    cap: int = Field(gt=0)


class Todo(BaseModel):
    content: str = Field(min_length=1)
    status: TodoStatus


class Todos(BaseModel):
    todos: list[Todo]


class Summary(BaseModel):
    summary: str = Field(min_length=1)


class Run(BaseModel):
    run_id: int
    cap: int
    status: Literal["running", "finished", "stopped"]
    summary: str
    todos: list[Todo]
    started_at: str
    finished_at: str | None


def run_of(connection: sqlite3.Connection, run_id: int) -> Run:
    """Return a run with its to-do list, or raise a 404."""
    found = connection.execute(f"{RUN} WHERE run_id = ?", (run_id,)).fetchone()
    if found is None:
        raise HTTPException(404, f"Run {run_id} not found")
    return Run.model_validate({**dict(found), "todos": json.loads(found["todos"])})


router = APIRouter()


@router.post("/runs", operation_id="start_run")
def start_run(new: NewRun, connection: Db) -> Run:
    """Start a run of the queue, clearing up after any run that never finished."""
    stopped = connection.execute(
        "UPDATE runs SET status = 'stopped', finished_at = ? WHERE status = 'running'",
        (now(),),
    )
    if stopped.rowcount:
        connection.execute(
            "UPDATE claims SET status = 'waiting' WHERE status = 'in_progress'"
        )
    cursor = connection.execute(
        "INSERT INTO runs (cap, status, summary, todos, started_at)"
        " VALUES (?, 'running', '', '[]', ?)",
        (new.cap, now()),
    )
    return run_of(connection, cursor.lastrowid or 0)


@router.get("/runs/latest", operation_id="get_latest_run")
def get_latest_run(connection: Db) -> Run | None:
    """Get the latest run of the queue with its to-do list, if there's been one."""
    found = connection.execute("SELECT MAX(run_id) AS run_id FROM runs").fetchone()
    return run_of(connection, found["run_id"]) if found["run_id"] else None


@router.post("/runs/{run_id}/todos", operation_id="record_todos")
def record_todos(run_id: int, todos: Todos, connection: Db) -> Run:
    """Replace a run's to-do list."""
    run_of(connection, run_id)
    connection.execute(
        "UPDATE runs SET todos = ? WHERE run_id = ?",
        (json.dumps([t.model_dump() for t in todos.todos]), run_id),
    )
    return run_of(connection, run_id)


@router.post("/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, summary: Summary, connection: Db) -> Run:
    """Finish a run with a short summary for the handlers."""
    if run_of(connection, run_id).status != "running":
        raise HTTPException(409, f"Run {run_id} has already finished")
    connection.execute(
        "UPDATE runs SET status = 'finished', summary = ?, finished_at = ?"
        " WHERE run_id = ?",
        (summary.summary, now(), run_id),
    )
    return run_of(connection, run_id)
