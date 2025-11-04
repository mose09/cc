import React, { useEffect, useState } from 'react'
import { apiFetch } from '../api'
import { useToast } from '../components/Toast'
import { LoadingButton } from '../components/LoadingButton'

export default function GuardTables() {
  const [sources, setSources] = useState<any[]>([])
  const [guardTables, setGuardTables] = useState<Record<string, string[]>>({})
  const [categories, setCategories] = useState<Record<string, any[]>>({})
  const [selectedSource, setSelectedSource] = useState('')
  const [newTables, setNewTables] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const { showToast } = useToast()

  async function loadData() {
    try {
      setError('')
      // Load sources
      const sourcesRes = await apiFetch(`/sources`)
      if (!sourcesRes.ok) {
        if (sourcesRes.status === 401) {
          setError('⚠️ API Key를 입력해주세요 (우측 상단)')
        } else {
          setError(`API 오류: ${sourcesRes.status} ${sourcesRes.statusText}`)
        }
        return
      }
      const sourcesData = await sourcesRes.json()
      if (Array.isArray(sourcesData)) {
        setSources(sourcesData)
        if (sourcesData.length && !selectedSource) {
          setSelectedSource(sourcesData[0].id)
        }
      }

      // Load guard tables
      const guardRes = await apiFetch(`/guard/tables`)
      if (guardRes.ok) {
        const guardData = await guardRes.json()
        setGuardTables(guardData)
      }

      // Load categories for all sources
      if (Array.isArray(sourcesData)) {
        const categoriesMap: Record<string, any[]> = {}
        for (const source of sourcesData) {
          try {
            const catRes = await apiFetch(`/categories/${source.id}`)
            if (catRes.ok) {
              const catData = await catRes.json()
              categoriesMap[source.id] = catData.categories || []
            }
          } catch (e) {
            // Ignore errors loading categories for individual sources
          }
        }
        setCategories(categoriesMap)
      }
    } catch (e: any) {
      setError(`오류: ${e.message}`)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  async function addTables() {
    if (!selectedSource || !newTables.trim()) {
      showToast('소스와 테이블명을 입력하세요', 'warning')
      return
    }

    setLoading(true)
    try {
      const tables = newTables.split(',').map(t => t.trim()).filter(t => t)
      const res = await apiFetch(`/guard/tables/${selectedSource}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tables })
      })

      if (!res.ok) {
        const err = await res.json()
        showToast(err.detail || '추가 실패', 'error')
        return
      }

      const result = await res.json()
      showToast(`${result.tables.length}개 테이블 추가됨`, 'success')
      setNewTables('')
      loadData()
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  async function removeTable(sourceId: string, tableName: string) {
    if (!confirm(`테이블 "${tableName}"을 가드에서 제거하시겠습니까?`)) return

    setLoading(true)
    try {
      const res = await apiFetch(`/guard/tables/${sourceId}`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tables: [tableName] })
      })

      if (!res.ok) {
        const err = await res.json()
        showToast(err.detail || '제거 실패', 'error')
        return
      }

      showToast('테이블이 제거되었습니다', 'success')
      loadData()
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  const currentTables = selectedSource ? (guardTables[selectedSource] || []) : []
  const currentCategories = selectedSource ? (categories[selectedSource] || []) : []

  // 각 테이블이 어느 카테고리에 속하는지 매핑
  const tableToCategories: Record<string, string[]> = {}
  currentCategories.forEach(cat => {
    cat.tables?.forEach((table: string) => {
      if (!tableToCategories[table]) {
        tableToCategories[table] = []
      }
      tableToCategories[table].push(cat.name)
    })
  })

  return (
    <div>
      <h1>Guard 테이블 관리</h1>
      {error && <div className="warning-message">{error}</div>}

      <section className="section-card">
        <h3>가드 허용 테이블 추가</h3>
        <div className="form-grid">
          <div className="form-group">
            <label>소스 선택</label>
            <select value={selectedSource} onChange={e => setSelectedSource(e.target.value)}>
              <option value="">소스를 선택하세요</option>
              {sources.map(s => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.kind})
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label>추가할 테이블 (쉼표로 구분)</label>
            <input
              value={newTables}
              onChange={e => setNewTables(e.target.value)}
              placeholder="예: t_iv_txbl_m, t_md_ptnr_m"
            />
            <small style={{ color: 'var(--text-gray)', fontSize: '12px' }}>
              여러 테이블을 추가하려면 쉼표(,)로 구분하세요
            </small>
          </div>

          <LoadingButton loading={loading} onClick={addTables}>
            테이블 추가
          </LoadingButton>
        </div>
      </section>

      {selectedSource && (
        <section className="section-card">
          <h3>
            현재 허용된 테이블
            <span style={{ color: 'var(--text-gray)', fontSize: '14px', fontWeight: 'normal', marginLeft: '8px' }}>
              ({currentTables.length}개)
            </span>
          </h3>

          {currentTables.length === 0 ? (
            <div
              style={{
                padding: '32px',
                textAlign: 'center',
                color: 'var(--text-gray)',
                border: '2px dashed var(--border-color)',
                borderRadius: '8px'
              }}
            >
              허용된 테이블이 없습니다.
              <div style={{ marginTop: '8px', fontSize: '13px' }}>
                DB 자동추출 또는 파일 업로드 시 자동으로 등록됩니다.
              </div>
            </div>
          ) : (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(250px, 1fr))',
                gap: '12px',
                marginTop: '16px'
              }}
            >
              {currentTables.map(table => {
                const tableCats = tableToCategories[table] || []
                return (
                  <div
                    key={table}
                    style={{
                      padding: '12px 16px',
                      background: 'var(--bg-light)',
                      border: '1px solid var(--border-color)',
                      borderRadius: '6px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px'
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                      <span
                        style={{
                          fontFamily: 'monospace',
                          fontSize: '13px',
                          color: 'var(--text-primary)',
                          flex: 1,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap'
                        }}
                        title={table}
                      >
                        {table}
                      </span>
                      <button
                        onClick={() => removeTable(selectedSource, table)}
                        disabled={loading}
                        style={{
                          padding: '4px 8px',
                          fontSize: '12px',
                          background: 'var(--error-color)',
                          color: 'white',
                          border: 'none',
                          borderRadius: '4px',
                          cursor: 'pointer',
                          flexShrink: 0
                        }}
                        title="제거"
                      >
                        ✕
                      </button>
                    </div>
                    {tableCats.length > 0 && (
                      <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                        {tableCats.map((catName, idx) => (
                          <span
                            key={idx}
                            style={{
                              padding: '2px 6px',
                              background: 'var(--primary-color)',
                              color: 'white',
                              fontSize: '10px',
                              borderRadius: '3px',
                              fontWeight: '500'
                            }}
                            title="카테고리"
                          >
                            📂 {catName}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>
      )}

      <section className="section-card">
        <h3>전체 소스별 가드 테이블 현황</h3>
        <div style={{ marginTop: '16px' }}>
          {sources.length === 0 ? (
            <div style={{ color: 'var(--text-gray)', padding: '16px', textAlign: 'center' }}>
              등록된 소스가 없습니다
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  <th style={{ textAlign: 'left', padding: '12px', borderBottom: '2px solid var(--border-color)' }}>
                    소스명
                  </th>
                  <th style={{ textAlign: 'left', padding: '12px', borderBottom: '2px solid var(--border-color)' }}>
                    종류
                  </th>
                  <th style={{ textAlign: 'right', padding: '12px', borderBottom: '2px solid var(--border-color)' }}>
                    허용 테이블 수
                  </th>
                  <th style={{ textAlign: 'left', padding: '12px', borderBottom: '2px solid var(--border-color)' }}>
                    테이블 목록
                  </th>
                </tr>
              </thead>
              <tbody>
                {sources.map(source => {
                  const tables = guardTables[source.id] || []
                  return (
                    <tr key={source.id}>
                      <td style={{ padding: '12px', borderBottom: '1px solid var(--border-color)' }}>
                        {source.name}
                      </td>
                      <td style={{ padding: '12px', borderBottom: '1px solid var(--border-color)' }}>
                        <span
                          style={{
                            padding: '2px 8px',
                            background: 'var(--bg-gray)',
                            borderRadius: '4px',
                            fontSize: '12px'
                          }}
                        >
                          {source.kind}
                        </span>
                      </td>
                      <td
                        style={{
                          padding: '12px',
                          borderBottom: '1px solid var(--border-color)',
                          textAlign: 'right',
                          fontWeight: '500'
                        }}
                      >
                        {tables.length}
                      </td>
                      <td style={{ padding: '12px', borderBottom: '1px solid var(--border-color)' }}>
                        {tables.length === 0 ? (
                          <span style={{ color: 'var(--text-gray)', fontSize: '13px' }}>없음</span>
                        ) : (
                          <div style={{ fontSize: '12px', color: 'var(--text-gray)' }}>
                            {tables.slice(0, 3).join(', ')}
                            {tables.length > 3 && ` 외 ${tables.length - 3}개`}
                          </div>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      <section className="section-card" style={{ background: 'var(--bg-light)' }}>
        <h3>ℹ️ SQL Guard란?</h3>
        <div style={{ fontSize: '14px', lineHeight: '1.6', color: 'var(--text-secondary)' }}>
          <p>SQL Guard는 자연어 질의에서 생성된 SQL의 보안을 강화하는 기능입니다:</p>
          <ul style={{ marginTop: '8px', marginLeft: '20px' }}>
            <li>SELECT/WITH 구문만 허용 (DML/DDL 차단)</li>
            <li>허용된 테이블만 FROM/JOIN 가능</li>
            <li>다중 스테이트먼트 차단</li>
            <li>LIMIT 자동 추가</li>
          </ul>
          <p style={{ marginTop: '12px' }}>
            <strong>자동 등록:</strong> DB 자동추출 또는 파일 업로드 시 해당 테이블들이 자동으로 Guard 허용 목록에
            추가됩니다.
          </p>
          <p style={{ marginTop: '8px' }}>
            <strong>수동 관리:</strong> 필요에 따라 테이블을 추가하거나 제거할 수 있습니다.
          </p>
        </div>
      </section>
    </div>
  )
}

