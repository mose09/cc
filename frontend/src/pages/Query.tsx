import React, { useEffect, useMemo, useState } from 'react'
import { apiFetch } from '../api'
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, PointElement, LineElement, Tooltip, Legend } from 'chart.js'
import { Bar, Line } from 'react-chartjs-2'
import { useToast } from '../components/Toast'
import { LoadingButton } from '../components/LoadingButton'
ChartJS.register(CategoryScale, LinearScale, BarElement, PointElement, LineElement, Tooltip, Legend)

export default function Query(){
  const [sources, setSources] = useState<any[]>([])
  const [sourceId, setSourceId] = useState('')
  const [categories, setCategories] = useState<any[]>([])
  const [categoryId, setCategoryId] = useState('')
  const [text, setText] = useState('협력업체별 최근 1개월 발주금액 TOP 10')
  const [resp, setResp] = useState<any>(null)
  const [loading, setLoading] = useState(false)
  const [xCol, setXCol] = useState('')
  const [yCol, setYCol] = useState('')
  const [chartType, setChartType] = useState<'bar'|'line'>('bar')
  const [error, setError] = useState('')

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
        if(j.length && !sourceId) setSourceId(j[0].id)
      } else {
        setSources([])
      }
    } catch (e: any) {
      setError(`오류: ${e.message}`)
      setSources([])
    }
  }
  useEffect(()=>{ load() }, [])

  // 카테고리 로드
  async function loadCategories(srcId: string){
    if (!srcId) {
      setCategories([])
      return
    }
    try {
      const r = await apiFetch(`/categories/${srcId}`)
      if (r.ok) {
        const j = await r.json()
        setCategories(j.categories || [])
        setCategoryId('') // 소스 변경 시 카테고리 초기화
      } else {
        setCategories([])
      }
    } catch (e) {
      setCategories([])
    }
  }

  // sourceId 변경 시 카테고리 로드
  useEffect(() => {
    loadCategories(sourceId)
  }, [sourceId])

  const { showToast } = useToast()

  async function run(){
    setLoading(true)
    setError('')
    try{
      const body: any = { source_id: sourceId, text, top_k: 10 }
      if (categoryId) body.category_id = categoryId
      const r = await apiFetch(`/query`, { method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify(body) })
      if (!r.ok) {
        const err = await r.json()
        setError(`API 오류: ${err.detail || r.statusText}`)
        showToast(err.detail || r.statusText, 'error')
        return
      }
      const j = await r.json()
      console.log('Query response:', j)
      console.log('Columns:', j?.columns)
      console.log('Rows:', j?.rows)
      console.log('Rows length:', j?.rows?.length)
      setResp(j)
      const cols: string[] = j?.columns || []
      if(cols.length){
        setXCol(prev=>prev||cols[0])
        setYCol(prev=>prev||cols.find(c=>c!==cols[0])||cols[0])
        showToast(`쿼리 실행 완료: ${cols.length} 컬럼, ${j.rows?.length || 0} 행`, 'success')
      } else {
        console.warn('No columns in response')
        if (j.guard_error) {
          showToast(`Guard 오류: ${j.guard_error}`, 'warning')
        } else if (j.execution_error) {
          showToast(`실행 오류: ${j.execution_error}`, 'error')
        } else {
          showToast('결과가 없습니다', 'warning')
        }
      }
    } catch (e: any) {
      setError(`오류: ${e.message}`)
      showToast(e.message, 'error')
    } finally{
      setLoading(false)
    }
  }

  const cols: string[] = resp?.columns || []
  const rows: any[] = resp?.rows || []

  const chartData = useMemo(()=>{
    if(!cols.length || !rows.length || !xCol || !yCol) return null
    const labels = rows.map(r => String(r[xCol]))
    const data = rows.map(r => Number(r[yCol] ?? 0))
    return {
      labels,
      datasets: [{ label: `${yCol} by ${xCol}`, data }]
    }
  }, [cols, rows, xCol, yCol])

  function downloadCSV(){
    if(!cols.length) return
    const header = cols.join(',')
    const lines = rows.map(r => cols.map(c => JSON.stringify(r[c] ?? '')).join(','))
    const csv = [header, ...lines].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'nlq_results.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div>
      <h1>자연어 질의</h1>
      {error && <div className="warning-message">{error}</div>}
      
      <section className="section-card">
        <div className="form-grid">
          <div className="form-group">
            <label>소스</label>
            <select value={sourceId} onChange={e=>setSourceId(e.target.value)}>
              {sources.map(s=><option key={s.id} value={s.id}>{s.name} ({s.kind})</option>)}
            </select>
          </div>

          {categories.length > 0 && (
            <div className="form-group">
              <label>카테고리 (선택)</label>
              <select value={categoryId} onChange={e=>setCategoryId(e.target.value)}>
                <option value="">전체 테이블</option>
                {categories.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
          )}

          <div className="form-group">
            <label>질문</label>
            <input
              value={text}
              onChange={e=>setText(e.target.value)}
              onKeyPress={e => {
                if (e.key === 'Enter' && !loading) {
                  run()
                }
              }}
              placeholder="예: 협력업체별 최근 1개월 발주금액 TOP 10"
            />
          </div>
          
          <LoadingButton loading={loading} onClick={run}>
            실행
          </LoadingButton>
        </div>
      </section>

      {resp && <div>
        <section className="section-card">
          <details open>
            <summary style={{display:'flex', alignItems:'center', justifyContent:'space-between', cursor:'pointer'}}>
              <span>LLM SQL (Guarded)</span>
              <button 
                onClick={(e) => {
                  e.preventDefault()
                  e.stopPropagation()
                  const sql = resp.safe_sql || resp.llm?.sql
                  if (sql) {
                    navigator.clipboard.writeText(sql).then(() => {
                      showToast('SQL이 클립보드에 복사되었습니다', 'success')
                    }).catch(() => {
                      showToast('복사 실패', 'error')
                    })
                  }
                }}
                style={{
                  padding: '4px 12px',
                  fontSize: '12px',
                  background: 'var(--primary-color)',
                  color: 'white',
                  border: 'none',
                  borderRadius: '4px',
                  cursor: 'pointer'
                }}
                title="SQL 복사"
              >
                📋 복사
              </button>
            </summary>
            <pre>{resp.safe_sql || resp.llm?.sql}</pre>
            {resp.guard_error &&
              <div className="warning-message">
                <strong>Guard 오류:</strong> {resp.guard_error}
                {resp.allowed_tables && (
                  <div style={{marginTop: '8px', fontSize: '12px'}}>
                    <div>허용된 테이블 ({resp.allowed_tables.length}개):</div>
                    <div style={{marginLeft: '12px'}}>{resp.allowed_tables.join(', ') || '없음'}</div>
                  </div>
                )}
                {resp.retrieved_chunks && (
                  <div style={{marginTop: '8px', fontSize: '12px'}}>
                    <div>검색된 스키마 ({resp.retrieved_chunks.length}개):</div>
                    <div style={{marginLeft: '12px'}}>
                      {resp.retrieved_chunks.map((c, i) => (
                        <div key={i}>{c.table} (score: {c.score?.toFixed(3)})</div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            }
          </details>
          
          {resp.explain && 
            <details style={{marginTop:16}}>
              <summary>EXPLAIN</summary>
              <pre>{resp.explain}</pre>
            </details>
          }
        </section>

        {!!rows.length &&
          <section className="section-card">
            <div className="result-controls">
              <h3>쿼리 실행 결과</h3>

              {/* Schema Grounding Badge */}
              {resp.schema_grounding?.chosen_table && (
                <div className="grounding-hint">
                  🎯 후보 테이블: <b>{resp.schema_grounding.chosen_table}</b>
                  {' '}(신뢰도 {Math.round((resp.schema_grounding.confidence || 0) * 100)}%)
                  {resp.schema_grounding.alternatives && resp.schema_grounding.alternatives.length > 0 && (
                    <span style={{marginLeft: '12px', opacity: 0.7}}>
                      · 대안: {resp.schema_grounding.alternatives.length}개
                    </span>
                  )}
                </div>
              )}

              <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px'}}>
                <div style={{color: 'var(--text-gray)', fontSize: '14px'}}>
                  총 {rows.length}개 행, {cols.length}개 컬럼
                </div>
                <button onClick={downloadCSV} style={{
                  padding: '8px 16px',
                  background: 'var(--primary-color)',
                  color: 'white',
                  border: 'none',
                  borderRadius: '6px',
                  cursor: 'pointer'
                }}>
                  CSV 다운로드
                </button>
              </div>
            </div>

            {/* Data Grid */}
            <div style={{
              overflow: 'auto',
              maxHeight: '500px',
              border: '1px solid var(--border-color)',
              borderRadius: '8px'
            }}>
              <table style={{
                width: '100%',
                borderCollapse: 'collapse',
                fontSize: '14px'
              }}>
                <thead style={{
                  position: 'sticky',
                  top: 0,
                  background: 'var(--bg-gray)',
                  zIndex: 1
                }}>
                  <tr>
                    <th style={{
                      padding: '12px',
                      textAlign: 'left',
                      fontWeight: '600',
                      borderBottom: '2px solid var(--border-color)',
                      background: 'var(--bg-gray)'
                    }}>
                      #
                    </th>
                    {cols.map(c=>(
                      <th key={c} style={{
                        padding: '12px',
                        textAlign: 'left',
                        fontWeight: '600',
                        borderBottom: '2px solid var(--border-color)',
                        background: 'var(--bg-gray)',
                        whiteSpace: 'nowrap'
                      }}>
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r,i)=>(
                    <tr key={i} style={{
                      borderBottom: '1px solid var(--border-color)',
                      background: i % 2 === 0 ? 'white' : 'var(--bg-light)'
                    }}>
                      <td style={{
                        padding: '12px',
                        color: 'var(--text-gray)',
                        fontWeight: '500'
                      }}>
                        {i + 1}
                      </td>
                      {cols.map(c=>{
                        const value = r[c];
                        const isNumber = typeof value === 'number';
                        return (
                          <td key={c} style={{
                            padding: '12px',
                            textAlign: isNumber ? 'right' : 'left',
                            fontVariantNumeric: isNumber ? 'tabular-nums' : 'normal'
                          }}>
                            {isNumber ? value.toLocaleString() : String(value ?? '')}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Chart Section */}
            {cols.length >= 2 && (
              <div style={{marginTop: '24px'}}>
                <h4 style={{marginBottom: '12px'}}>데이터 시각화</h4>
                <div className="control-group" style={{marginBottom: '16px'}}>
                  <label>
                    X축
                    <select value={xCol} onChange={e=>setXCol(e.target.value)}>
                      {cols.map(c=><option key={c}>{c}</option>)}
                    </select>
                  </label>
                  <label>
                    Y축
                    <select value={yCol} onChange={e=>setYCol(e.target.value)}>
                      {cols.map(c=><option key={c}>{c}</option>)}
                    </select>
                  </label>
                  <label>
                    차트 유형
                    <select value={chartType} onChange={e=>setChartType(e.target.value as any)}>
                      <option value="bar">막대</option>
                      <option value="line">선</option>
                    </select>
                  </label>
                </div>

                {chartData &&
                  <div className="chart-container">
                    {chartType==='bar' ? <Bar data={chartData}/> : <Line data={chartData}/>}
                  </div>
                }
              </div>
            )}
          </section>
        }
        
        {resp.execution_error &&
          <section className="section-card">
            <div className="warning-message" style={{marginBottom: 0}}>
              <strong>실행 오류:</strong> {resp.execution_error}
              {resp.execution_error.includes('연결문자열') && (
                <div style={{marginTop: '12px'}}>
                  <a href="/sources" style={{
                    color: 'var(--primary-color)',
                    textDecoration: 'underline',
                    cursor: 'pointer'
                  }}>
                    → DB 관리 페이지로 이동하여 연결문자열 설정하기
                  </a>
                </div>
              )}
            </div>
          </section>
        }

        {resp && !resp.guard_error && !resp.execution_error && !rows.length && (
          <section className="section-card">
            <div style={{
              padding: '32px',
              textAlign: 'center',
              color: 'var(--text-gray)'
            }}>
              쿼리가 생성되었지만 실행 결과가 없습니다.
              {resp.safe_sql && (
                <div style={{marginTop: '12px', fontSize: '13px'}}>
                  SQL이 생성되었으나 데이터베이스에 연결되지 않았거나 결과가 없습니다.
                </div>
              )}
            </div>
          </section>
        )}
      </div>}
    </div>
  )
}
