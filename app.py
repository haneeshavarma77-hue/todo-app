import os
import uuid
from datetime import datetime, timezone

import boto3
from flask import Flask, request, render_template_string

app = Flask(__name__)

# ---------------------------------------------------------------------------
# DynamoDB configuration from environment variables
# ---------------------------------------------------------------------------
DYNAMODB_TABLE = os.environ.get("DYNAMODB_TABLE", "todosdb")
AWS_REGION     = os.environ.get("AWS_REGION", "ap-south-1")

# boto3 uses the ECS task role automatically via its default credential chain.
# No credentials are hardcoded here.
_dynamodb  = boto3.resource("dynamodb", region_name=AWS_REGION)
_table     = _dynamodb.Table(DYNAMODB_TABLE)


# ---------------------------------------------------------------------------
# DynamoDB helpers
# ---------------------------------------------------------------------------
def list_todos():
    """Return all todos sorted newest-first."""
    response = _table.scan()
    items = response.get("Items", [])
    # Paginate if the result set is large
    while "LastEvaluatedKey" in response:
        response = _table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response.get("Items", []))
    # Sort by created_at descending (ISO-8601 strings sort correctly)
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items


def add_todo(task: str):
    """Insert a new todo item."""
    _table.put_item(Item={
        "id":         str(uuid.uuid4()),
        "task":       task,
        "done":       False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })


def mark_todo_done(todo_id: str):
    """Set done=True on the given todo."""
    _table.update_item(
        Key={"id": todo_id},
        UpdateExpression="SET done = :val",
        ExpressionAttributeValues={":val": True},
    )


def delete_todo(todo_id: str):
    """Delete a todo by its string ID."""
    _table.delete_item(Key={"id": todo_id})


# ---------------------------------------------------------------------------
# HTML template (preserved from original)
# ---------------------------------------------------------------------------
HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>To-Do App</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: Arial, sans-serif; background: #f4f6f8; display: flex;
           justify-content: center; padding: 40px 16px; }
    .container { background: #fff; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,.12);
                 padding: 32px; width: 100%; max-width: 560px; }
    h1 { font-size: 1.6rem; margin-bottom: 24px; color: #333; }
    form { display: flex; gap: 8px; margin-bottom: 24px; }
    input[type=text] { flex: 1; padding: 10px 12px; border: 1px solid #ccc;
                       border-radius: 4px; font-size: 1rem; }
    button { padding: 10px 18px; border: none; border-radius: 4px;
             cursor: pointer; font-size: .9rem; }
    .btn-add  { background: #4CAF50; color: #fff; }
    .btn-done { background: #2196F3; color: #fff; padding: 6px 12px; }
    .btn-del  { background: #f44336; color: #fff; padding: 6px 12px; }
    ul { list-style: none; }
    li { display: flex; align-items: center; gap: 8px; padding: 10px 0;
         border-bottom: 1px solid #eee; }
    li:last-child { border-bottom: none; }
    .task-text { flex: 1; font-size: 1rem; color: #333; }
    .task-text.done { text-decoration: line-through; color: #999; }
    .badge { font-size: .75rem; padding: 2px 8px; border-radius: 12px; }
    .badge-done    { background: #e8f5e9; color: #388e3c; }
    .badge-pending { background: #fff3e0; color: #e65100; }
  </style>
</head>
<body>
  <div class="container">
    <h1>&#9989; To-Do List</h1>
    <form action="/add" method="post">
      <input type="text" name="task" placeholder="Add a new task…" required />
      <button type="submit" class="btn-add">Add</button>
    </form>
    <ul>
      {% for todo in todos %}
      <li>
        <span class="task-text {% if todo.done %}done{% endif %}">{{ todo.task }}</span>
        <span class="badge {% if todo.done %}badge-done{% else %}badge-pending{% endif %}">
          {% if todo.done %}Done{% else %}Pending{% endif %}
        </span>
        {% if not todo.done %}
        <form action="/done/{{ todo.id }}" method="post" style="margin:0">
          <button type="submit" class="btn-done">&#10003; Done</button>
        </form>
        {% endif %}
        <form action="/delete/{{ todo.id }}" method="post" style="margin:0">
          <button type="submit" class="btn-del">&#128465;</button>
        </form>
      </li>
      {% endfor %}
    </ul>
  </div>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Flask routes (same paths as before; ID is now a string UUID)
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    todos = list_todos()
    return render_template_string(HTML, todos=todos)


@app.route("/add", methods=["POST"])
def add_task():
    task = request.form.get("task", "").strip()
    if task:
        add_todo(task)
    return ("", 302, {"Location": "/"})


@app.route("/done/<string:todo_id>", methods=["POST"])
def mark_done(todo_id):
    mark_todo_done(todo_id)
    return ("", 302, {"Location": "/"})


@app.route("/delete/<string:todo_id>", methods=["POST"])
def delete_task(todo_id):
    delete_todo(todo_id)
    return ("", 302, {"Location": "/"})


@app.route("/health")
def health():
    return "ok", 200


# ---------------------------------------------------------------------------
# Entry point (direct run only; production uses Gunicorn)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
