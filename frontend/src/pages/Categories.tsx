import React, { useEffect, useState } from 'react'
import { apiFetch } from '../api'
import { useToast } from '../components/Toast'
import { LoadingButton } from '../components/LoadingButton'

interface Category {
  id: string
  name: string
  description: string | null
  tables: string[]
}

interface TableWithInfo {
  name: string
  description: string
}

export default function Categories() {
  const [sources, setSources] = useState<any[]>([])
  const [sourceId, setSourceId] = useState('')
  const [categories, setCategories] = useState<Category[]>([])
  const [allTables, setAllTables] = useState<string[]>([])
  const [tablesWithInfo, setTablesWithInfo] = useState<TableWithInfo[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // 새 카테고리 생성 폼
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [newCategoryId, setNewCategoryId] = useState('')
  const [newCategoryName, setNewCategoryName] = useState('')
  const [newCategoryDescription, setNewCategoryDescription] = useState('')
  const [selectedTables, setSelectedTables] = useState<string[]>([])

  // 테이블 추천 관련
  const [recommendLoading, setRecommendLoading] = useState(false)
  const [recommendReasoning, setRecommendReasoning] = useState('')

  // 편집 모드
  const [editingCategory, setEditingCategory] = useState<string | null>(null)
  const [editName, setEditName] = useState('')
  const [editDescription, setEditDescription] = useState('')
  const [editTables, setEditTables] = useState<string[]>([])

  const { showToast } = useToast()

  // 소스 목록 로드
  async function loadSources() {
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
        if (j.length && !sourceId) setSourceId(j[0].id)
      } else {
        setSources([])
      }
    } catch (e: any) {
      setError(`오류: ${e.message}`)
      setSources([])
    }
  }

  // 카테고리 목록 로드
  async function loadCategories(srcId: string) {
    if (!srcId) {
      setCategories([])
      return
    }
    try {
      const r = await apiFetch(`/categories/${srcId}`)
      if (r.ok) {
        const j = await r.json()
        setCategories(j.categories || [])
      } else {
        setCategories([])
      }
    } catch (e) {
      setCategories([])
    }
  }

  // Guard 테이블 목록 로드 (사용 가능한 테이블 목록)
  async function loadGuardTables(srcId: string) {
    if (!srcId) {
      setAllTables([])
      setTablesWithInfo([])
      return
    }
    try {
      const r = await apiFetch(`/guard/tables/${srcId}`)
      if (r.ok) {
        const j = await r.json()
        setAllTables(j.tables || [])
        setTablesWithInfo(j.tables_with_info || [])
      } else {
        setAllTables([])
        setTablesWithInfo([])
      }
    } catch (e) {
      setAllTables([])
      setTablesWithInfo([])
    }
  }

  useEffect(() => {
    loadSources()
  }, [])

  useEffect(() => {
    if (sourceId) {
      loadCategories(sourceId)
      loadGuardTables(sourceId)
    }
  }, [sourceId])

  // 테이블 추천 받기
  async function recommendTables() {
    if (!newCategoryName || !newCategoryDescription) {
      showToast('카테고리 이름과 설명을 입력해주세요', 'warning')
      return
    }

    setRecommendLoading(true)
    setRecommendReasoning('')
    try {
      const body = {
        category_name: newCategoryName,
        description: newCategoryDescription,
      }
      const r = await apiFetch(`/categories/${sourceId}/recommend`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!r.ok) {
        const err = await r.json()
        throw new Error(err.detail || r.statusText)
      }
      const data = await r.json()
      setSelectedTables(data.recommended_tables || [])
      setRecommendReasoning(data.reasoning || '')
      showToast(`${data.recommended_tables?.length || 0}개 테이블 추천 완료`, 'success')
    } catch (e: any) {
      showToast(`추천 오류: ${e.message}`, 'error')
    } finally {
      setRecommendLoading(false)
    }
  }

  // 카테고리 생성
  async function createCategory() {
    if (!newCategoryId || !newCategoryName || selectedTables.length === 0) {
      showToast('카테고리 ID, 이름, 테이블을 모두 입력해주세요', 'error')
      return
    }

    setLoading(true)
    try {
      const body = {
        category_id: newCategoryId,
        name: newCategoryName,
        description: newCategoryDescription || null,
        tables: selectedTables,
      }
      const r = await apiFetch(`/categories/${sourceId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!r.ok) {
        const err = await r.json()
        throw new Error(err.detail || r.statusText)
      }
      showToast(`카테고리 '${newCategoryName}' 생성 완료`, 'success')
      setShowCreateForm(false)
      setNewCategoryId('')
      setNewCategoryName('')
      setNewCategoryDescription('')
      setSelectedTables([])
      setRecommendReasoning('')
      loadCategories(sourceId)
    } catch (e: any) {
      showToast(`오류: ${e.message}`, 'error')
    } finally {
      setLoading(false)
    }
  }

  // 카테고리 수정
  async function updateCategory(categoryId: string) {
    if (!editName || editTables.length === 0) {
      showToast('카테고리 이름과 테이블을 모두 입력해주세요', 'error')
      return
    }

    setLoading(true)
    try {
      const body = {
        category_id: categoryId,
        name: editName,
        description: editDescription || null,
        tables: editTables,
      }
      const r = await apiFetch(`/categories/${sourceId}/${categoryId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!r.ok) {
        const err = await r.json()
        throw new Error(err.detail || r.statusText)
      }
      showToast(`카테고리 '${editName}' 수정 완료`, 'success')
      setEditingCategory(null)
      loadCategories(sourceId)
    } catch (e: any) {
      showToast(`오류: ${e.message}`, 'error')
    } finally {
      setLoading(false)
    }
  }

  // 카테고리 삭제
  async function deleteCategory(categoryId: string) {
    if (!confirm(`카테고리 '${categoryId}'를 삭제하시겠습니까?`)) return

    setLoading(true)
    try {
      const r = await apiFetch(`/categories/${sourceId}/${categoryId}`, {
        method: 'DELETE',
      })
      if (!r.ok) {
        const err = await r.json()
        throw new Error(err.detail || r.statusText)
      }
      showToast(`카테고리 '${categoryId}' 삭제 완료`, 'success')
      loadCategories(sourceId)
    } catch (e: any) {
      showToast(`오류: ${e.message}`, 'error')
    } finally {
      setLoading(false)
    }
  }

  // 편집 모드 시작
  function startEdit(category: Category) {
    setEditingCategory(category.id)
    setEditName(category.name)
    setEditDescription(category.description || '')
    setEditTables(category.tables)
  }

  // 편집 취소
  function cancelEdit() {
    setEditingCategory(null)
    setEditName('')
    setEditDescription('')
    setEditTables([])
  }

  // 테이블 선택 토글
  function toggleTable(table: string, isEdit: boolean = false) {
    if (isEdit) {
      setEditTables((prev) =>
        prev.includes(table) ? prev.filter((t) => t !== table) : [...prev, table]
      )
    } else {
      setSelectedTables((prev) =>
        prev.includes(table) ? prev.filter((t) => t !== table) : [...prev, table]
      )
    }
  }

  // 테이블 검색 필터
  const [tableSearch, setTableSearch] = useState('')
  const filteredTables = allTables.filter((t) =>
    t.toLowerCase().includes(tableSearch.toLowerCase())
  )

  // Helper function to get table description
  const getTableDescription = (tableName: string): string => {
    const tableInfo = tablesWithInfo.find((t) => t.name === tableName)
    return tableInfo?.description || ''
  }

  const selectedSource = sources.find((s) => s.id === sourceId)

  return (
    <div>
      <h1>카테고리 관리</h1>
      {error && <div className="warning-message">{error}</div>}

      {/* 소스 선택 */}
      <section className="section-card">
        <h3>소스 선택</h3>
        <p style={{ color: 'var(--text-muted)', marginBottom: '16px', fontSize: '14px' }}>
          테이블을 카테고리별로 그룹화하여 자연어 질의 시 특정 카테고리의 테이블만 사용할 수 있습니다.
        </p>
        <select
          value={sourceId}
          onChange={(e) => setSourceId(e.target.value)}
          style={{ padding: '8px', borderRadius: '4px', border: '1px solid var(--border-color)' }}
        >
          <option value="">-- 소스 선택 --</option>
          {sources.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} ({s.kind})
            </option>
          ))}
        </select>
        {selectedSource && (
          <div style={{ marginTop: '8px', fontSize: '14px', color: 'var(--text-muted)' }}>
            사용 가능한 테이블: {allTables.length}개
          </div>
        )}
      </section>

      {!sourceId && (
        <section className="section-card">
          <div
            style={{
              padding: '32px',
              textAlign: 'center',
              color: 'var(--text-gray)',
              border: '2px dashed var(--border-color)',
              borderRadius: '8px'
            }}
          >
            소스를 선택해주세요
          </div>
        </section>
      )}

      {sourceId && (
        <>
          {/* 카테고리 생성 폼 */}
          <section className="section-card">
            <h3>새 카테고리 생성</h3>
            <div style={{ marginBottom: '16px' }}>
              <button
                onClick={() => setShowCreateForm(!showCreateForm)}
                className="btn-primary"
              >
                {showCreateForm ? '❌ 취소' : '➕ 새 카테고리 생성'}
              </button>
            </div>

          {showCreateForm && (
            <div style={{ marginTop: '16px' }}>
              <div style={{ display: 'grid', gap: '16px' }}>
                <div>
                  <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                    카테고리 ID *
                  </label>
                  <input
                    type="text"
                    value={newCategoryId}
                    onChange={(e) => setNewCategoryId(e.target.value)}
                    placeholder="예: user_management"
                    style={{
                      width: '100%',
                      padding: '8px',
                      borderRadius: '4px',
                      border: '1px solid var(--border-color)',
                    }}
                  />
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
                    영문, 숫자, 언더스코어만 사용 (예: user_mgmt, order_management)
                  </div>
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                    카테고리 이름 *
                  </label>
                  <input
                    type="text"
                    value={newCategoryName}
                    onChange={(e) => setNewCategoryName(e.target.value)}
                    placeholder="예: 사용자 관리"
                    style={{
                      width: '100%',
                      padding: '8px',
                      borderRadius: '4px',
                      border: '1px solid var(--border-color)',
                    }}
                  />
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                    설명 (선택)
                  </label>
                  <textarea
                    value={newCategoryDescription}
                    onChange={(e) => setNewCategoryDescription(e.target.value)}
                    placeholder="카테고리 설명을 입력하세요 (예: 사용자 및 권한 관리와 관련된 테이블)"
                    rows={2}
                    style={{
                      width: '100%',
                      padding: '8px',
                      borderRadius: '4px',
                      border: '1px solid var(--border-color)',
                      fontFamily: 'inherit',
                    }}
                  />
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '4px' }}>
                    설명을 입력하면 AI가 적합한 테이블을 추천해드립니다
                  </div>
                </div>

                <div>
                  <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                    테이블 선택 * ({selectedTables.length}개 선택됨)
                  </label>
                  <div style={{ display: 'flex', gap: '8px', marginBottom: '8px' }}>
                    <LoadingButton
                      onClick={recommendTables}
                      loading={recommendLoading}
                      style={{
                        background: 'var(--primary-color)',
                        color: 'white',
                        padding: '8px 16px',
                        fontSize: '13px',
                      }}
                      disabled={!newCategoryName || !newCategoryDescription}
                    >
                      🤖 AI 테이블 추천
                    </LoadingButton>
                    {recommendReasoning && (
                      <div
                        style={{
                          flex: 1,
                          padding: '8px 12px',
                          background: 'var(--bg-light)',
                          borderRadius: '4px',
                          fontSize: '12px',
                          color: 'var(--text-secondary)',
                          border: '1px solid var(--border-color)',
                        }}
                      >
                        💡 {recommendReasoning}
                      </div>
                    )}
                  </div>
                  <input
                    type="text"
                    placeholder="테이블 검색..."
                    value={tableSearch}
                    onChange={(e) => setTableSearch(e.target.value)}
                    style={{
                      width: '100%',
                      padding: '8px',
                      borderRadius: '4px',
                      border: '1px solid var(--border-color)',
                      marginBottom: '8px',
                    }}
                  />
                  <div
                    style={{
                      maxHeight: '300px',
                      overflowY: 'auto',
                      border: '1px solid var(--border-color)',
                      borderRadius: '4px',
                      padding: '8px',
                      background: 'white',
                    }}
                  >
                    {filteredTables.length === 0 ? (
                      <div style={{ textAlign: 'center', color: 'var(--text-gray)', padding: '16px' }}>
                        사용 가능한 테이블이 없습니다
                      </div>
                    ) : (
                      filteredTables.map((table) => {
                        const description = getTableDescription(table)
                        return (
                          <label
                            key={table}
                            style={{
                              display: 'flex',
                              alignItems: 'flex-start',
                              padding: '8px',
                              cursor: 'pointer',
                              borderRadius: '4px',
                              transition: 'background 0.2s',
                              minHeight: '32px',
                            }}
                            onMouseEnter={(e) =>
                              (e.currentTarget.style.background = 'var(--bg-gray)')
                            }
                            onMouseLeave={(e) => (e.currentTarget.style.background = 'transparent')}
                          >
                            <input
                              type="checkbox"
                              checked={selectedTables.includes(table)}
                              onChange={() => toggleTable(table)}
                              style={{
                                marginRight: '10px',
                                marginTop: '2px',
                                flexShrink: 0,
                                width: '16px',
                                height: '16px',
                                cursor: 'pointer'
                              }}
                            />
                            <div style={{ flex: 1 }}>
                              <div style={{
                                fontFamily: 'monospace',
                                fontSize: '13px',
                                lineHeight: '16px',
                                fontWeight: '500',
                              }}>
                                {table}
                              </div>
                              {description && (
                                <div style={{
                                  fontSize: '11px',
                                  color: 'var(--text-muted)',
                                  marginTop: '2px',
                                  lineHeight: '14px',
                                }}>
                                  {description}
                                </div>
                              )}
                            </div>
                          </label>
                        )
                      })
                    )}
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
                  <button
                    onClick={() => {
                      setShowCreateForm(false)
                      setNewCategoryId('')
                      setNewCategoryName('')
                      setNewCategoryDescription('')
                      setSelectedTables([])
                      setTableSearch('')
                      setRecommendReasoning('')
                    }}
                    className="btn-secondary"
                  >
                    취소
                  </button>
                  <LoadingButton onClick={createCategory} loading={loading}>
                    생성
                  </LoadingButton>
                </div>
              </div>
            </div>
          )}
          </section>

          {/* 카테고리 목록 */}
          <section className="section-card">
            <h3>카테고리 목록 ({categories.length}개)</h3>
            {categories.length === 0 ? (
              <div
                style={{
                  padding: '32px',
                  textAlign: 'center',
                  color: 'var(--text-gray)',
                  border: '2px dashed var(--border-color)',
                  borderRadius: '8px'
                }}
              >
                등록된 카테고리가 없습니다. 새 카테고리를 생성해주세요.
              </div>
            ) : (
              <div style={{ display: 'grid', gap: '16px' }}>
                {categories.map((cat) => (
                  <div 
                    key={cat.id} 
                    style={{
                      background: 'var(--bg-white)',
                      border: '1px solid var(--border-color)',
                      borderRadius: '8px',
                      padding: '20px',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
                      transition: 'box-shadow 0.2s'
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.boxShadow = '0 4px 12px rgba(0,0,0,0.15)'
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.boxShadow = '0 1px 3px rgba(0,0,0,0.1)'
                    }}
                  >
                    {editingCategory === cat.id ? (
                      // 편집 모드
                      <div style={{ display: 'grid', gap: '16px' }}>
                        <div>
                          <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                            카테고리 이름 *
                          </label>
                          <input
                            type="text"
                            value={editName}
                            onChange={(e) => setEditName(e.target.value)}
                            style={{
                              width: '100%',
                              padding: '8px',
                              borderRadius: '4px',
                              border: '1px solid var(--border-color)',
                            }}
                          />
                        </div>

                        <div>
                          <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                            설명
                          </label>
                          <textarea
                            value={editDescription}
                            onChange={(e) => setEditDescription(e.target.value)}
                            rows={2}
                            style={{
                              width: '100%',
                              padding: '8px',
                              borderRadius: '4px',
                              border: '1px solid var(--border-color)',
                              fontFamily: 'inherit',
                            }}
                          />
                        </div>

                        <div>
                          <label style={{ display: 'block', marginBottom: '4px', fontWeight: '500' }}>
                            테이블 선택 * ({editTables.length}개 선택됨)
                          </label>
                          <div
                            style={{
                              maxHeight: '200px',
                              overflowY: 'auto',
                              border: '1px solid var(--border-color)',
                              borderRadius: '4px',
                              padding: '8px',
                              background: 'white',
                            }}
                          >
                            {allTables.map((table) => {
                              const description = getTableDescription(table)
                              return (
                                <label
                                  key={table}
                                  style={{
                                    display: 'flex',
                                    alignItems: 'flex-start',
                                    padding: '8px',
                                    cursor: 'pointer',
                                    borderRadius: '4px',
                                    transition: 'background 0.2s',
                                    minHeight: '32px',
                                  }}
                                  onMouseEnter={(e) =>
                                    (e.currentTarget.style.background = 'var(--bg-gray)')
                                  }
                                  onMouseLeave={(e) =>
                                    (e.currentTarget.style.background = 'transparent')
                                  }
                                >
                                  <input
                                    type="checkbox"
                                    checked={editTables.includes(table)}
                                    onChange={() => toggleTable(table, true)}
                                    style={{
                                      marginRight: '10px',
                                      marginTop: '2px',
                                      flexShrink: 0,
                                      width: '16px',
                                      height: '16px',
                                      cursor: 'pointer'
                                    }}
                                  />
                                  <div style={{ flex: 1 }}>
                                    <div style={{
                                      fontFamily: 'monospace',
                                      fontSize: '13px',
                                      lineHeight: '16px',
                                      fontWeight: '500',
                                    }}>
                                      {table}
                                    </div>
                                    {description && (
                                      <div style={{
                                        fontSize: '11px',
                                        color: 'var(--text-muted)',
                                        marginTop: '2px',
                                        lineHeight: '14px',
                                      }}>
                                        {description}
                                      </div>
                                    )}
                                  </div>
                                </label>
                              )
                            })}
                          </div>
                        </div>

                        <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
                          <button onClick={cancelEdit} className="btn-secondary">
                            취소
                          </button>
                          <LoadingButton
                            onClick={() => updateCategory(cat.id)}
                            loading={loading}
                          >
                            저장
                          </LoadingButton>
                        </div>
                      </div>
                    ) : (
                      // 일반 모드
                      <>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start' }}>
                          <div>
                            <h4 style={{ margin: '0 0 8px 0' }}>
                              {cat.name}
                              <span
                                style={{
                                  marginLeft: '8px',
                                  fontSize: '12px',
                                  color: 'var(--text-muted)',
                                  fontWeight: 'normal',
                                }}
                              >
                                (ID: {cat.id})
                              </span>
                            </h4>
                            {cat.description && (
                              <p style={{ margin: '0 0 12px 0', color: 'var(--text-muted)' }}>
                                {cat.description}
                              </p>
                            )}
                            <div
                              style={{
                                display: 'inline-block',
                                background: 'var(--bg-light)',
                                padding: '4px 8px',
                                borderRadius: '4px',
                                fontSize: '13px',
                                color: 'var(--text-muted)',
                              }}
                            >
                              테이블 {cat.tables.length}개
                            </div>
                          </div>
                          <div style={{ display: 'flex', gap: '8px' }}>
                            <button
                              onClick={() => startEdit(cat)}
                              className="btn-secondary"
                              style={{ fontSize: '14px', padding: '6px 12px' }}
                            >
                              수정
                            </button>
                            <button
                              onClick={() => deleteCategory(cat.id)}
                              className="btn-danger"
                              style={{ fontSize: '14px', padding: '6px 12px' }}
                            >
                              삭제
                            </button>
                          </div>
                        </div>

                        <details style={{ marginTop: '12px' }}>
                          <summary style={{ cursor: 'pointer', fontWeight: '500', marginBottom: '8px' }}>
                            테이블 목록 ({cat.tables.length}개)
                          </summary>
                          <div
                            style={{
                              display: 'grid',
                              gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))',
                              gap: '8px',
                              marginTop: '8px',
                            }}
                          >
                            {cat.tables.map((table) => (
                              <div
                                key={table}
                                style={{
                                  padding: '8px',
                                  background: 'var(--bg-light)',
                                  borderRadius: '4px',
                                  fontFamily: 'monospace',
                                  fontSize: '12px',
                                }}
                              >
                                {table}
                              </div>
                            ))}
                          </div>
                        </details>
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
