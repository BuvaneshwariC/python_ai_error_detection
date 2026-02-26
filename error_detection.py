from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List
import sys
from io import StringIO
import traceback
import os
from google import genai   # ✅ NEW Gemini SDK

app = FastAPI()

# Enable CORS (allows browser testing)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request model
class CodeRequest(BaseModel):
    code: str

# AI response model
class ErrorAnalysis(BaseModel):
    error_lines: List[int]


# ---------- STEP 1: Execute Python Code ----------
def execute_python_code(code: str) -> dict:
    """Run Python code and capture output or traceback."""
    old_stdout = sys.stdout
    sys.stdout = StringIO()

    try:
        exec(code)
        output = sys.stdout.getvalue()
        return {"success": True, "output": output}
    except Exception:
        output = traceback.format_exc()
        return {"success": False, "output": output}
    finally:
        sys.stdout = old_stdout


# ---------- STEP 2: Gemini Error Analyzer ----------
def analyze_error_with_ai(code: str, traceback_str: str) -> List[int]:
    """Use Gemini AI to detect exact error lines."""

    try:
        client = genai.Client(api_key=os.getenv("AIzaSyAYTEWDMXrQNbuqhG5SFVY-hOHJcaoj87A"))

        prompt = f"""
Analyze this Python code and traceback.
Return ONLY JSON in this format:

{{"error_lines":[3]}}

CODE:
{code}

TRACEBACK:
{traceback_str}
"""

        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )

        result = ErrorAnalysis.model_validate_json(response.text)
        max_user_line = len(code.split("\n"))
        filtered = [l for l in result.error_lines if l <= max_user_line]
        return filtered if filtered else [1]
        

    except Exception:
        # fallback: extract from traceback if AI fails
        lines = []
        for line in traceback_str.split("\n"):
            if "line " in line:
                try:
                    num = int(line.split("line ")[1].split(",")[0])
                    lines.append(num)
                except:
                    pass
        # keep only user-code line numbers
        max_user_line = len(code.split("\n"))
        filtered = [l for l in lines if l <= max_user_line]

        return filtered if filtered else [1]


# ---------- STEP 3: API Endpoint ----------
@app.post("/code-interpreter")
async def code_interpreter(request: CodeRequest):
    """Run code and analyze errors."""

    execution_result = execute_python_code(request.code)

    # If no error, return output
    if execution_result["success"]:
        return {
            "error": [],
            "result": execution_result["output"]
        }

    # Otherwise call AI
    error_lines = analyze_error_with_ai(
        request.code,
        execution_result["output"]
    )

    return {
        "error": error_lines,
        "result": execution_result["output"]
    }


# ---------- RUN SERVER ----------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)