from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from typing import Optional
import pyodbc
import requests
import secrets
import time
import os

app = FastAPI(
    title="Country Trust - ProfileService API",
    description="RESTful microservice for managing Trail App user profiles, preferences, and roles.",
    version="1.1.0"
)

# --- DATABASE CONNECTION ---
# Uses environment variables when running in Docker, or defaults to local SSMS Windows Auth
DB_SERVER = os.getenv("DB_SERVER", "localhost")
DB_NAME = os.getenv("DB_NAME", "ProfileServiceDB")
DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

def get_db_connection():
    # Automatically picks whichever SQL Server ODBC driver is installed on Windows/Linux
    drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
    driver = drivers[-1] if drivers else "ODBC Driver 17 for SQL Server"
    
    if DB_USER and DB_PASSWORD:
        conn_str = (
            f"DRIVER={{{driver}}};SERVER={DB_SERVER};DATABASE={DB_NAME};"
            f"UID={DB_USER};PWD={DB_PASSWORD};TrustServerCertificate=yes;"
        )
    else:
        conn_str = (
            f"DRIVER={{{driver}}};SERVER={DB_SERVER};DATABASE={DB_NAME};"
            f"Trusted_Connection=yes;TrustServerCertificate=yes;"
        )
    return pyodbc.connect(conn_str)

# --- PYDANTIC MODELS (Input Validation against OWASP Top 10) ---
class LoginRequest(BaseModel):
    email: str = Field(..., example="grace@plymouth.ac.uk")
    password: str = Field(..., example="ISAD123!")

class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=50, example="NewHiker123")

class UserUpdate(BaseModel):
    username: str = Field(..., min_length=2, max_length=50, example="Tim Berners-Lee")
    email: Optional[str] = Field(None, max_length=100, example="tim@plymouth.ac.uk")
    role: Optional[str] = Field(None, max_length=30, example="General User")
    location_id: Optional[int] = Field(None, example=2)

# --- SESSION & ROLE-BASED ACCESS CONTROL (OWASP A01 Mitigation) ---
ACTIVE_SESSIONS: dict[str, dict] = {}
SESSION_TTL_SECONDS = 60 * 30  # 30-minute session expiry
security = HTTPBearer(auto_error=False)

def _issue_session(user_id: int, role: str) -> str:
    token = secrets.token_hex(32)
    ACTIVE_SESSIONS[token] = {
        "user_id": user_id,
        "role": role,
        "expires_at": time.time() + SESSION_TTL_SECONDS
    }
    return token

