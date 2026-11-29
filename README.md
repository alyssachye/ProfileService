# Country Trust - ProfileService Microservice (COMP2001)

A containerised Python FastAPI microservice for managing Trail App member profiles, preferences, and roles, backed by a Microsoft SQL Server database (`CW2` schema) and integrated with the Plymouth Authenticator API.

## Repository Structure
- `main.py` — FastAPI RESTful endpoints, input validation, and session token authentication.
- `setup_cw2.sql` — SQL Server script creating the `CW2` schema, tables, view, stored procedures, trigger, and seed data.
- `Dockerfile` — Container build instructions using `python:3.12-slim` and ODBC Driver 18 for SQL Server.
- `requirements.txt` — Python package dependencies (`fastapi`, `uvicorn`, `pyodbc`, `requests`, `pydantic`).

## Docker Hub Deployment
- **Docker Hub Image:** `alyssachye/profileservice:latest`
- **Pull & Run:**
  ```bash
  docker pull alyssachye/profileservice:latest
  docker run -p 8000:8000 \
    -e DB_SERVER=<your_sql_server_host> \
    -e DB_NAME=ProfileServiceDB \
    -e DB_USER=<your_sql_login> \
    -e DB_PASSWORD=<your_sql_password> \
    alyssachye/profileservice:latest 
    ```
    Once running, open Swagger UI at http://localhost:8000/docs.