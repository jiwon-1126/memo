# pip install flask pymysql pyjwt werkzeug markupsafe
import os
import time
import uuid
import secrets
import pymysql
import jwt
from functools import wraps
from flask import Flask, request, jsonify, make_response, render_template
from werkzeug.security import generate_password_hash, check_password_hash
from markupsafe import escape

app = Flask(__name__)
SECRET_KEY = os.environ.get("SECRET_KEY", "fallback-secret-key-change-me")

# Replay Attack 방어용 사용된 Nonce 캐시-
USED_NONCES = set()

def get_db_connection():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "db"),
        user=os.environ.get("DB_USER", "appuser"),
        password=os.environ.get("DB_PASSWORD", "apppass"),
        database=os.environ.get("DB_NAME", "securememo"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True
    )

def init_db():
    for _ in range(15):
        try:
            conn = get_db_connection()
            with conn.cursor() as cursor:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        username VARCHAR(50) UNIQUE NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        student_name VARCHAR(50) NOT NULL,
                        github_id VARCHAR(50) NOT NULL
                    )
                """)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS memos (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        author VARCHAR(50) NOT NULL,
                        content TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)
                # 채점용 테스트 계정 및 초기 데이터 삽입-^^
                cursor.execute("SELECT id FROM users WHERE username = 'tester'")
                if not cursor.fetchone():
                    pw_hash = generate_password_hash("test1234!")
                    cursor.execute(
                        "INSERT INTO users (username, password_hash, student_name, github_id) VALUES (%s, %s, %s, %s)",
                        ("tester", pw_hash, "홍길동", "gildong-dev")
                    )
                cursor.execute("SELECT COUNT(*) AS cnt FROM memos")
                if cursor.fetchone()["cnt"] == 0:
                    cursor.execute(
                        "INSERT INTO memos (author, content) VALUES (%s, %s)",
                        ("시스템", "초기 보안 테스트 메모입니다.")
                    )
            conn.close()
            print("✅ DB 초기화 및 테이블 생성 완료")
            return
        except Exception as e:
            print(f"⏳ DB 연결 대기 중... ({e})")
            time.sleep(2)

# JWT 인증 및 CSRF 검증 데코레이터
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.cookies.get("access_token")
        if not token:
            return jsonify({"error": "로그인이 필요합니다."}), 401

        # 상태 변경 요청에 대한 Double-Submit CSRF 검증
        if request.method in ["POST", "PUT", "DELETE"]:
            csrf_cookie = request.cookies.get("csrf_token")
            csrf_header = request.headers.get("X-CSRF-Token")
            if not csrf_cookie or csrf_cookie != csrf_header:
                return jsonify({"error": "CSRF 토큰 검증에 실패했습니다."}), 403

        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            request.user = payload
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "인증 토큰이 만료되었습니다."}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "유효하지 않은 인증 토큰입니다."}), 401

        return f(*args, **kwargs)
    return decorated

@app.route("/api/me", methods=["GET"])
@token_required
def get_me():
    return jsonify({
        "username": request.user["sub"],
        "student_name": request.user["name"],
        "github_id": request.user["github"]
    })

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or request.form
    username = data.get("username")
    password = data.get("password")

    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
    conn.close()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "아이디 또는 비밀번호가 올바르지 않습니다."}), 401

    token = jwt.encode({
        "sub": user["username"],
        "name": user["student_name"],
        "github": user["github_id"],
        "jti": str(uuid.uuid4()),
        "exp": int(time.time()) + 3600
    }, SECRET_KEY, algorithm="HS256")

    csrf_token = secrets.token_hex(16)
    resp = make_response(jsonify({
        "message": "로그인 성공 (JWT 보안 인증)",
        "student_name": user["student_name"],
        "github_id": user["github_id"]
    }))

    # HttpOnly 보안 쿠키 발급 + CSRF 검증용 일반 쿠키 발급
    resp.set_cookie("access_token", token, httponly=True, samesite="Lax", max_age=3600)
    resp.set_cookie("csrf_token", csrf_token, httponly=False, samesite="Lax", max_age=3600)
    return resp

@app.route("/api/memos", methods=["GET"])
@token_required
def get_memos():
    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute("SELECT id, author, content, created_at FROM memos ORDER BY id DESC")
        rows = cursor.fetchall()
    conn.close()
    return jsonify(rows)

@app.route("/api/memos", methods=["POST"])
@token_required
def create_memo():
    data = request.get_json(silent=True) or request.form
    raw_content = data.get("content", "").strip()
    if not raw_content:
        return jsonify({"error": "메모 내용을 입력하세요."}), 400

    # Replay Attack 방어: Nonce 중복 요청 차단
    req_nonce = request.headers.get("X-Request-Nonce")
    if req_nonce:
        if req_nonce in USED_NONCES:
            return jsonify({"error": "중복된 요청(Replay Attack)이 차단되었습니다."}), 409
        USED_NONCES.add(req_nonce)

    # XSS 방어: 서버 사이드 HTML 이스케이프 처리
    safe_content = str(escape(raw_content))

    conn = get_db_connection()
    with conn.cursor() as cursor:
        cursor.execute(
            "INSERT INTO memos (author, content) VALUES (%s, %s)",
            (request.user["name"], safe_content)
        )
    conn.close()
    return jsonify({"message": "메모 등록 완료"}), 201

@app.route("/")
def index():
    return render_template("index.html")

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