def _get_session(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> dict:
    if not creds or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header.")
    sess = ACTIVE_SESSIONS.get(creds.credentials)
    if not sess:
        raise HTTPException(status_code=401, detail="Invalid session token.")
    if sess["expires_at"] < time.time():
        ACTIVE_SESSIONS.pop(creds.credentials, None)
        raise HTTPException(status_code=401, detail="Session token expired.")
    return sess

def require_admin(session: dict = Depends(_get_session)) -> dict:
    if session["role"] != "Administrator":
        raise HTTPException(status_code=403, detail="Access denied: Administrator role required.")
    return session

def owner_or_admin(user_id: int, session: dict = Depends(_get_session)) -> dict:
    if session["role"] != "Administrator" and session["user_id"] != user_id:
        raise HTTPException(status_code=403, detail="Access denied: You may only access your own profile.")
    return session

# --- INTERNAL DB UPDATE HELPER ---
def _perform_user_update(user_id: int, data: UserUpdate, allow_role_change: bool = False):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT UserID, Role FROM CW2.Users WHERE UserID = ?", (user_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="User profile not found.")

    # Only administrators can modify roles; general users retain their existing role
    effective_role = data.role if (allow_role_change and data.role) else existing[1]

    cursor.execute(
        "EXEC CW2.UpdateUser @UserID = ?, @Username = ?, @Email = ?, @Role = ?, @LocationID = ?",
        (user_id, data.username, data.email, effective_role, data.location_id)
    )
    conn.commit()
    conn.close()
    return {"message": "Profile updated successfully", "user_id": user_id}

# --- ENDPOINTS ---

@app.post("/auth/login", tags=["Authentication"])
def login(credentials: LoginRequest):
    """Authenticates user via the Plymouth Authenticator API and issues a session Bearer token."""
    auth_url = "https://web.socem.plymouth.ac.uk/COMP2001/auth/api/users"
    try:
        resp = requests.post(auth_url, json={"email": credentials.email, "password": credentials.password}, timeout=10)
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Authenticator API unreachable: {str(e)}")

    # Authenticator API returns ["Verified", "True"] on valid credentials
    if resp.status_code != 200 or "True" not in resp.text:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT UserID, Username, Email, Role FROM CW2.Users WHERE Email = ?", (credentials.email,))
    user = cursor.fetchone()
    conn.close()

    if not user:
        raise HTTPException(status_code=404, detail="Authenticated externally, but no local Trail App profile exists.")

    token = _issue_session(user_id=user[0], role=user[3])

    return {
        "message": "Authentication successful",
        "access_token": token,
        "token_type": "bearer",
        "expires_in": SESSION_TTL_SECONDS,
        "user_id": user[0],
        "username": user[1],
        "email": user[2],
        "role": user[3]
    }

@app.post("/users", status_code=201, tags=["General User"])
def create_user_profile(user: UserCreate):
    """User Story: As a new user, I wish to create my profile with only a username."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("EXEC CW2.CreateUser @Username = ?", (user.username,))
        new_id_row = cursor.fetchone()
        conn.commit()
        new_id = int(new_id_row[0]) if new_id_row else None
    except pyodbc.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Username already exists.")
    conn.close()
    return {"message": "Profile created successfully", "user_id": new_id, "username": user.username}

@app.get("/users/{user_id}", tags=["General User"])
def get_user_profile(user_id: int, session: dict = Depends(owner_or_admin)):
    """User Story: As a user, I wish to view my profile page to review my statistics and saved trails."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("EXEC CW2.ReadUserById @UserID = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="User profile not found.")

    # Fetch preferred activities
    cursor.execute("""
        SELECT a.ActivityName FROM CW2.UserActivities ua
        JOIN CW2.Activities a ON ua.ActivityID = a.ActivityID
        WHERE ua.UserID = ?
    """, (user_id,))
    activities = [r[0] for r in cursor.fetchall()]

    # Fetch saved trails
    cursor.execute("SELECT SavedTrailID, TrailName, DateSaved FROM CW2.SavedTrails WHERE UserID = ?", (user_id,))
    saved_trails = [{"trail_id": r[0], "trail_name": r[1], "date_saved": str(r[2])} for r in cursor.fetchall()]
    conn.close()

    return {
        "user_id": row[0],
        "username": row[1],
        "email": row[2],
        "role": row[3],
        "statistics": {
            "total_distance_km": float(row[4]),
            "completed_trails_count": row[5]
        },
        "location": {"city": row[6], "region": row[7]} if row[6] else None,
        "preferred_activities": activities,
        "saved_trails": saved_trails
    }

@app.put("/users/{user_id}", tags=["General User"])
def update_user_profile(user_id: int, data: UserUpdate, session: dict = Depends(owner_or_admin)):
    """User Story: As a user, I want to update my profile information, such as username and preferences."""
    return _perform_user_update(user_id, data, allow_role_change=False)

@app.delete("/users/{user_id}", tags=["General User"])
def delete_user_profile(user_id: int, session: dict = Depends(owner_or_admin)):
    """User Story: As a user, I want to delete my profile and all associated data."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT UserID FROM CW2.Users WHERE UserID = ?", (user_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="User profile not found.")

    cursor.execute("EXEC CW2.DeleteUser @UserID = ?", (user_id,))
    conn.commit()
    conn.close()
    return {"message": f"User {user_id} and all associated data deleted."}

# --- ADMINISTRATOR ENDPOINTS ---

@app.get("/admin/users", tags=["Administrator"])
def admin_view_all_users(session: dict = Depends(require_admin)):
    """Admin Story: As an administrator, I wish to view any user's profile."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("EXEC CW2.ReadAllUsers")
    rows = cursor.fetchall()
    conn.close()
    return [
        {
            "user_id": r[0], "username": r[1], "email": r[2], "role": r[3],
            "total_distance_km": float(r[4]), "completed_trails_count": r[5],
            "city": r[6], "region": r[7]
        }
        for r in rows
    ]

@app.put("/admin/users/{user_id}", tags=["Administrator"])
def admin_edit_user(user_id: int, data: UserUpdate, session: dict = Depends(require_admin)):
    """Admin Story: As an administrator, I wish to edit a user's profile."""
    return _perform_user_update(user_id, data, allow_role_change=True)

@app.delete("/admin/users/{user_id}", tags=["Administrator"])
def admin_delete_user(user_id: int, session: dict = Depends(require_admin)):
    """Admin Story: As an administrator, I wish to delete a user's profile."""
    return delete_user_profile(user_id, session=session)