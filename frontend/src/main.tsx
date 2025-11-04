import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route, NavLink, Link } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import Sources from './pages/Sources'
import Upload from './pages/Upload'
import Query from './pages/Query'
import GuardTables from './pages/GuardTables'
import Categories from './pages/Categories'
import { ToastProvider } from './components/Toast'
import { ThemeToggle } from './components/ThemeToggle'
import './styles.css'

function Topbar(){
  const [key, setKey] = useState(localStorage.getItem('apiKey') || '')
  useEffect(()=>{ if(key) localStorage.setItem('apiKey', key) }, [key])
  return (
    <div style={{display:'flex', alignItems:'center', gap:'16px'}}>
      <div className="api-key-input">
        <span>API Key</span>
        <input 
          value={key} 
          onChange={e=>setKey(e.target.value)} 
          placeholder="예: teamA-key" 
          style={{
            border: key ? undefined : '2px solid var(--warning-border)',
            background: key ? undefined : 'var(--warning-bg)'
          }}
        />
        {!key && <span className="warning">⚠️ 필수</span>}
      </div>
      <ThemeToggle />
    </div>
  )
}

function Layout(){
  return (
    <div style={{display:'grid', gridTemplateRows:'64px 1fr', height:'100vh', background:'var(--bg-gray)'}}>
      <header className="header">
        <Link to="/" style={{display:'flex', alignItems:'center', textDecoration:'none'}}>
          <img 
            src="/logo.png" 
            alt="NaturalSQL" 
            style={{
              height:'48px', 
              width:'auto',
              objectFit:'contain',
              marginRight:'-8px',
              cursor:'pointer',
              transition:'opacity 0.2s ease'
            }} 
            onMouseEnter={(e) => e.currentTarget.style.opacity = '0.8'}
            onMouseLeave={(e) => e.currentTarget.style.opacity = '1'}
          />
        </Link>
        <Topbar/>
      </header>
      <div style={{display:'grid', gridTemplateColumns:'240px 1fr', gap:'24px'}}>
        <aside style={{padding:'24px 16px', background:'white', borderRight:'1px solid var(--border-color)'}}>
          <nav style={{display:'grid', gap:'8px'}}>
            <NavLink to="/" end className="nav-link">메인(모니터링)</NavLink>
            <NavLink to="/sources" className="nav-link">DB 관리</NavLink>
            <NavLink to="/categories" className="nav-link">카테고리 관리</NavLink>
            <NavLink to="/guard" className="nav-link">Guard 테이블 관리</NavLink>
            <NavLink to="/upload" className="nav-link">파일 업로드</NavLink>
            <NavLink to="/query" className="nav-link">자연어 질의</NavLink>
          </nav>
        </aside>
        <main style={{padding:'24px 32px', overflow:'auto'}}>
          <Routes>
            <Route path="/" element={<Dashboard/>}/>
            <Route path="/sources" element={<Sources/>}/>
            <Route path="/categories" element={<Categories/>}/>
            <Route path="/upload" element={<Upload/>}/>
            <Route path="/query" element={<Query/>}/>
            <Route path="/guard" element={<GuardTables/>}/>
          </Routes>
        </main>
      </div>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <ToastProvider>
      <Layout/>
    </ToastProvider>
  </BrowserRouter>
)
