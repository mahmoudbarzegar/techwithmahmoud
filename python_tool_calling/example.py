import json
import os

import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"  # the model used in Groq's tool-calling docs
HEADERS = {"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}

# ---------------------------------------------------------------
# PART 1: a fake job board (this stands in for a real API or database)
# ---------------------------------------------------------------
JOBS = [
    {
        "id": 1,
        "title": "Backend Developer",
        "company": "Acme",
        "skills": ["python", "django"],
        "salary": 4000,
        "requirements": "3+ years Django, REST APIs, PostgreSQL",
    },
    {
        "id": 2,
        "title": "Data Engineer",
        "company": "DataCo",
        "skills": ["python", "sql"],
        "salary": 5000,
        "requirements": "SQL, Airflow, Python",
    },
    {
        "id": 3,
        "title": "Frontend Developer",
        "company": "WebWorks",
        "skills": ["react", "javascript"],
        "salary": 3500,
        "requirements": "React, TypeScript",
    },
]


# ---------------------------------------------------------------
# PART 2: normal Python functions. The model can ask us to run these.
# ---------------------------------------------------------------
def search_jobs(skill: str) -> list[dict]:
    skill = skill.lower()
    return [
        {"id": j["id"], "title": j["title"], "company": j["company"], "salary": j["salary"]}
        for j in JOBS
        if skill in j["skills"]
    ]


def get_job_details(job_id: int) -> dict:
    for job in JOBS:
        if job["id"] == int(job_id):  # int() because small models sometimes send "2" as text
            return job
    return {"error": f"No job with id {job_id}"}


AVAILABLE_FUNCTIONS = {"search_jobs": search_jobs, "get_job_details": get_job_details}


# ---------------------------------------------------------------
# PART 3: descriptions. This is ALL the model sees, never your code.
# ---------------------------------------------------------------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_jobs",
            "description": "Search the job board for jobs that require a skill. Returns id, title, company and salary.",
            "parameters": {
                "type": "object",
                "properties": {"skill": {"type": "string", "description": "Skill name, e.g. python"}},
                "required": ["skill"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_job_details",
            "description": "Get the full details and requirements of one job by its id.",
            "parameters": {
                "type": "object",
                "properties": {"job_id": {"type": "integer", "description": "The job id from search_jobs"}},
                "required": ["job_id"],
            },
        },
    },
]


# ---------------------------------------------------------------
# PART 4: the loop. Ask the model, run any tool it requests, repeat.
# ---------------------------------------------------------------
def ask(question: str) -> str:
    messages = [
        {"role": "system", "content": "You are a job assistant. Use the tools to look up jobs. Never invent jobs."},
        {"role": "user", "content": question},
    ]

    for step in range(1, 6):  # safety limit: max 5 rounds
        response = requests.post(
            GROQ_URL,
            headers=HEADERS,
            json={"model": MODEL, "messages": messages, "tools": TOOLS},
            timeout=60,
        )

        response.raise_for_status()

        reply = response.json()["choices"][0]["message"]
        messages.append(reply)  # keep the model's message in the history

        tool_calls = reply.get("tool_calls")
        if not tool_calls:  # no tool requested -> this is the final answer
            return reply["content"]

        for call in tool_calls:
            name = call["function"]["name"]
            function = AVAILABLE_FUNCTIONS.get(name)
            try:
                args = json.loads(call["function"]["arguments"])
                result = function(**args) if function else {"error": f"Unknown tool {name}"}
            except Exception as error:  # never crash because of the model's bad arguments
                result = {"error": str(error)}

            print(f"  step {step}: {name}({call['function']['arguments']}) -> {result}")
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "name": name,
                    "content": json.dumps(result),
                }
            )

    return "Stopped: too many steps."


if __name__ == "__main__":
    questions = [
        "Are there any Django jobs?",  # one tool call
        "Find Python jobs and give me the requirements of the best paying one.",  # two calls in a row
        "What is the capital of France?",  # no tool needed
    ]
    for q in questions:
        print(f"\nQUESTION: {q}")
        print(f"ANSWER: {ask(q)}")
