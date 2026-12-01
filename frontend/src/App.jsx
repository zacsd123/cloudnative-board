import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const WEB_VERSION = import.meta.env.VITE_APP_VERSION || 'dev'
const EMPTY = { title: '', content: '', author: '' }

export default function App() {
  const [posts, setPosts] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [editingId, setEditingId] = useState(null)
  const [openId, setOpenId] = useState(null)
  const [info, setInfo] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const [list, server] = await Promise.all([api('/posts'), api('/info')])
      setPosts(list)
      setInfo(server)
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  function resetForm() {
    setForm(EMPTY)
    setEditingId(null)
  }

  async function submit(event) {
    event.preventDefault()
    try {
      await api(editingId ? `/posts/${editingId}` : '/posts', {
        method: editingId ? 'PUT' : 'POST',
        body: JSON.stringify({ ...form, author: form.author.trim() || '익명' }),
      })
      resetForm()
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  async function remove(id) {
    if (!window.confirm('삭제할까요?')) return
    try {
      await api(`/posts/${id}`, { method: 'DELETE' })
      if (editingId === id) resetForm()
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  function startEdit(post) {
    setEditingId(post.id)
    setForm({ title: post.title, content: post.content, author: post.author })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const change = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  return (
    <main>
      <h1>클라우드 네이티브 게시판 v2</h1>
      {error && <p className="error">{error}</p>}

      <form onSubmit={submit}>
        <h2>{editingId ? `글 수정 (#${editingId})` : '새 글 작성'}</h2>
        <input value={form.title} onChange={change('title')} placeholder="제목" maxLength={100} required />
        <input value={form.author} onChange={change('author')} placeholder="작성자 (비우면 익명)" maxLength={30} />
        <textarea value={form.content} onChange={change('content')} placeholder="내용" maxLength={5000} rows={5} required />
        <div className="actions">
          <button type="submit">{editingId ? '수정 완료' : '등록'}</button>
          {editingId && (
            <button type="button" className="ghost" onClick={resetForm}>
              취소
            </button>
          )}
        </div>
      </form>

      <section>
        <div className="list-head">
          <h2>글 목록 ({posts.length})</h2>
          <button type="button" className="ghost" onClick={load}>
            새로고침
          </button>
        </div>
        {posts.length === 0 && <p className="muted">아직 글이 없습니다.</p>}
        <ul>
          {posts.map((post) => (
            <li key={post.id}>
              <button type="button" className="title" onClick={() => setOpenId(openId === post.id ? null : post.id)}>
                #{post.id} {post.title}
              </button>
              <span className="muted">
                {post.author} · {new Date(post.updated_at).toLocaleString('ko-KR')}
              </span>
              {openId === post.id && <p className="content">{post.content}</p>}
              <div className="actions">
                <button type="button" className="ghost" onClick={() => startEdit(post)}>
                  수정
                </button>
                <button type="button" className="ghost danger" onClick={() => remove(post.id)}>
                  삭제
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <footer>
        web {WEB_VERSION} · api {info?.version ?? '-'} · 응답한 pod {info?.pod ?? '-'}
      </footer>
    </main>
  )
}
