function getCookie(name) {
    const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
    return match ? match[2] : null;
}

function generateNonce() {
    return Date.now() + '-' + Math.random().toString(36).substring(2, 15);
}

async function login() {
    const res = await fetch('/api/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            username: document.getElementById('uid').value,
            password: document.getElementById('upw').value
        })
    });
    const data = await res.json();
    if (res.ok) {
        const userInfo = document.getElementById('user-info');
        userInfo.innerText = `접속자: ${data.student_name} (${data.github_id})`;
        userInfo.classList.remove('offline');
        userInfo.classList.add('online');
        loadMemos();
    } else {
        alert(data.error);
    }
}

async function loadMemos() {
    const res = await fetch('/api/memos');
    if (!res.ok) return;
    const list = await res.json();
    const ul = document.getElementById('memo-list');
    ul.innerHTML = '';

    if (list.length === 0) {
        const emptyLi = document.createElement('li');
        emptyLi.className = 'empty-state';
        emptyLi.textContent = '등록된 메모가 없습니다.';
        ul.appendChild(emptyLi);
        return;
    }

    list.forEach(m => {
        const li = document.createElement('li');
        li.className = 'memo-item';

        const authorSpan = document.createElement('span');
        authorSpan.className = 'memo-author';
        authorSpan.textContent = m.author;

        const contentSpan = document.createElement('span');
        contentSpan.className = 'memo-content';
        // textContent를 사용하여 DOM 기반 XSS 원천 차단
        contentSpan.textContent = m.content;

        li.appendChild(authorSpan);
        li.appendChild(contentSpan);
        ul.appendChild(li);
    });
}

async function addMemo() {
    const contentInput = document.getElementById('memo-input');
    const res = await fetch('/api/memos', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': getCookie('csrf_token'),
            'X-Request-Nonce': generateNonce()
        },
        body: JSON.stringify({ content: contentInput.value })
    });
    if (res.ok) {
        contentInput.value = '';
        loadMemos();
    } else {
        const err = await res.json();
        alert(err.error);
    }
}

// 로그인 상태 확인 후 상단 UI 및 메모 목록 복구
async function checkAuthStatus() {
    const res = await fetch('/api/me');
    if (res.ok) {
        const data = await res.json();
        const userInfo = document.getElementById('user-info');
        userInfo.innerText = `접속자: ${data.student_name} (${data.github_id})`;
        userInfo.classList.remove('offline');
        userInfo.classList.add('online');
        loadMemos();
    }
}

// 페이지 로드 시 자동 인증 상태 복구 및 Enter 키 이벤트 연결
window.addEventListener('DOMContentLoaded', () => {
    checkAuthStatus();
    document.getElementById('memo-input').addEventListener('keypress', (e) => {
        if (e.key === 'Enter') addMemo();
    });
});

