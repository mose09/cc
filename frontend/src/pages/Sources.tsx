import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiFetch } from '../api'
import { useToast } from '../components/Toast'
import { LoadingButton } from '../components/LoadingButton'

export default function Sources(){
  const navigate = useNavigate()
  const [sources, setSources] = useState<any[]>([])
  const [name, setName] = useState('my-postgres')
  const [kind, setKind] = useState<'mcp'|'file'>('mcp')
  const [dbType, setDbType] = useState('postgres')
  const [conn, setConn] = useState('postgresql+psycopg2://user:pw@localhost:5432/db')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [ingestLoading, setIngestLoading] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null)
  const [chunks, setChunks] = useState<any[]>([])
  const [chunksTotal, setChunksTotal] = useState(0)
  const [chunksLoading, setChunksLoading] = useState(false)
  const [selectedChunk, setSelectedChunk] = useState<any | null>(null)
  const { showToast } = useToast()

  async function load(){
    try {
      setError('')
      const r = await apiFetch(`/sources`)
      if (!r.ok) {
        if (r.status === 401) {
          setError('⚠️ API Key를 입력해주세요 (우측 상단)')
        } else {
          setError(`API 오류: ${r.status} ${r.statusText}`)
        }
        setSources([])
        return
      }
      const j = await r.json()
      if (Array.isArray(j)) {
        setSources(j)
      } else {
        setSources([])
      }
    } catch (e: any) {
      setError(`오류: ${e.message}`)
      setSources([])
    }
  }
  useEffect(()=>{ load() }, [])

  async function create(){
    try {
      setLoading(true)
      const r = await apiFetch(`/sources`, { method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({ name, kind, db_type: dbType, conn_string: conn }) })
      if (!r.ok) {
        const err = await r.json()
        showToast(err.detail || r.statusText, 'error')
        return
      }
      const j = await r.json()
      await load()
      showToast(`소스가 등록되었습니다: ${j.source_id}`, 'success')
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  async function ingest(id: string){
    try {
      setIngestLoading(id)
      const r = await apiFetch(`/ingest/db/${id}`, { method:'POST' })
      if (!r.ok) {
        const err = await r.json()
        showToast(err.detail || r.statusText, 'error')
        return
      }
      const j = await r.json()
      showToast(`DB 자동추출 완료: ${j.chunks_indexed} chunks`, 'success')
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setIngestLoading(null)
    }
  }

  async function updateSource(source: any) {
    try {
      const r = await apiFetch(`/sources/${source.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: source.name,
          kind: source.kind,
          db_type: source.db_type,
          conn_string: source.conn_string
        })
      })
      if (!r.ok) {
        const err = await r.json()
        showToast(err.detail || r.statusText, 'error')
        return
      }
      await load()
      setEditingId(null)
      showToast('소스가 업데이트되었습니다', 'success')
    } catch (e: any) {
      showToast(e.message, 'error')
    }
  }

  async function loadChunks(sourceId: string) {
    try {
      setChunksLoading(true)
      setSelectedSourceId(sourceId)
      const r = await apiFetch(`/sources/${sourceId}/chunks`)
      if (!r.ok) {
        const err = await r.json()
        showToast(err.detail || r.statusText, 'error')
        return
      }
      const data = await r.json()
      setChunks(data.chunks || [])
      setChunksTotal(data.total || 0)
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setChunksLoading(false)
    }
  }

  async function deleteSource(sourceId: string, sourceName: string) {
    if (!confirm(`"${sourceName}" 소스를 삭제하시겠습니까?\n벡터 DB의 데이터도 함께 삭제됩니다.`)) {
      return
    }
    try {
      const r = await apiFetch(`/sources/${sourceId}`, { method: 'DELETE' })
      if (!r.ok) {
        const err = await r.json()
        showToast(err.detail || r.statusText, 'error')
        return
      }
      await load()
      if (selectedSourceId === sourceId) {
        setSelectedSourceId(null)
        setChunks([])
        setChunksTotal(0)
      }
      showToast('소스가 삭제되었습니다', 'success')
    } catch (e: any) {
      showToast(e.message, 'error')
    }
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
        <h1 style={{ margin: 0 }}>DB 관리</h1>
        <button
          onClick={() => navigate('/categories')}
          className="btn-primary"
          style={{ padding: '10px 16px' }}
        >
          📂 카테고리 관리
        </button>
      </div>
      {error && <div className="warning-message">{error}</div>}
      
      <section className="section-card">
        <h3>소스 등록</h3>
        <div className="form-grid">
          <div className="form-group">
            <label>이름</label>
            <input value={name} onChange={e=>setName(e.target.value)} placeholder="예: my-postgres"/>
          </div>
          
          <div className="form-group">
            <label>종류</label>
            <select value={kind} onChange={e=>setKind(e.target.value as any)}>
              <option value="mcp">MCP(DB)</option>
              <option value="file">파일</option>
            </select>
          </div>
          
          {kind==='mcp' && <>
            <div className="form-group">
              <label>DB 타입</label>
              <select value={dbType} onChange={e=>setDbType(e.target.value)}>
                <option>postgres</option>
              </select>
            </div>
            
            <div className="form-group">
              <label>연결문자열</label>
              <input 
                value={conn} 
                onChange={e=>setConn(e.target.value)} 
                placeholder="postgresql+psycopg2://user:password@localhost:5432/db"
              />
            </div>
          </>}
          
          <LoadingButton loading={loading} onClick={create}>등록</LoadingButton>
        </div>
      </section>

      <section className="section-card">
        <h3>등록된 소스</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Name</th>
              <th>Kind</th>
              <th>DB</th>
              <th>연결문자열</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
          {sources.map(s=>(
            <tr key={s.id}>
              <td>{s.id.substring(0, 8)}...</td>
              <td>{s.name}</td>
              <td>{s.kind}</td>
              <td>{s.db_type || '-'}</td>
              <td>
                {editingId === s.id ? (
                  <input
                    type="text"
                    defaultValue={s.conn_string || ''}
                    onBlur={(e) => {
                      s.conn_string = e.target.value
                      updateSource(s)
                    }}
                    style={{ width: '300px' }}
                    placeholder="postgresql+psycopg2://user:pw@host:port/db"
                  />
                ) : (
                  <span
                    onClick={() => s.kind === 'mcp' && setEditingId(s.id)}
                    style={{
                      cursor: s.kind === 'mcp' ? 'pointer' : 'default',
                      color: s.conn_string ? 'inherit' : 'var(--text-gray)'
                    }}
                    title={s.kind === 'mcp' ? '클릭하여 수정' : ''}
                  >
                    {s.conn_string ? '••••••••' : '미설정 (클릭하여 설정)'}
                  </span>
                )}
              </td>
              <td>
                <div style={{display: 'flex', gap: '8px', flexWrap: 'wrap'}}>
                  {s.kind==='mcp' && s.conn_string && (
                    <LoadingButton
                      loading={ingestLoading === s.id}
                      onClick={()=>ingest(s.id)}
                    >
                      DB정보 자동추출
                    </LoadingButton>
                  )}
                  {s.kind==='mcp' && !s.conn_string && (
                    <span style={{ color: 'var(--text-gray)', fontSize: '12px' }}>
                      연결문자열을 먼저 설정하세요
                    </span>
                  )}
                  <button
                    onClick={() => loadChunks(s.id)}
                    style={{
                      padding: '8px 12px',
                      background: 'var(--bg-card)',
                      color: 'var(--text-primary)',
                      border: '1px solid var(--border-color)',
                      borderRadius: '6px',
                      cursor: 'pointer',
                      fontSize: '13px'
                    }}
                  >
                    청크 조회
                  </button>
                  <button
                    onClick={() => deleteSource(s.id, s.name)}
                    style={{
                      padding: '8px 12px',
                      background: 'var(--error-color)',
                      color: 'white',
                      border: 'none',
                      borderRadius: '6px',
                      cursor: 'pointer',
                      fontSize: '13px'
                    }}
                  >
                    삭제
                  </button>
                </div>
              </td>
            </tr>
          ))}
          </tbody>
        </table>
      </section>

      {selectedSourceId && (
        <section className="section-card">
          <h3>벡터 스토어 청크 정보</h3>
          {chunksLoading ? (
            <div style={{textAlign: 'center', padding: '32px', color: 'var(--text-gray)'}}>
              로딩 중...
            </div>
          ) : (
            <>
              <div style={{marginBottom: '16px', color: 'var(--text-gray)', fontSize: '14px'}}>
                총 {chunksTotal}개의 청크
              </div>
              {chunks.length > 0 ? (
                <div style={{
                  maxHeight: '400px',
                  overflow: 'auto',
                  border: '1px solid var(--border-color)',
                  borderRadius: '8px'
                }}>
                  {chunks.map((chunk, idx) => (
                    <div
                      key={idx}
                      onClick={() => setSelectedChunk(chunk)}
                      style={{
                        padding: '12px',
                        borderBottom: idx < chunks.length - 1 ? '1px solid var(--border-color)' : 'none',
                        background: idx % 2 === 0 ? 'white' : 'var(--bg-light)',
                        cursor: 'pointer',
                        transition: 'background 0.2s'
                      }}
                      onMouseEnter={(e) => e.currentTarget.style.background = 'var(--bg-gray)'}
                      onMouseLeave={(e) => e.currentTarget.style.background = idx % 2 === 0 ? 'white' : 'var(--bg-light)'}
                    >
                      <div style={{
                        fontSize: '12px',
                        color: 'var(--text-gray)',
                        marginBottom: '4px',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center'
                      }}>
                        <span>
                          {chunk.metadata.kind === 'schema' && `📋 테이블: ${chunk.metadata.table}`}
                          {chunk.metadata.kind === 'fk' && `🔗 외래키: ${chunk.metadata.table}`}
                        </span>
                        <span style={{fontSize: '11px'}}>클릭하여 상세보기 →</span>
                      </div>
                      <div style={{
                        fontSize: '13px',
                        fontFamily: 'monospace',
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis'
                      }}>
                        {chunk.document}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{textAlign: 'center', padding: '32px', color: 'var(--text-gray)'}}>
                  벡터 스토어에 저장된 데이터가 없습니다.
                </div>
              )}
            </>
          )}
        </section>
      )}

      {/* Chunk Detail Modal */}
      {selectedChunk && (
        <div
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: 'rgba(0, 0, 0, 0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000
          }}
          onClick={() => setSelectedChunk(null)}
        >
          <div
            style={{
              background: 'var(--bg-card)',
              borderRadius: '12px',
              padding: '24px',
              maxWidth: '1200px',
              maxHeight: '90vh',
              width: '95%',
              display: 'flex',
              flexDirection: 'column',
              boxShadow: '0 4px 20px rgba(0, 0, 0, 0.3)'
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '20px',
              borderBottom: '2px solid var(--border-color)',
              paddingBottom: '12px'
            }}>
              <h3 style={{margin: 0, color: 'var(--text-primary)'}}>
                {selectedChunk.metadata.kind === 'schema' && `📋 테이블 스키마: ${selectedChunk.metadata.table}`}
                {selectedChunk.metadata.kind === 'fk' && `🔗 외래키 관계: ${selectedChunk.metadata.table}`}
              </h3>
              <button
                onClick={() => setSelectedChunk(null)}
                style={{
                  background: 'var(--error-color)',
                  color: 'white',
                  border: 'none',
                  borderRadius: '6px',
                  padding: '8px 16px',
                  cursor: 'pointer',
                  fontSize: '14px'
                }}
              >
                닫기
              </button>
            </div>

            <div style={{marginBottom: '16px', flexShrink: 0}}>
              <div style={{
                fontSize: '13px',
                color: 'var(--text-gray)',
                marginBottom: '8px'
              }}>
                <strong>메타데이터:</strong>
              </div>
              <div style={{
                background: 'var(--bg-gray)',
                padding: '12px',
                borderRadius: '6px',
                fontSize: '13px',
                fontFamily: 'monospace'
              }}>
                <div><strong>종류:</strong> {selectedChunk.metadata.kind}</div>
                <div><strong>테이블:</strong> {selectedChunk.metadata.table}</div>
                <div><strong>소스 ID:</strong> {selectedChunk.metadata.source_id}</div>
                <div><strong>테넌트:</strong> {selectedChunk.metadata.tenant}</div>
              </div>
            </div>

            <div style={{flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0}}>
              <div style={{
                fontSize: '13px',
                color: 'var(--text-gray)',
                marginBottom: '8px',
                flexShrink: 0
              }}>
                <strong>전체 내용:</strong>
              </div>
              <div style={{
                background: 'var(--bg-gray)',
                padding: '16px',
                borderRadius: '6px',
                fontSize: '13px',
                fontFamily: 'monospace',
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
                lineHeight: '1.6',
                overflow: 'auto',
                border: '1px solid var(--border-color)',
                flex: 1
              }}>
                {selectedChunk.document}
              </div>
            </div>

            <div style={{
              marginTop: '16px',
              padding: '12px',
              background: 'var(--bg-light)',
              borderRadius: '6px',
              fontSize: '12px',
              color: 'var(--text-gray)',
              textAlign: 'center',
              flexShrink: 0
            }}>
              이 청크는 벡터 스토어에 저장되어 자연어 질의 시 검색됩니다
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
